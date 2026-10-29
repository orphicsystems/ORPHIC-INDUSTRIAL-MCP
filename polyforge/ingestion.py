"""Retained CSV measurements, explicit curve transforms and process imports.

The importer never fabricates specimens, calibrations or measured results. A
physical row without sufficient existing lineage remains an unlinked import row.
"""
from copy import deepcopy
from decimal import Decimal, InvalidOperation
import csv
import io
import math
import re
from statistics import mean, median

from .ledger import canonical, digest
from .manufacturing import Manufacturing
from .science import convert_quantity, normalize_observation

OPERATIONS = frozenset({'ingest_measurement_csv', 'derive_curve_features', 'normalize_process_csv'})
REVISION = 'polyforge.ingestion/0.1'
MAX_CSV_ROWS = 100000
_NUMBER = re.compile(r'^\s*(<=|>=|<|>|=)?\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*$')


def _text(data, key):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{key} must be nonempty text')
    return value


def _number(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{field} must be finite')
    return float(value)


def _cell(value, field, allow_censor=False):
    if not isinstance(value, str):
        raise ValueError(f'{field} is not a CSV text value')
    matched = _NUMBER.fullmatch(value)
    if matched is None:
        raise ValueError(f'{field} requires an explicit finite number or reporting bound')
    qualifier, numeric = matched.groups()
    if qualifier not in (None, '=') and not allow_censor:
        raise ValueError(f'{field} cannot be censored in this operation')
    return _number(float(numeric), field), qualifier or '='


def _csv(content, delimiter=','):
    if not isinstance(delimiter, str) or len(delimiter) != 1 or delimiter in '\r\n\x00':
        raise ValueError('delimiter must be one non-line-ending character')
    try:
        text = content.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise ValueError('CSV input must be UTF-8 text') from exc
    if '\x00' in text:
        raise ValueError('CSV input contains NUL characters')
    stream = csv.reader(io.StringIO(text, newline=''), delimiter=delimiter, strict=True)
    try:
        header = next(stream)
        if not header or any(not h.strip() for h in header) or len(set(header)) != len(header):
            raise ValueError('CSV requires distinct, nonempty column names')
        result = []
        skipped = []
        for values in stream:
            line = stream.line_num
            if not values or all(not value.strip() for value in values):
                skipped.append(line)
                continue
            if len(values) != len(header):
                raise ValueError(f'CSV line {line} has a different number of cells from its header')
            if len(result) >= MAX_CSV_ROWS:
                raise ValueError('CSV exceeds the 100000 data-row limit')
            result.append((line, dict(zip(header, values))))
    except StopIteration as exc:
        raise ValueError('CSV input is empty') from exc
    except csv.Error as exc:
        raise ValueError(f'Malformed CSV: {exc}') from exc
    if not result:
        raise ValueError('CSV input contains no data rows')
    return header, result, skipped


def _column(columns, field, header, required=False):
    name = columns.get(field)
    if name is None and not required:
        return None
    if not isinstance(name, str) or name not in header:
        raise ValueError(f'columns.{field} must name a retained CSV column')
    return name


class Ingestion:
    def __init__(self, ledger, artifacts):
        self.ledger = ledger
        self.artifacts = artifacts

    def _input(self, data):
        if not isinstance(data, dict):
            raise ValueError('Transformation input must be an object')
        canonical(data)
        artifact = self.artifacts.require_use(_text(data, 'artifact_id'), data.get('permitted_use', 'research'))
        if data.get('nature', artifact['payload']['nature']) != artifact['payload']['nature']:
            raise ValueError('Transformation cannot change the retained source evidence nature')
        content = self.artifacts.read(artifact['id'])
        header, rows, skipped = _csv(content, data.get('delimiter', ','))
        return artifact, header, rows, skipped

    def _ref(self, key, kind):
        if not isinstance(key, str) or not key:
            raise ValueError(f'{kind} ID required')
        record = self.ledger.get(key)
        if record['kind'] != kind:
            raise ValueError(f'Expected a {kind} record')
        return record

    def operate(self, operation, data):
        if operation == 'ingest_measurement_csv':
            return self.ingest_measurement_csv(data)
        if operation == 'derive_curve_features':
            return self.derive_curve_features(data)
        if operation == 'normalize_process_csv':
            return self.normalize_process_csv(data)
        raise ValueError('Unsupported ingestion operation')

    def _physical_context(self, observation):
        specimen = self._ref(observation['specimen_id'], 'specimen')
        execution = self._ref(specimen['payload'].get('execution_id'), 'execution')
        if execution['payload'].get('nature') != 'physical':
            raise ValueError('A synthetic specimen/execution cannot support physical observations')
        if specimen['payload'].get('method_revision') != observation['method_revision']:
            raise ValueError('Specimen and observation method revisions differ')
        if specimen['payload'].get('conditions') != observation.get('conditions'):
            raise ValueError('Observation conditions must match the existing specimen')
        if observation.get('scope', {}).get('lot_id') != specimen['payload'].get('lot_id'):
            raise ValueError('Observation lot scope must match the existing specimen')
        return specimen['id']

    def ingest_measurement_csv(self, data):
        artifact, header, rows, skipped = self._input(data)
        columns = data.get('columns')
        if not isinstance(columns, dict):
            raise ValueError('columns must map scientific fields to CSV column names')
        value_column = _column(columns, 'value', header, required=True)
        qualifier_column = _column(columns, 'qualifier', header)
        uncertainty_column = _column(columns, 'uncertainty', header)
        specimen_column = _column(columns, 'specimen_id', header)
        for key in ('property', 'unit', 'method_revision'):
            _text(data, key)
        nature = artifact['payload']['nature']
        channel = data.get('channel', artifact['payload']['capture_channel'])
        compatible = {'physical':{'instrument','manual'}, 'reported':{'document','manual'},
                      'simulation':{'solver'}, 'prediction':{'model'}, 'synthetic':{'synthetic_generator'}}
        if channel not in compatible[nature]:
            raise ValueError('Measurement evidence nature and capture channel disagree')
        context = data.get('context', {})
        if not isinstance(context, dict):
            raise ValueError('context must be an object')
        prepared = []
        for line, raw in rows:
            value, qualifier = _cell(raw[value_column], f'line {line} value', allow_censor=True)
            if qualifier_column:
                explicit = raw[qualifier_column].strip() or qualifier
                if qualifier != '=' and explicit != qualifier:
                    raise ValueError(f'Conflicting censor qualifiers at line {line}')
                qualifier = explicit
            observation = dict(deepcopy(context), nature=nature, channel=channel,
                               property=data['property'], unit=data['unit'],
                               method_revision=data['method_revision'], value=value,
                               qualifier=qualifier, quantity_kind=data.get('quantity_kind', 'generic'))
            for key in ('source_id', 'model_revision'):
                if key in data:
                    observation[key] = data[key]
            if specimen_column and raw[specimen_column].strip():
                specimen_id = raw[specimen_column].strip()
                if observation.get('specimen_id') not in (None, specimen_id):
                    raise ValueError(f'Conflicting specimen IDs at line {line}')
                observation['specimen_id'] = specimen_id
            if uncertainty_column and raw[uncertainty_column].strip():
                observation['uncertainty'] = _cell(raw[uncertainty_column], f'line {line} uncertainty')[0]
                observation['uncertainty_unit'] = data.get('uncertainty_unit', data['unit'])
            elif 'uncertainty' in data:
                observation['uncertainty'] = _number(data['uncertainty'], 'uncertainty')
                observation['uncertainty_unit'] = data.get('uncertainty_unit', data['unit'])
            missing = []
            if nature == 'physical' and not observation.get('specimen_id'):
                missing.append('Existing specimen/execution/lot lineage required before physical observation ingestion')
            if nature == 'reported' and not observation.get('source_id'):
                missing.append('A source record is required before this reported row becomes an observation')
            # Validate units, qualifiers and numerical meaning even while linkage
            # remains unresolved. A synthetic normalization probe is not stored
            # as synthetic evidence or substituted for the original nature.
            probe = dict(observation)
            if missing:
                probe.update(nature='synthetic', channel='synthetic_generator')
            normalized = normalize_observation(probe)
            _number(normalized['value'], f'line {line} converted value')
            if 'uncertainty' in normalized:
                _number(normalized['uncertainty'], f'line {line} converted uncertainty')
            if missing:
                normalized.update(nature=nature, channel=channel)
                normalized['input_snapshot'] = deepcopy(observation)
                normalized.pop('input_digest', None)
            parents = [artifact['id']]
            if not missing and nature == 'physical':
                parents.append(self._physical_context(observation))
            if observation.get('source_id'):
                parents.append(self._ref(observation['source_id'], 'source')['id'])
            prepared.append({'source_line':line, 'raw_cells':raw, 'normalized':normalized,
                             'status':'awaiting_lineage' if missing else 'normalized',
                             'diagnostics':missing, 'parents':parents})
        imported = []
        observation_ids = []
        with self.ledger.transaction():
            for row in prepared:
                retained = {key: value for key, value in row.items() if key != 'parents'}
                if row['status'] == 'normalized':
                    payload = dict(row['normalized'], source_artifact_id=artifact['id'],
                                   source_line=row['source_line'], import_revision=REVISION)
                    observation = self.ledger.append('observation', payload, row['parents'])
                    observation_ids.append(observation['id'])
                    retained['observation_id'] = observation['id']
                imported.append(retained)
            result = {'schema':'polyforge.measurement_import/0.1', 'revision':REVISION,
                      'source_artifact_id':artifact['id'], 'source_sha256':artifact['payload']['sha256'],
                      'nature':nature, 'channel':channel, 'property':data['property'],
                      'method_revision':data['method_revision'], 'row_count':len(imported),
                      'normalized_count':len(observation_ids),
                      'awaiting_lineage_count':len(imported)-len(observation_ids),
                      'observation_ids':observation_ids, 'rows':imported, 'skipped_blank_lines':skipped,
                      'input_snapshot':deepcopy(data), 'input_digest':digest(data),
                      'qualification':'NOT_QUALIFIED_SYNTHETIC_ONLY' if nature == 'synthetic' else 'NOT_QUALIFIED'}
            record = self.ledger.append('measurement_import', result, [artifact['id'], *observation_ids])
        return {'result':record['payload'], 'record':record}

    def derive_curve_features(self, data):
        artifact, header, rows, skipped = self._input(data)
        time_column = _text(data, 'time_column')
        value_column = _text(data, 'value_column')
        if time_column not in header or value_column not in header:
            raise ValueError('time_column and value_column must name source CSV columns')
        time_unit = _text(data, 'time_unit')
        value_unit = _text(data, 'value_unit')
        output_unit = data.get('output_value_unit', value_unit)
        if not isinstance(output_unit, str) or not output_unit:
            raise ValueError('output_value_unit must be nonempty text')
        quantity_kind = data.get('quantity_kind', 'generic')
        baseline = data.get('baseline', {'mode':'none'})
        filtering = data.get('filter', {'method':'none'})
        if not isinstance(baseline, dict) or baseline.get('mode') not in ('none', 'constant'):
            raise ValueError('baseline must declare mode none or constant')
        if not isinstance(filtering, dict) or filtering.get('method') not in ('none', 'moving_average'):
            raise ValueError('filter must declare none or moving_average')
        offset = 0.0
        if baseline['mode'] == 'constant':
            offset = _number(convert_quantity(_number(baseline.get('value'), 'baseline value'),
                                      baseline.get('unit', value_unit), output_unit, quantity_kind), 'converted baseline')
        times = []
        values = []
        for line, raw in rows:
            times.append(_number(convert_quantity(_cell(raw[time_column], f'line {line} time')[0], time_unit, 's'), 'converted time'))
            values.append(_number(convert_quantity(_cell(raw[value_column], f'line {line} value')[0], value_unit, output_unit, quantity_kind), 'converted signal'))
        if len(times) < 2 or any(after <= before for before, after in zip(times, times[1:])):
            raise ValueError('Curve requires at least two strictly increasing time coordinates')
        corrected = [_number(value-offset, 'baseline-corrected signal') for value in values]
        derived = corrected[:]
        window = None
        if filtering['method'] == 'moving_average':
            window = filtering.get('window')
            if isinstance(window, bool) or not isinstance(window, int) or window < 3 or window % 2 != 1 or window > len(values):
                raise ValueError('Moving-average window must be odd, at least three, and no longer than the curve')
            half = window//2
            derived = [mean(corrected[max(0,index-half):min(len(corrected),index+half+1)]) for index in range(len(corrected))]
        deltas = [after-before for before, after in zip(times, times[1:])]
        area = sum((.5*left+.5*right)*dt for left,right,dt in zip(derived,derived[1:],deltas))
        raw_area = sum((.5*left+.5*right)*dt for left,right,dt in zip(values,values[1:],deltas))
        _number(area, 'derived area'); _number(raw_area, 'raw area')
        for value in derived:
            _number(value, 'derived signal')
        stream = io.StringIO(newline='')
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['source_line','time_s','source_value','baseline_corrected_value','derived_value'])
        for (line, _), t, raw, corrected_value, derived_value in zip(rows,times,values,corrected,derived):
            writer.writerow([line,t,raw,corrected_value,derived_value])
        output = self.artifacts.put(stream.getvalue().encode(), 'curve-derived.csv', 'text/csv',
            parents=[artifact['id']], metadata={'nature':artifact['payload']['nature'],
                'capture_channel':'transformation', 'source_capture_channel':artifact['payload']['capture_channel'],
                'permitted_uses':artifact['payload']['permitted_uses'], 'transform_revision':REVISION})
        duration = times[-1]-times[0]
        features = {'minimum':min(derived), 'maximum':max(derived),
                    'time_weighted_mean':area/duration, 'initial':derived[0], 'final':derived[-1],
                    'trapezoidal_area':area, 'value_unit':output_unit,
                    'area_unit':f'{output_unit}*s', 'raw_minimum':min(values), 'raw_maximum':max(values),
                    'raw_trapezoidal_area':raw_area}
        if quantity_kind == 'absolute_temperature' and baseline['mode'] == 'constant':
            features['derived_quantity_kind'] = 'temperature_interval'
        else:
            features['derived_quantity_kind'] = quantity_kind
        result = {'schema':'polyforge.transform_run/0.1', 'revision':REVISION,
                  'operation':'derive_curve_features', 'nature':artifact['payload']['nature'],
                  'source_artifact_id':artifact['id'], 'source_sha256':artifact['payload']['sha256'],
                  'output_artifact_id':output['id'], 'output_sha256':output['payload']['sha256'],
                  'features':features, 'sample_count':len(values), 'time_unit':'s',
                  'sampling':{'start_s':times[0], 'end_s':times[-1], 'duration_s':duration,
                              'min_step_s':min(deltas), 'max_step_s':max(deltas),
                              'median_step_s':median(deltas),
                              'uniform':all(math.isclose(dt,deltas[0],rel_tol=1e-6,abs_tol=1e-12) for dt in deltas)},
                  'baseline':deepcopy(baseline), 'filter':dict(deepcopy(filtering), edge_policy='truncate_window' if window else 'none', window_basis='samples' if window else 'none'),
                  'input_snapshot':deepcopy(data), 'input_digest':digest(data),
                  'skipped_blank_lines':skipped,
                  'limitations':['Derived numerical features retain the source evidence origin.',
                                 'Filtering changes extrema; raw extrema and source bytes remain retained.',
                                 'Trapezoidal area assumes linear interpolation between the retained samples; gaps are not filled.',
                                 'Area is the integral of the declared signal; no cure conversion, enthalpy or qualification is inferred.'],
                  'qualification':'NOT_QUALIFIED_SYNTHETIC_ONLY' if artifact['payload']['nature']=='synthetic' else 'NOT_QUALIFIED'}
        record = self.ledger.append('transform_run', result, [artifact['id'], output['id']])
        return {'result':record['payload'], 'record':record}

    def normalize_process_csv(self, data):
        artifact, header, rows, skipped = self._input(data)
        order = self._ref(_text(data, 'work_order_id'), 'work_order')
        nature = artifact['payload']['nature']
        if nature != order['payload'].get('nature'):
            raise ValueError('Source artifact and work-order evidence nature differ')
        channel = data.get('capture_channel', artifact['payload']['capture_channel'])
        columns = data.get('columns')
        if not isinstance(columns, dict):
            raise ValueError('columns must map process fields to source CSV columns')
        cycle_column = _column(columns, 'cycle_number', header, required=True)
        time_column = _column(columns, 'started_at', header, required=True)
        status_column = _column(columns, 'status', header)
        actual_columns = columns.get('actuals')
        if not isinstance(actual_columns, dict) or not actual_columns:
            raise ValueError('columns.actuals must name at least one signal column and unit')
        for name, config in actual_columns.items():
            if not isinstance(name,str) or not name.strip() or not isinstance(config,dict):
                raise ValueError('Each actual signal requires a named configuration')
            _column(config, 'column', header, required=True)
            _text(config, 'unit')
        prepared = []
        seen = set()
        for line, raw in rows:
            try:
                numeric = Decimal(raw[cycle_column].strip())
            except InvalidOperation as exc:
                raise ValueError('Cycle numbers must be positive integers') from exc
            if not numeric.is_finite() or numeric != numeric.to_integral_value() or not 1 <= numeric <= 2**63-1:
                raise ValueError('Cycle numbers must be positive signed-64-bit integers')
            cycle_number = int(numeric)
            if cycle_number in seen:
                raise ValueError('CSV contains a duplicate cycle number')
            seen.add(cycle_number)
            actuals = {}
            missing = []
            for name, config in actual_columns.items():
                value = raw[config['column']].strip()
                if not value:
                    missing.append(name)
                    continue
                actuals[name] = {'value':_cell(value, f'line {line} {name}')[0], 'unit':config['unit']}
            payload = {'work_order_id':order['id'], 'cycle_number':cycle_number,
                       'started_at':raw[time_column], 'actuals':actuals,
                       'status':raw[status_column].strip() if status_column else data.get('status','completed'),
                       'nature':nature, 'capture_channel':channel,
                       'source_artifact_id':artifact['id'], 'source_line':line, 'import_revision':REVISION,
                       'missing_import_signals':missing}
            prepared.append(payload)
        cycle_ids = []
        # Manufacturing validation, uniqueness enforcement and the import receipt
        # share the ledger transaction: a late bad row rolls the batch back.
        with self.ledger.transaction():
            manufacturing = Manufacturing(self.ledger)
            for payload in prepared:
                cycle_ids.append(manufacturing.record('cycle', payload, parents=[artifact['id']])['id'])
            result = {'schema':'polyforge.process_import/0.1', 'revision':REVISION,
                      'source_artifact_id':artifact['id'], 'source_sha256':artifact['payload']['sha256'],
                      'work_order_id':order['id'], 'nature':nature, 'capture_channel':channel,
                      'row_count':len(prepared), 'cycle_ids':cycle_ids,
                      'missing_signal_count':sum(len(p['missing_import_signals']) for p in prepared),
                      'skipped_blank_lines':skipped, 'input_snapshot':deepcopy(data), 'input_digest':digest(data),
                      'qualification':'NOT_QUALIFIED_SYNTHETIC_ONLY' if nature=='synthetic' else 'NOT_QUALIFIED'}
            record = self.ledger.append('process_import', result, [artifact['id'], order['id'], *cycle_ids])
        return {'result':record['payload'], 'record':record}
