"""Bounded supervised PhysicsNeMo learner for the declared 1-D heat reference.

This is a learned simulation field with hard initial/Dirichlet constraints, not
a PINN, mould-filling solver, calibrated material model, or machine controller.
Only a fixed architecture and numeric JSON weights can cross the boundary.
"""
from collections import defaultdict
from copy import deepcopy
import hashlib
from importlib.metadata import version
import json
import math
import os
import time


DATASET_SCHEMA = 'polyforge.thermal_field_dataset/0.1'
MODEL_SCHEMA = 'polyforge.physicsnemo_thermal_model/0.1'
TRANSFORM = 'sine_dirichlet_initial_residual/0.1'
FEATURES = ['x_over_length', 'time_s', 'diffusivity_over_length_squared_s_inverse']
PHYSICSNEMO_VERSION = '2.2.2'
MAX_POINTS = 50000
MAX_CASES = 64
ROLES = ('train', 'validation', 'test')
LIMITATIONS = [
    'Supervised homogeneous 1-D first-eigenmode conduction reference only; no PDE residual loss.',
    'Constant prescribed diffusivity, fixed end temperature, and a prescribed sinusoidal initial profile.',
    'Held-out simulation errors do not establish measured material or machine calibration.',
    'No calibrated prediction intervals; no filling, packing, warpage, UV lifetime, sealing, or plant-control claims.',
    'CPU timings are local measurements; no vendor speedup multiplier is assumed.',
]


def _object(value, name, allowed=None):
    if not isinstance(value, dict):
        raise ValueError(name + ' must be an object')
    if allowed is not None and set(value) - set(allowed):
        raise ValueError('Unsupported ' + name + ' fields: ' + ', '.join(sorted(set(value) - set(allowed))))
    return value


def _number(value, name, low=None, high=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(name + ' must be finite numeric data')
    value = float(value)
    if low is not None and value < low or high is not None and value > high:
        raise ValueError(name + ' is outside its supported bounds')
    return value


def _integer(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(name + ' must be an integer in ' + str(low) + '..' + str(high))
    return value


def _text(value, name):
    if not isinstance(value, str) or not value.strip() or len(value) > 128:
        raise ValueError(name + ' must be bounded nonblank text')
    return value


def _axis(value, name, low, high, minimum, maximum):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ValueError(name + ' needs a bounded ordered numeric axis')
    result = [_number(item, name, low, high) for item in value]
    if any(a >= b for a, b in zip(result, result[1:])):
        raise ValueError(name + ' must be strictly increasing')
    return result


def _cases(value, training):
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_CASES:
        raise ValueError('Thermal cases must contain 1..64 cases')
    seen, result, points = set(), [], 0
    common = {'case_id', 'group_id', 'role', 'length_m', 'diffusivity_m2_s',
              'base_temperature_K', 'amplitude_K', 'mode', 'spatial_coordinates_m', 'timestamps_s'}
    for raw in value:
        _object(raw, 'thermal case', common | ({'temperature_K'} if training else set()))
        case = dict(raw)
        key = _text(case.get('case_id'), 'case_id')
        if key in seen:
            raise ValueError('Thermal case IDs must be unique')
        seen.add(key)
        if training or 'group_id' in case:
            case['group_id'] = _text(case.get('group_id'), 'group_id')
        if training or 'role' in case:
            if case.get('role') not in ROLES:
                raise ValueError('Thermal case role must be train, validation or test')
        length = case['length_m'] = _number(case.get('length_m'), 'length_m', 1e-5, 1.)
        alpha = case['diffusivity_m2_s'] = _number(case.get('diffusivity_m2_s'), 'diffusivity_m2_s', 1e-10, 1e-3)
        base = case['base_temperature_K'] = _number(case.get('base_temperature_K'), 'base_temperature_K', 0., 2000.)
        amplitude = case['amplitude_K'] = _number(case.get('amplitude_K'), 'amplitude_K', -1000., 1000.)
        if abs(amplitude) < 1e-6 or base < abs(amplitude):
            raise ValueError('Thermal amplitude must be nonzero and its initial temperature must be nonnegative')
        _integer(case.get('mode'), 'mode', 1, 1)
        xs = _axis(case.get('spatial_coordinates_m'), 'spatial_coordinates_m', 0., length, 3, 513)
        if xs[0] != 0. or not math.isclose(xs[-1], length, rel_tol=1e-12, abs_tol=0.):
            raise ValueError('Thermal spatial axis must span exactly 0..length_m')
        ts = _axis(case.get('timestamps_s'), 'timestamps_s', 0., 1e6, 2 if training else 1, 1025)
        if any(0. < timestamp < 1e-12 for timestamp in ts):
            raise ValueError('Positive thermal timestamps must be at least 1e-12 seconds')
        if training and ts[0] != 0.:
            raise ValueError('Reference training cases must include the prescribed initial field at time zero')
        points += len(xs) * len(ts)
        if points > MAX_POINTS:
            raise ValueError('Thermal request exceeds 50000 field points')
        case['spatial_coordinates_m'], case['timestamps_s'] = xs, ts
        case['_effective_rate'] = alpha / (length * length)
        if training:
            labels = case.get('temperature_K')
            if not isinstance(labels, list) or len(labels) != len(ts):
                raise ValueError('temperature_K must have one frame per timestamp')
            clean = []
            for row in labels:
                if not isinstance(row, list) or len(row) != len(xs):
                    raise ValueError('temperature_K frames must match the spatial axis')
                clean.append([None if item is None else _number(item, 'temperature_K', 0., 4000.) for item in row])
            case['temperature_K'] = clean
        result.append(case)
    return result


def _group_cases(cases):
    """Connected grouping covers user groups AND equivalent normalized physics."""
    parents = list(range(len(cases)))

    def find(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    for i, case in enumerate(cases):
        for j, other in enumerate(cases[:i]):
            if case['group_id'] == other['group_id'] or math.isclose(
                    case['_effective_rate'], other['_effective_rate'], rel_tol=1e-10, abs_tol=0.):
                parents[find(i)] = find(j)
    groups = defaultdict(list)
    for i, case in enumerate(cases):
        groups[find(i)].append(case)
    for members in groups.values():
        if len({case['role'] for case in members}) != 1:
            raise ValueError('Equivalent normalized thermal physics or a group crosses dataset roles')
        group = min(case['case_id'] for case in members)
        for case in members:
            case['_physics_group'] = group


def _rows(case, labelled=False, dynamic=False):
    length = case['length_m']
    for frame, timestamp in enumerate(case['timestamps_s']):
        for point, coordinate in enumerate(case['spatial_coordinates_m']):
            label = case['temperature_K'][frame][point] if 'temperature_K' in case else None
            if labelled and label is None:
                continue
            if dynamic and not (timestamp > 0. and 0. < coordinate < length):
                continue
            yield frame, point, [coordinate / length, timestamp, case['_effective_rate']], label


def _settings(raw):
    _object(raw, 'model configuration', {'seed', 'width', 'layers', 'epochs', 'learning_rate'})
    return {'seed': _integer(raw.get('seed', 42), 'seed', 0, 2**31 - 1),
            'width': _integer(raw.get('width', 32), 'width', 4, 64),
            'layers': _integer(raw.get('layers', 2), 'layers', 1, 4),
            'epochs': _integer(raw.get('epochs', 400), 'epochs', 1, 2000),
            'learning_rate': _number(raw.get('learning_rate', .01), 'learning_rate', 1e-5, .1)}


def _runtime(device, seed=None):
    if device not in ('cpu', 'cuda'):
        raise ValueError('Thermal learner device must be cpu or cuda')
    os.environ.setdefault('CUBLAS_WORKSPACE_CONFIG', ':4096:8')
    import torch
    from physicsnemo.models.mlp import FullyConnected
    if version('nvidia-physicsnemo') != PHYSICSNEMO_VERSION:
        raise ValueError('This thermal model requires pinned nvidia-physicsnemo 2.2.2')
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
    return fully_connected(in_features=3, out_features=1, layer_size=config['width'],
                           num_layers=config['layers'], activation_fn='tanh',
                           skip_connections=False, adaptive_activations=False,
                           weight_norm=False, weight_fact=False).to(device)


def _field(torch, network, features, mean, scale, time_scale):
    """Hard prescribed IC/BC constraints; thermal decay itself is learned."""
    raw = network((features - mean) / scale).squeeze(-1)
    x = features[:, 0]
    sine = torch.sin(math.pi * x)
    sine = torch.where((x == 0.) | (x == 1.), torch.zeros_like(sine), sine)
    return sine * (1. + features[:, 1] / time_scale * raw)


def _bounds(values):
    return [min(values), max(values)]


def _domain(train_cases):
    positive = [case for case in train_cases if any(_rows(case, labelled=True, dynamic=True))]
    times = [row[2][1] for case in positive for row in _rows(case, labelled=True)]
    return {**{key: _bounds([case[key] for case in positive]) for key in (
        'length_m', 'diffusivity_m2_s', 'base_temperature_K', 'amplitude_K')},
        'effective_rate_s_inverse': _bounds([case['_effective_rate'] for case in positive]),
        # The prescribed initial condition is known even if every t=0 target is
        # null. It does not enter label normalization or the supervised loss.
        'time_s': [0., max(times)], 'x_over_length': [0., 1.], 'mode': 1}


def _outside_domain(case, domain):
    checks = {key: [case[key]] for key in ('length_m', 'diffusivity_m2_s', 'base_temperature_K', 'amplitude_K')}
    checks['effective_rate_s_inverse'] = [case['_effective_rate']]
    checks['time_s'] = case['timestamps_s']
    failures = []
    for key, values in checks.items():
        low, high = domain[key]
        tolerance = max(abs(low), abs(high), 1e-20) * 1e-10
        if min(values) < low - tolerance or max(values) > high + tolerance:
            failures.append(key)
    return failures


def _sync(torch, device):
    if device == 'cuda':
        torch.cuda.synchronize()


def _weight_digest(state):
    return hashlib.sha256(json.dumps(state, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _portable(network, config, mean, scale, time_scale, domain):
    state = {}
    for key, tensor in network.state_dict().items():
        cpu = tensor.detach().cpu()
        state[key] = {'shape': list(cpu.shape), 'dtype': 'float32', 'values': cpu.reshape(-1).tolist()}
    return {'schema': MODEL_SCHEMA,
            'framework': {'package': 'nvidia-physicsnemo', 'version': PHYSICSNEMO_VERSION,
                          'model': 'physicsnemo.models.mlp.FullyConnected'},
            'architecture': {'in_features': 3, 'out_features': 1, 'activation_fn': 'tanh',
                             'width': config['width'], 'layers': config['layers']},
            'feature_names': list(FEATURES), 'output_transform': TRANSFORM,
            'preprocessing': {'mean': mean, 'scale': scale, 'time_scale_s': time_scale,
                              'fit_role': 'train', 'label_transform': '(temperature_K-base_temperature_K)/amplitude_K'},
            'domain': domain, 'state_dict': state, 'weights_sha256': _weight_digest(state),
            'calibration_status': 'not_established', 'scope': 'simulation_field_reference_only'}


def _all_predictions(torch, network, cases, mean, scale, time_scale, domain, device):
    predictions = []
    _sync(torch, device)
    started = time.perf_counter()
    with torch.no_grad():
        for case in cases:
            features = torch.tensor([row[2] for row in _rows(case)], dtype=torch.float32, device=device)
            theta = _field(torch, network, features, mean, scale, time_scale)
            if not bool(torch.isfinite(theta).all()):
                raise ValueError('Thermal surrogate produced nonfinite field predictions')
            # Restore the known offset/scale in Python's float64 arithmetic so
            # exact zero theta preserves any prescribed base, not just float32
            # representable temperatures. This does not clip predictions.
            flat = [case['base_temperature_K'] + case['amplitude_K'] * value
                    for value in theta.detach().cpu().tolist()]
            width = len(case['spatial_coordinates_m'])
            frames = [flat[i:i + width] for i in range(0, len(flat), width)]
            prediction = {key: deepcopy(case[key]) for key in ('case_id', 'length_m', 'diffusivity_m2_s',
                          'base_temperature_K', 'amplitude_K', 'mode', 'spatial_coordinates_m', 'timestamps_s')}
            for key in ('role', 'group_id'):
                if key in case:
                    prediction[key] = case[key]
            prediction.update(predicted_temperature_K=frames, within_training_domain=not _outside_domain(case, domain),
                              outside_domain_fields=_outside_domain(case, domain))
            if 'temperature_K' in case:
                prediction['temperature_K'] = deepcopy(case['temperature_K'])
            predictions.append(prediction)
    _sync(torch, device)
    return predictions, time.perf_counter() - started


def _metric(cases, predictions, dynamic=False):
    errors, labels, groups, count_cases = [], [], defaultdict(list), 0
    group_cases = defaultdict(set)
    for case, prediction in zip(cases, predictions):
        count = 0
        for frame, point, _, label in _rows(case, labelled=True, dynamic=dynamic):
            error = prediction['predicted_temperature_K'][frame][point] - label
            errors.append(error)
            labels.append(label)
            groups[case['_physics_group']].append(error)
            group_cases[case['_physics_group']].add(case['case_id'])
            count += 1
        count_cases += bool(count)
    if not errors:
        return {'labelled_point_count': 0, 'case_count': 0, 'independent_group_count': 0,
                'rmse_K': None, 'mae_K': None, 'max_absolute_error_K': None,
                'r2': None, 'group_balanced_rmse_K': None, 'group_balanced_mae_K': None,
                'groups': []}
    mse = sum(error * error for error in errors) / len(errors)
    centre = sum(labels) / len(labels)
    total = sum((label - centre)**2 for label in labels)
    return {'labelled_point_count': len(errors), 'case_count': count_cases,
            'independent_group_count': len(groups), 'rmse_K': math.sqrt(mse),
            'mae_K': sum(abs(error) for error in errors) / len(errors),
            'max_absolute_error_K': max(abs(error) for error in errors),
            'r2': 1. - mse * len(errors) / total if total > 1e-20 else None,
            'group_balanced_rmse_K': math.sqrt(sum(sum(e*e for e in group) / len(group)
                                                   for group in groups.values()) / len(groups)),
            'group_balanced_mae_K': sum(sum(abs(e) for e in group) / len(group)
                                      for group in groups.values()) / len(groups),
            'groups': [{'physics_group': key, 'case_ids': sorted(group_cases[key]),
                        'labelled_point_count': len(group),
                        'rmse_K': math.sqrt(sum(e*e for e in group) / len(group)),
                        'mae_K': sum(abs(e) for e in group) / len(group),
                        'max_absolute_error_K': max(abs(e) for e in group)}
                       for key, group in sorted(groups.items())]}


def train_thermal(data):
    _object(data, 'thermal training request', {'dataset', 'model', 'device', 'max_test_rmse_K'})
    dataset = _object(data.get('dataset'), 'thermal dataset', {'schema', 'cases'})
    if dataset.get('schema') != DATASET_SCHEMA:
        raise ValueError('Exact thermal-field dataset schema is required')
    cases = _cases(dataset.get('cases'), training=True)
    _group_cases(cases)
    by_role = {role: [case for case in cases if case['role'] == role] for role in ROLES}
    for role, minimum in (('train', 3), ('test', 2)):
        groups = {case['_physics_group'] for case in by_role[role]
                  if any(_rows(case, labelled=True, dynamic=True))}
        if len(groups) < minimum:
            raise ValueError(role + ' requires ' + str(minimum) + ' independent groups with positive-time interior field labels')
    config = _settings(data.get('model', {}))
    threshold = _number(data.get('max_test_rmse_K', 5.), 'max_test_rmse_K', 0., 1000.)
    train_rows = [(case, row) for case in by_role['train'] for row in _rows(case, labelled=True)]
    if len(train_rows) * config['epochs'] * config['width']**2 * config['layers'] > 5e10:
        raise ValueError('Thermal training request exceeds the bounded CPU work budget')
    torch, fully_connected = _runtime(data.get('device', 'cpu'), config['seed'])
    import numpy as np
    device = data.get('device', 'cpu')
    raw = np.asarray([row[2] for _, row in train_rows], dtype=np.float64)
    mean = raw.mean(axis=0)
    raw_scale = raw.std(axis=0)
    scale = np.where(raw_scale > 1e-14, raw_scale, 1.)
    domain = _domain(by_role['train'])
    time_scale = domain['time_s'][1]
    if not time_scale > 0.:
        raise ValueError('Training needs positive-time labelled thermal evolution')
    mean_t = torch.tensor(mean, dtype=torch.float32, device=device)
    scale_t = torch.tensor(scale, dtype=torch.float32, device=device)

    def tensors(selected):
        rows = [(case, row) for case in selected for row in _rows(case, labelled=True)]
        features = torch.tensor([row[2] for _, row in rows], dtype=torch.float32, device=device)
        targets = torch.tensor([(row[3] - case['base_temperature_K']) / case['amplitude_K']
                                for case, row in rows], dtype=torch.float32, device=device)
        return features, targets

    features, targets = tensors(by_role['train'])
    validation_x, validation_y = tensors(by_role['validation'])
    validation_used = any(any(_rows(case, labelled=True, dynamic=True)) for case in by_role['validation'])
    network = _network(fully_connected, config, device)
    optimizer = torch.optim.Adam(network.parameters(), lr=config['learning_rate'])
    history, best_state, best_loss, best_epoch = [], None, math.inf, config['epochs']
    _sync(torch, device)
    started = time.perf_counter()
    for epoch in range(1, config['epochs'] + 1):
        network.train()
        optimizer.zero_grad(set_to_none=True)
        prediction = _field(torch, network, features, mean_t, scale_t, time_scale)
        loss = torch.mean((prediction - targets)**2)
        if not bool(torch.isfinite(loss)):
            raise ValueError('Thermal training diverged to a nonfinite loss')
        loss.backward()
        optimizer.step()
        item = {'epoch': epoch, 'train_theta_mse_before_update': float(loss.detach().cpu())}
        if validation_used:
            network.eval()
            with torch.no_grad():
                validation_loss = torch.mean((_field(torch, network, validation_x, mean_t, scale_t, time_scale) - validation_y)**2)
            value = float(validation_loss.cpu())
            if not math.isfinite(value):
                raise ValueError('Thermal validation loss is nonfinite')
            item['validation_theta_mse'] = value
            if value < best_loss:
                best_loss, best_epoch = value, epoch
                best_state = {key: tensor.detach().clone() for key, tensor in network.state_dict().items()}
        history.append(item)
    if best_state is not None:
        network.load_state_dict(best_state, strict=True)
    network.eval()
    _sync(torch, device)
    training_elapsed = time.perf_counter() - started
    predictions, inference_elapsed = _all_predictions(torch, network, cases, mean_t, scale_t, time_scale, domain, device)
    metrics = {}
    for role in ROLES:
        selected = [(case, prediction) for case, prediction in zip(cases, predictions) if case['role'] == role]
        selected_cases, selected_predictions = [item[0] for item in selected], [item[1] for item in selected]
        metrics[role] = _metric(selected_cases, selected_predictions)
        metrics[role]['positive_time_interior'] = _metric(selected_cases, selected_predictions, dynamic=True)
    failures = []
    dynamic_rmse = metrics['test']['positive_time_interior']['rmse_K']
    if metrics['test']['rmse_K'] > threshold or dynamic_rmse > threshold:
        failures.append('held_out_test_rmse_exceeds_threshold')
    outside = [prediction['case_id'] for prediction in predictions
               if prediction.get('role') == 'test' and not prediction['within_training_domain']]
    if outside:
        failures.append('held_out_test_outside_training_domain')
    status = 'quality_gate_failed' if failures else 'validated_reference_surrogate'
    model = _portable(network, config, mean.tolist(), scale.tolist(), time_scale, domain)
    model['reference_quality_gate_passed'] = not failures
    model['training_case_ids'] = [case['case_id'] for case in by_role['train']]
    return {'schema': 'polyforge.physicsnemo_thermal_training/0.1', 'status': status,
            'backend': 'NVIDIA PhysicsNeMo FullyConnected', 'device': device,
            'model': model, 'metrics': metrics, 'predictions': predictions,
            'training': {'case_ids': model['training_case_ids'],
                         'group_ids': sorted({case['group_id'] for case in by_role['train']}),
                         'independent_group_count': metrics['train']['independent_group_count'],
                         'normalization_fit_case_ids': sorted({case['case_id'] for case, _ in train_rows}),
                         'labelled_point_count': len(train_rows),
                         'masked_target_cell_count': sum(row[3] is None for case in cases for row in _rows(case)),
                         'normalization_zero_variance_features': [FEATURES[i] for i, value in enumerate(raw_scale) if value <= 1e-14],
                         'configuration': config, 'selected_epoch': best_epoch,
                         'selection_rule': 'minimum_validation_theta_mse' if validation_used else 'fixed_final_epoch',
                         'selection_case_ids': [case['case_id'] for case in by_role['validation']] if validation_used else [],
                         'test_used_for_model_selection': False,
                         'loss_history': history},
            'quality_gate': {'passed': not failures, 'max_test_rmse_K': threshold,
                             'test_rmse_K': metrics['test']['rmse_K'],
                             'positive_time_interior_test_rmse_K': dynamic_rmse,
                             'test_outside_domain_case_ids': outside, 'failure_reasons': failures,
                             'scope': 'held_out_simulation_reference_only'},
            'timing': {'training_s': training_elapsed, 'inference_s': inference_elapsed,
                       'inference_field_points': sum(len(case['timestamps_s']) * len(case['spatial_coordinates_m']) for case in cases),
                       'scope': 'Training excludes imports and model setup; inference includes input tensors, forward pass and CPU field transfer. No solver speedup asserted.'},
            'calibration_status': 'not_established', 'prediction_intervals': None,
            'nature': 'prediction', 'physical_qualification_established': False,
            'machine_write_enabled': False, 'limitations': list(LIMITATIONS)}


def _validate_model(raw):
    allowed = {'schema', 'framework', 'architecture', 'feature_names', 'output_transform', 'preprocessing',
               'domain', 'state_dict', 'weights_sha256', 'calibration_status', 'scope',
               'reference_quality_gate_passed', 'training_case_ids'}
    model = _object(raw, 'portable thermal model', allowed)
    if model.get('schema') != MODEL_SCHEMA or model.get('output_transform') != TRANSFORM or model.get('feature_names') != FEATURES:
        raise ValueError('Unsupported portable thermal model schema, features or output transform')
    expected_framework = {'package': 'nvidia-physicsnemo', 'version': PHYSICSNEMO_VERSION,
                          'model': 'physicsnemo.models.mlp.FullyConnected'}
    if model.get('framework') != expected_framework or model.get('scope') != 'simulation_field_reference_only':
        raise ValueError('Portable model must use the pinned PhysicsNeMo reference architecture')
    if model.get('calibration_status') != 'not_established' or not isinstance(model.get('reference_quality_gate_passed'), bool):
        raise ValueError('Portable model needs its explicit uncalibrated reference quality status')
    ids = model.get('training_case_ids')
    if not isinstance(ids, list) or not 3 <= len(ids) <= MAX_CASES or len(set(_text(key, 'training_case_id') for key in ids)) != len(ids):
        raise ValueError('Portable model needs bounded unique training case IDs')
    architecture = _object(model.get('architecture'), 'thermal architecture', {'in_features', 'out_features', 'activation_fn', 'width', 'layers'})
    if architecture.get('in_features') != 3 or architecture.get('out_features') != 1 or architecture.get('activation_fn') != 'tanh':
        raise ValueError('Only the fixed 3-input, 1-output tanh thermal architecture is supported')
    config = {'width': _integer(architecture.get('width'), 'width', 4, 64),
              'layers': _integer(architecture.get('layers'), 'layers', 1, 4)}
    preprocessing = _object(model.get('preprocessing'), 'thermal preprocessing', {'mean', 'scale', 'time_scale_s', 'fit_role', 'label_transform'})
    if preprocessing.get('fit_role') != 'train' or preprocessing.get('label_transform') != '(temperature_K-base_temperature_K)/amplitude_K':
        raise ValueError('Only explicit training-only thermal preprocessing is supported')
    vectors = {}
    for key in ('mean', 'scale'):
        vector = preprocessing.get(key)
        if not isinstance(vector, list) or len(vector) != 3:
            raise ValueError('Thermal preprocessing needs three feature values')
        vectors[key] = [_number(value, 'preprocessing ' + key,
                               1e-14 if key == 'scale' else -1e12, 1e12) for value in vector]
    time_scale = _number(preprocessing.get('time_scale_s'), 'time_scale_s', 1e-12, 1e6)
    domains = {'length_m': (1e-5, 1.), 'diffusivity_m2_s': (1e-10, 1e-3),
               'base_temperature_K': (0., 2000.), 'amplitude_K': (-1000., 1000.),
               'effective_rate_s_inverse': (1e-10, 1e7), 'time_s': (0., 1e6), 'x_over_length': (0., 1.)}
    domain = _object(model.get('domain'), 'thermal model domain', set(domains) | {'mode'})
    if set(domain) != set(domains) | {'mode'} or domain.get('mode') != 1:
        raise ValueError('Portable model needs its complete first-eigenmode training domain')
    for key, (low, high) in domains.items():
        pair = domain[key]
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError('Portable thermal domain bounds require two values')
        pair = [_number(value, 'domain ' + key, low, high) for value in pair]
        if pair[0] > pair[1]:
            raise ValueError('Portable thermal domain bounds must be ordered')
    if domain['x_over_length'] != [0., 1.] or domain['time_s'][0] != 0. or domain['time_s'][1] != time_scale:
        raise ValueError('Portable model must preserve its initial/Dirichlet constraint domain and training time scale')
    state = _object(model.get('state_dict'), 'thermal numeric state')
    expected_shapes = {}
    for index in range(config['layers']):
        expected_shapes['layers.' + str(index) + '.linear.weight'] = [config['width'], 3 if index == 0 else config['width']]
        expected_shapes['layers.' + str(index) + '.linear.bias'] = [config['width']]
    expected_shapes['final_layer.linear.weight'] = [1, config['width']]
    expected_shapes['final_layer.linear.bias'] = [1]
    if set(state) != set(expected_shapes):
        raise ValueError('Portable state tensor keys do not match the fixed thermal architecture')
    for key, shape in expected_shapes.items():
        tensor = _object(state[key], 'numeric state tensor', {'shape', 'dtype', 'values'})
        raw_shape = tensor.get('shape')
        if not isinstance(raw_shape, list) or any(type(size) is not int for size in raw_shape) or raw_shape != shape or tensor.get('dtype') != 'float32':
            raise ValueError('Portable state tensor shape or dtype is invalid')
        values = tensor.get('values')
        if not isinstance(values, list) or len(values) != math.prod(shape):
            raise ValueError('Portable state tensor values do not match its bounded shape')
        for item in values:
            _number(item, 'state tensor value', -1e6, 1e6)
    if model.get('weights_sha256') != _weight_digest(state):
        raise ValueError('Portable thermal weight digest does not match numeric state')
    return config, vectors, time_scale, domain, state


def _load_model(validated, device):
    config, vectors, time_scale, domain, state = validated
    torch, fully_connected = _runtime(device)
    network = _network(fully_connected, config, device)
    network.load_state_dict({key: torch.tensor(tensor['values'], dtype=torch.float32, device=device).reshape(tensor['shape'])
                             for key, tensor in state.items()}, strict=True)
    network.eval()
    return (torch, network, torch.tensor(vectors['mean'], dtype=torch.float32, device=device),
            torch.tensor(vectors['scale'], dtype=torch.float32, device=device), time_scale, domain)


def predict_thermal(data):
    _object(data, 'thermal prediction request', {'model', 'cases', 'device'})
    cases = _cases(data.get('cases'), training=False)
    model = _object(data.get('model'), 'portable thermal model')
    # Fully validate the portable model before using any numeric state. No pickle,
    # torch.load, arbitrary import, supplied architecture, or caller code is used.
    device = data.get('device', 'cpu')
    validated = _validate_model(model)
    domain = validated[3]
    for case in cases:
        outside = _outside_domain(case, domain)
        if outside:
            raise ValueError('Thermal extrapolation is unsupported for ' + case['case_id'] + ': ' + ', '.join(outside))
    torch, network, mean, scale, time_scale, domain = _load_model(validated, device)
    predictions, elapsed = _all_predictions(torch, network, cases, mean, scale, time_scale, domain, device)
    return {'schema': 'polyforge.physicsnemo_thermal_prediction/0.1', 'status': 'predicted',
            'backend': 'NVIDIA PhysicsNeMo FullyConnected', 'device': device,
            'predictions': predictions, 'reference_quality_gate_passed': model['reference_quality_gate_passed'],
            'timing': {'inference_s': elapsed, 'inference_field_points': sum(len(case['timestamps_s']) * len(case['spatial_coordinates_m']) for case in cases),
                       'scope': 'Input tensors, fixed-network forward pass, and CPU field transfer; excludes imports and model loading. No solver speedup asserted.'},
            'calibration_status': 'not_established', 'prediction_intervals': None,
            'nature': 'prediction', 'physical_qualification_established': False,
            'machine_write_enabled': False, 'limitations': list(LIMITATIONS)}
