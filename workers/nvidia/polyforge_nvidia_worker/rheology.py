"""Bounded, supervised PhysicsNeMo viscosity reference with numeric JSON weights.

The two-input surface learns log viscosity from prescribed temperature/shear
conditions. It neither derives material coefficients from MD nor authenticates
grade identity, measurements, process applicability or physical qualification.
"""
from collections import defaultdict
from copy import deepcopy
import hashlib
from importlib.metadata import version
import json
import math
import os
import time


DATASET_SCHEMA = 'polyforge.rheology_dataset/0.1'
MODEL_SCHEMA = 'polyforge.physicsnemo_rheology_model/0.1'
FEATURES = ['1000_over_temperature_K', 'log10_shear_rate_s1']
PHYSICSNEMO_VERSION = '2.2.2'
ROLES = ('train', 'validation', 'test')
MAX_ROWS = 4096
LIMITS = {'temperature_K': (1., 3000.), 'shear_rate_s1': (1e-9, 1e9),
          'viscosity_Pa_s': (1e-12, 1e15)}
FRAMEWORK = {'package': 'nvidia-physicsnemo', 'version': PHYSICSNEMO_VERSION,
             'model': 'physicsnemo.models.mlp.FullyConnected'}
LIMITATIONS = [
    'Supervised two-input viscosity reference; no PDE/residual loss, PINN, GNN or MD-derived coefficients.',
    'Temperature and positive shear only; no pressure, composition, ageing, cure or processing-history features.',
    'Numerical cohorts and errors do not establish independent physical grades, measured rheology or process qualification.',
    'Applicability is restricted to the labelled training-condition convex hull; no extrapolation or calibrated prediction interval.',
    'No machine controller, melt-filling/packing/warpage solver or production release.',
]


def _object(value, name, allowed):
    if not isinstance(value, dict) or set(value) - set(allowed):
        raise ValueError('Unsupported ' + name + ' object or fields')
    return value


def _number(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(name + ' must be finite numeric data')
    if not low <= value <= high:
        raise ValueError(name + ' is outside its supported bounds')
    return float(value)


def _integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(name + ' must be an integer in its supported bounds')
    return value


def _text(value, name):
    if not isinstance(value, str) or not value.strip() or len(value) > 128:
        raise ValueError(name + ' requires bounded nonblank text')
    return value


def _features(row):
    return [1000. / row['temperature_K'], math.log10(row['shear_rate_s1'])]


def _rows(raw, training):
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_ROWS:
        raise ValueError('Rheology rows must contain 1..4096 rows')
    allowed = {'row_id', 'temperature_K', 'shear_rate_s1'}
    if training:
        allowed |= {'group_id', 'role', 'viscosity_Pa_s'}
    rows, seen = [], set()
    for original in raw:
        _object(original, 'rheology row', allowed)
        if set(original) != allowed:
            raise ValueError('Each rheology row requires its complete fixed schema')
        row = dict(original)
        key = _text(row['row_id'], 'row_id')
        if key in seen:
            raise ValueError('Rheology row IDs must be unique')
        seen.add(key)
        for name in ('temperature_K', 'shear_rate_s1'):
            row[name] = _number(row[name], name, *LIMITS[name])
        if training:
            _text(row['group_id'], 'group_id')
            if row['role'] not in ROLES:
                raise ValueError('Rheology roles must be train, validation or test')
            if row['viscosity_Pa_s'] is not None:
                row['viscosity_Pa_s'] = _number(row['viscosity_Pa_s'], 'viscosity_Pa_s', *LIMITS['viscosity_Pa_s'])
        rows.append(row)
    return rows


def _group(rows):
    """Join supplied cohorts and duplicate conditions before counting groups."""
    parents = list(range(len(rows)))

    def find(index):
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    declared = {}
    for index, row in enumerate(rows):
        if row['group_id'] in declared:
            parents[find(index)] = find(declared[row['group_id']])
        else:
            declared[row['group_id']] = index
    ordered = sorted(range(len(rows)), key=lambda i: rows[i]['temperature_K'])
    for at, index in enumerate(ordered):
        row = rows[index]
        for other_index in ordered[at + 1:]:
            other = rows[other_index]
            if not math.isclose(row['temperature_K'], other['temperature_K'], rel_tol=1e-10, abs_tol=0.):
                break
            if math.isclose(row['shear_rate_s1'], other['shear_rate_s1'], rel_tol=1e-10, abs_tol=0.):
                parents[find(index)] = find(other_index)
    groups = defaultdict(list)
    for index, row in enumerate(rows):
        groups[find(index)].append(row)
    for members in groups.values():
        if len({row['role'] for row in members}) != 1:
            raise ValueError('A rheology group or duplicate temperature/shear condition crosses roles')
        identity = min(row['row_id'] for row in members)
        for row in members:
            row['_effective_group'] = identity


def _cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _hull(points):
    points = sorted(set(tuple(point) for point in points))
    if len(points) < 3:
        return []
    lower, upper = [], []
    for point in points:
        while len(lower) >= 2 and _cross(lower[-2], lower[-1], point) <= 1e-12:
            lower.pop()
        lower.append(point)
    for point in reversed(points):
        while len(upper) >= 2 and _cross(upper[-2], upper[-1], point) <= 1e-12:
            upper.pop()
        upper.append(point)
    result = lower[:-1] + upper[:-1]
    return [list(point) for point in result] if len(result) >= 3 else []


def _coverage(rows, role, minimum):
    labelled = [row for row in rows if row['role'] == role and row['viscosity_Pa_s'] is not None]
    if len({row['_effective_group'] for row in labelled}) < minimum:
        raise ValueError(role + ' requires at least ' + str(minimum) + ' independent labelled condition groups')
    if not _hull([_features(row) for row in labelled]):
        raise ValueError(role + ' needs noncollinear labelled temperature/shear coverage of both input axes')
    return labelled


def _settings(raw):
    _object(raw, 'rheology model configuration', {'seed', 'width', 'layers', 'epochs', 'learning_rate'})
    return {'seed': _integer(raw.get('seed', 42), 'seed', 0, 2**31 - 1),
            'width': _integer(raw.get('width', 32), 'width', 4, 64),
            'layers': _integer(raw.get('layers', 2), 'layers', 1, 4),
            'epochs': _integer(raw.get('epochs', 400), 'epochs', 1, 2000),
            'learning_rate': _number(raw.get('learning_rate', .01), 'learning_rate', 1e-5, .1)}


def _runtime(device, seed=None):
    if device not in ('cpu', 'cuda'):
        raise ValueError('Rheology device must be cpu or cuda')
    os.environ.setdefault('CUBLAS_WORKSPACE_CONFIG', ':4096:8')
    import torch
    from physicsnemo.models.mlp import FullyConnected
    if version('nvidia-physicsnemo') != PHYSICSNEMO_VERSION:
        raise ValueError('Rheology requires pinned nvidia-physicsnemo 2.2.2')
    if device == 'cuda' and not torch.cuda.is_available():
        raise ValueError('CUDA was requested but is unavailable; CPU fallback is disabled')
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    if seed is not None:
        torch.manual_seed(seed)
        if device == 'cuda':
            torch.cuda.manual_seed_all(seed)
    return torch, FullyConnected


def _network(fully_connected, config, device):
    return fully_connected(in_features=2, out_features=1, layer_size=config['width'],
        num_layers=config['layers'], activation_fn='tanh', skip_connections=False,
        adaptive_activations=False, weight_norm=False, weight_fact=False).to(device)


def _sync(torch, device):
    if device == 'cuda':
        torch.cuda.synchronize()


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _domain(rows):
    return {name: [min(row[name] for row in rows), max(row[name] for row in rows)]
            for name in ('temperature_K', 'shear_rate_s1')} | {
                'feature_space_convex_hull': _hull([_features(row) for row in rows])}


def _outside(row, domain):
    outside = []
    for name in ('temperature_K', 'shear_rate_s1'):
        low, high = domain[name]
        tolerance = 1e-10 * max(abs(low), abs(high), 1e-12)
        if not low - tolerance <= row[name] <= high + tolerance:
            outside.append(name)
    point = _features(row)
    hull = domain['feature_space_convex_hull']
    if any(_cross(a, hull[(index + 1) % len(hull)], point) < -1e-10
           for index, a in enumerate(hull)):
        outside.append('feature_space_convex_hull')
    return outside


def _predict(torch, network, rows, prep, domain, device):
    _sync(torch, device)
    started = time.perf_counter()
    features = torch.tensor([_features(row) for row in rows], dtype=torch.float32, device=device)
    mean = torch.tensor(prep['mean'], dtype=torch.float32, device=device)
    scale = torch.tensor(prep['scale'], dtype=torch.float32, device=device)
    with torch.no_grad():
        normalized = network((features - mean) / scale).squeeze(-1).detach().cpu().tolist()
    result = []
    for row, value in zip(rows, normalized):
        log_eta = prep['target_mean_log10_Pa_s'] + prep['target_scale_log10_Pa_s'] * value
        if not math.isfinite(log_eta) or not -300. <= log_eta <= 300.:
            raise ValueError('Rheology prediction cannot be represented as finite positive viscosity')
        outside = _outside(row, domain)
        result.append({key: deepcopy(value) for key, value in row.items() if not key.startswith('_')} | {
            'predicted_log10_viscosity_Pa_s': log_eta, 'predicted_viscosity_Pa_s': 10.**log_eta,
            'within_training_domain': not outside, 'outside_domain_fields': outside})
    _sync(torch, device)
    return result, time.perf_counter() - started


def _metrics(rows, predictions, baseline):
    errors, linear, labels, baseline_errors, groups = [], [], [], [], defaultdict(list)
    for row, prediction in zip(rows, predictions):
        if row['viscosity_Pa_s'] is None:
            continue
        label = math.log10(row['viscosity_Pa_s'])
        error = prediction['predicted_log10_viscosity_Pa_s'] - label
        errors.append(error)
        linear.append(prediction['predicted_viscosity_Pa_s'] - row['viscosity_Pa_s'])
        labels.append(label)
        baseline_errors.append(baseline - label)
        groups[row['_effective_group']].append((row, error))
    result = {'labelled_row_count': len(errors), 'independent_group_count': len(groups),
              'masked_target_row_count': sum(row['viscosity_Pa_s'] is None for row in rows)}
    result.update({key: None for key in ('rmse_log10_Pa_s', 'mae_log10_Pa_s', 'max_absolute_error_log10_Pa_s',
        'r2_log10', 'rmse_Pa_s', 'mae_Pa_s', 'group_balanced_rmse_log10_Pa_s',
        'group_balanced_mae_log10_Pa_s', 'training_mean_baseline_rmse_log10_Pa_s')})
    result['groups'] = []
    if not errors:
        return result
    mse = sum(error**2 for error in errors) / len(errors)
    mean = sum(labels) / len(labels)
    variance_sum = sum((value - mean)**2 for value in labels)
    result.update(rmse_log10_Pa_s=math.sqrt(mse), mae_log10_Pa_s=sum(abs(e) for e in errors) / len(errors),
        max_absolute_error_log10_Pa_s=max(abs(e) for e in errors),
        r2_log10=1. - len(errors)*mse/variance_sum if variance_sum > 1e-20 else None,
        rmse_Pa_s=math.hypot(*linear)/math.sqrt(len(linear)), mae_Pa_s=sum(abs(e) for e in linear)/len(linear),
        group_balanced_rmse_log10_Pa_s=math.sqrt(sum(sum(e*e for _, e in group)/len(group) for group in groups.values())/len(groups)),
        group_balanced_mae_log10_Pa_s=sum(sum(abs(e) for _, e in group)/len(group) for group in groups.values())/len(groups),
        training_mean_baseline_rmse_log10_Pa_s=math.sqrt(sum(e*e for e in baseline_errors)/len(baseline_errors)))
    result['groups'] = [{'effective_group': key, 'group_ids': sorted({r['group_id'] for r, _ in group}),
        'row_ids': sorted(r['row_id'] for r, _ in group), 'labelled_row_count': len(group),
        'rmse_log10_Pa_s': math.sqrt(sum(e*e for _, e in group)/len(group)),
        'mae_log10_Pa_s': sum(abs(e) for _, e in group)/len(group)} for key, group in sorted(groups.items())]
    return result


def _portable(network, config, prep, domain, train, passed):
    state = {}
    for name, tensor in network.state_dict().items():
        cpu = tensor.detach().cpu()
        state[name] = {'shape': list(cpu.shape), 'dtype': 'float32', 'values': cpu.reshape(-1).tolist()}
    model = {'schema': MODEL_SCHEMA, 'framework': dict(FRAMEWORK),
        'architecture': {'in_features': 2, 'out_features': 1, 'activation_fn': 'tanh',
                         'width': config['width'], 'layers': config['layers']},
        'feature_names': list(FEATURES), 'output_transform': 'standardized_log10_viscosity_Pa_s/0.1',
        'preprocessing': deepcopy(prep), 'domain': deepcopy(domain), 'state_dict': state,
        'weights_sha256': _digest(state), 'training_row_ids': [row['row_id'] for row in train],
        'reference_quality_gate_passed': passed, 'calibration_status': 'not_established',
        'scope': 'numerical_rheology_reference_only'}
    model['model_sha256'] = _digest(model)
    return model


def train_rheology(data):
    _object(data, 'rheology training request', {'dataset', 'model', 'device', 'max_test_log10_rmse'})
    dataset = _object(data.get('dataset'), 'rheology dataset', {'schema', 'rows'})
    if set(dataset) != {'schema', 'rows'} or dataset['schema'] != DATASET_SCHEMA:
        raise ValueError('Exact rheology_dataset/0.1 schema is required')
    rows = _rows(dataset['rows'], True)
    _group(rows)
    train = _coverage(rows, 'train', 3)
    _coverage(rows, 'test', 2)
    validation = [row for row in rows if row['role'] == 'validation' and row['viscosity_Pa_s'] is not None]
    config = _settings(data.get('model', {}))
    threshold = _number(data.get('max_test_log10_rmse', .1), 'max_test_log10_rmse', 0., 10.)
    if len(train)*config['epochs']*config['width']**2*config['layers'] > 2e10:
        raise ValueError('Rheology training exceeds the bounded numerical work budget')
    device = data.get('device', 'cpu')
    torch, fully_connected = _runtime(device, config['seed'])
    import numpy as np
    raw = np.asarray([_features(row) for row in train], dtype=np.float64)
    targets_raw = np.asarray([math.log10(row['viscosity_Pa_s']) for row in train], dtype=np.float64)
    means, scales = raw.mean(axis=0), raw.std(axis=0)
    target_mean, target_scale = float(targets_raw.mean()), float(targets_raw.std())
    prep = {'mean': means.tolist(), 'scale': np.where(scales > 1e-14, scales, 1.).tolist(),
            'target_mean_log10_Pa_s': target_mean,
            'target_scale_log10_Pa_s': target_scale if target_scale > 1e-14 else 1.,
            'fit_role': 'train', 'label_transform': 'log10(viscosity_Pa_s)'}
    domain = _domain(train)
    mean_t = torch.tensor(prep['mean'], dtype=torch.float32, device=device)
    scale_t = torch.tensor(prep['scale'], dtype=torch.float32, device=device)

    def tensors(selected):
        x = torch.tensor([_features(row) for row in selected], dtype=torch.float32, device=device)
        y = torch.tensor([(math.log10(row['viscosity_Pa_s'])-target_mean)/prep['target_scale_log10_Pa_s']
                          for row in selected], dtype=torch.float32, device=device)
        return x, y

    x, y = tensors(train)
    if validation:
        vx, vy = tensors(validation)
    network = _network(fully_connected, config, device)
    optimizer = torch.optim.Adam(network.parameters(), lr=config['learning_rate'])
    history, best_state, best_value, best_epoch = [], None, math.inf, config['epochs']
    _sync(torch, device)
    started = time.perf_counter()
    for epoch in range(1, config['epochs'] + 1):
        network.train()
        optimizer.zero_grad(set_to_none=True)
        loss = torch.mean((network((x-mean_t)/scale_t).squeeze(-1)-y)**2)
        if not bool(torch.isfinite(loss)):
            raise ValueError('Rheology training produced nonfinite loss')
        loss.backward()
        optimizer.step()
        item = {'epoch': epoch, 'train_standardized_log10_mse_before_update': float(loss.detach().cpu())}
        if validation:
            network.eval()
            with torch.no_grad():
                value = float(torch.mean((network((vx-mean_t)/scale_t).squeeze(-1)-vy)**2).cpu())
            if not math.isfinite(value):
                raise ValueError('Rheology validation produced nonfinite loss')
            item['validation_standardized_log10_mse'] = value
            if value < best_value:
                best_value, best_epoch = value, epoch
                best_state = {key: value.detach().clone() for key, value in network.state_dict().items()}
        history.append(item)
    if best_state is not None:
        network.load_state_dict(best_state, strict=True)
    network.eval()
    _sync(torch, device)
    training_elapsed = time.perf_counter()-started
    predictions, inference_elapsed = _predict(torch, network, rows, prep, domain, device)
    metrics = {}
    for role in ROLES:
        paired = [(row, prediction) for row, prediction in zip(rows, predictions) if row['role'] == role]
        metrics[role] = _metrics([r for r, _ in paired], [p for _, p in paired], target_mean)
    outside = [p['row_id'] for p in predictions if p['role'] == 'test' and not p['within_training_domain']]
    failures = []
    if metrics['test']['rmse_log10_Pa_s'] > threshold or metrics['test']['group_balanced_rmse_log10_Pa_s'] > threshold:
        failures.append('held_out_test_log10_rmse_exceeds_threshold')
    if outside:
        failures.append('held_out_test_outside_training_domain')
    passed = not failures
    model = _portable(network, config, prep, domain, train, passed)
    return {'schema': 'polyforge.physicsnemo_rheology_training/0.1',
        'status': 'validated_reference_surrogate' if passed else 'quality_gate_failed',
        'backend': 'NVIDIA PhysicsNeMo FullyConnected', 'device': device, 'model': model,
        'metrics': metrics, 'predictions': predictions,
        'training': {'row_ids': [row['row_id'] for row in train],
            'group_ids': sorted({row['group_id'] for row in train}),
            'independent_group_count': metrics['train']['independent_group_count'],
            'normalization_fit_row_ids': [row['row_id'] for row in train],
            'normalization_fit_group_ids': sorted({row['group_id'] for row in train}),
            'effective_groups': [{'role': role, 'effective_group': key,
                'row_ids': [r['row_id'] for r in rows if r['_effective_group'] == key],
                'group_ids': sorted({r['group_id'] for r in rows if r['_effective_group'] == key})}
                for role in ROLES for key in sorted({r['_effective_group'] for r in rows if r['role'] == role})],
            'labelled_row_count': len(train), 'masked_target_row_count': sum(r['viscosity_Pa_s'] is None for r in rows),
            'configuration': config, 'selected_epoch': best_epoch,
            'selection_rule': 'minimum_validation_standardized_log10_mse' if validation else 'fixed_final_epoch',
            'selection_row_ids': [row['row_id'] for row in validation], 'test_used_for_model_selection': False,
            'loss_history': history},
        'quality_gate': {'passed': passed, 'max_test_log10_rmse': threshold,
            'test_rmse_log10_Pa_s': metrics['test']['rmse_log10_Pa_s'],
            'group_balanced_test_rmse_log10_Pa_s': metrics['test']['group_balanced_rmse_log10_Pa_s'],
            'test_outside_domain_row_ids': outside, 'failure_reasons': failures,
            'scope': 'held_out_numerical_reference_only'},
        'timing': {'training_s': training_elapsed, 'inference_s': inference_elapsed, 'inference_rows': len(rows),
            'scope': 'Training excludes imports/setup; inference includes feature tensors, forward evaluation and CPU transfer. No solver speedup asserted.'},
        'calibration_status': 'not_established', 'prediction_intervals': None, 'nature': 'prediction',
        'physical_qualification_established': False, 'machine_write_enabled': False, 'limitations': list(LIMITATIONS)}


def _validate_model(model):
    allowed = {'schema', 'framework', 'architecture', 'feature_names', 'output_transform', 'preprocessing',
        'domain', 'state_dict', 'weights_sha256', 'model_sha256', 'training_row_ids',
        'reference_quality_gate_passed', 'calibration_status', 'scope'}
    _object(model, 'portable rheology model', allowed)
    if set(model) != allowed or model['schema'] != MODEL_SCHEMA or model['framework'] != FRAMEWORK or model['feature_names'] != FEATURES:
        raise ValueError('Unsupported portable rheology schema, framework or features')
    if model['output_transform'] != 'standardized_log10_viscosity_Pa_s/0.1' or model['scope'] != 'numerical_rheology_reference_only':
        raise ValueError('Unsupported portable rheology task or output transform')
    if model['calibration_status'] != 'not_established' or type(model['reference_quality_gate_passed']) is not bool:
        raise ValueError('Explicit uncalibrated reference status is required')
    keys = model['training_row_ids']
    if not isinstance(keys, list) or not 3 <= len(keys) <= MAX_ROWS or len(set(_text(key, 'training row ID') for key in keys)) != len(keys):
        raise ValueError('Bounded unique training row IDs are required')
    arch = _object(model['architecture'], 'rheology architecture', {'in_features', 'out_features', 'activation_fn', 'width', 'layers'})
    if set(arch) != {'in_features', 'out_features', 'activation_fn', 'width', 'layers'} or type(arch['in_features']) is not int or arch['in_features'] != 2 or type(arch['out_features']) is not int or arch['out_features'] != 1 or arch['activation_fn'] != 'tanh':
        raise ValueError('Only the fixed two-input, one-output tanh rheology network is supported')
    config = {'width': _integer(arch['width'], 'width', 4, 64), 'layers': _integer(arch['layers'], 'layers', 1, 4)}
    prep_keys = {'mean', 'scale', 'target_mean_log10_Pa_s', 'target_scale_log10_Pa_s', 'fit_role', 'label_transform'}
    prep = _object(model['preprocessing'], 'rheology preprocessing', prep_keys)
    if set(prep) != prep_keys or prep['fit_role'] != 'train' or prep['label_transform'] != 'log10(viscosity_Pa_s)':
        raise ValueError('Only explicit train-only log viscosity preprocessing is supported')
    for key in ('mean', 'scale'):
        if not isinstance(prep[key], list) or len(prep[key]) != 2:
            raise ValueError('Rheology preprocessing needs exactly two feature values')
        for value in prep[key]:
            _number(value, 'preprocessing ' + key, 1e-14 if key == 'scale' else -1000., 1000.)
    _number(prep['target_mean_log10_Pa_s'], 'target mean', -12., 15.)
    _number(prep['target_scale_log10_Pa_s'], 'target scale', 1e-14, 27.)
    domain = _object(model['domain'], 'rheology domain', {'temperature_K', 'shear_rate_s1', 'feature_space_convex_hull'})
    if set(domain) != {'temperature_K', 'shear_rate_s1', 'feature_space_convex_hull'}:
        raise ValueError('Complete rheology training domain is required')
    for key in ('temperature_K', 'shear_rate_s1'):
        pair = domain[key]
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError('Rheology domain bounds need two values')
        low, high = [_number(value, 'domain ' + key, *LIMITS[key]) for value in pair]
        if low >= high:
            raise ValueError('Rheology domain bounds must span both input axes')
    hull = domain['feature_space_convex_hull']
    if not isinstance(hull, list) or not 3 <= len(hull) <= MAX_ROWS:
        raise ValueError('Rheology domain needs a bounded convex hull')
    for point in hull:
        if not isinstance(point, list) or len(point) != 2:
            raise ValueError('Convex-hull features require two values')
        _number(point[0], 'hull reciprocal temperature', 1./3., 1000.)
        _number(point[1], 'hull log shear', -9., 9.)
    if _hull(hull) != hull:
        raise ValueError('Rheology feature domain must be a canonical nondegenerate convex hull')
    derived = {'temperature_K': [1000./max(p[0] for p in hull), 1000./min(p[0] for p in hull)],
               'shear_rate_s1': [10.**min(p[1] for p in hull), 10.**max(p[1] for p in hull)]}
    if any(not math.isclose(value, expected, rel_tol=1e-10, abs_tol=0.)
           for key in derived for value, expected in zip(domain[key], derived[key])):
        raise ValueError('Rheology hull and physical domain bounds differ')
    shapes = {}
    for index in range(config['layers']):
        shapes['layers.' + str(index) + '.linear.weight'] = [config['width'], 2 if index == 0 else config['width']]
        shapes['layers.' + str(index) + '.linear.bias'] = [config['width']]
    shapes['final_layer.linear.weight'], shapes['final_layer.linear.bias'] = [1, config['width']], [1]
    state = _object(model['state_dict'], 'numeric rheology state', shapes)
    if set(state) != set(shapes):
        raise ValueError('Numeric rheology tensor keys do not match the fixed network')
    for key, shape in shapes.items():
        tensor = _object(state[key], 'numeric state tensor', {'shape', 'dtype', 'values'})
        if set(tensor) != {'shape', 'dtype', 'values'} or not isinstance(tensor['shape'], list) or any(type(n) is not int for n in tensor['shape']) or tensor['shape'] != shape or tensor['dtype'] != 'float32':
            raise ValueError('Numeric rheology tensor shape or dtype is invalid')
        if not isinstance(tensor['values'], list) or len(tensor['values']) != math.prod(shape):
            raise ValueError('Numeric rheology tensor values must match their bounded shape')
        for value in tensor['values']:
            _number(value, 'numeric state value', -1e6, 1e6)
    if model['weights_sha256'] != _digest(state) or model['model_sha256'] != _digest({key: value for key, value in model.items() if key != 'model_sha256'}):
        raise ValueError('Portable rheology digest does not match numeric state or model metadata')
    return config, prep, domain, state


def predict_rheology(data):
    _object(data, 'rheology prediction request', {'model', 'rows', 'device'})
    rows = _rows(data.get('rows'), False)
    model = data.get('model')
    config, prep, domain, state = _validate_model(model)
    if not model['reference_quality_gate_passed']:
        raise ValueError('Rheology inference requires a passing frozen reference quality gate')
    for row in rows:
        outside = _outside(row, domain)
        if outside:
            raise ValueError('Rheology extrapolation is unsupported for ' + row['row_id'] + ': ' + ', '.join(outside))
    device = data.get('device', 'cpu')
    torch, fully_connected = _runtime(device)
    network = _network(fully_connected, config, device)
    network.load_state_dict({key: torch.tensor(tensor['values'], dtype=torch.float32, device=device).reshape(tensor['shape'])
                             for key, tensor in state.items()}, strict=True)
    network.eval()
    predictions, elapsed = _predict(torch, network, rows, prep, domain, device)
    return {'schema': 'polyforge.physicsnemo_rheology_prediction/0.1', 'status': 'predicted',
        'backend': 'NVIDIA PhysicsNeMo FullyConnected', 'device': device, 'predictions': predictions,
        'reference_quality_gate_passed': True, 'timing': {'inference_s': elapsed, 'inference_rows': len(rows),
            'scope': 'Feature tensors, fixed-network forward evaluation and CPU transfer; excludes imports/model reconstruction.'},
        'calibration_status': 'not_established', 'prediction_intervals': None, 'nature': 'prediction',
        'physical_qualification_established': False, 'machine_write_enabled': False, 'limitations': list(LIMITATIONS)}
