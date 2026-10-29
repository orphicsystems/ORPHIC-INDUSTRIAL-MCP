"""POLYFORGE material-form, process-route and continuous-production contracts.

Route compilation checks declared contracts. It supplies neither a constitutive
model nor a machine actuation capability, and it never qualifies a process.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import math

from .ledger import digest
from .science import validate_formulation

REVISION = 'polyforge.processes/0.1'
KINDS = frozenset({'material_profile', 'material_architecture', 'process_route',
                  'intermediate', 'continuous_run', 'production_segment'})
OPERATIONS = frozenset({'compile_manufacturing_plan', 'assess_material_efficiency'})


def _route(mechanisms, forms, capabilities, parameters, intermediates=(), tool=True, physics='forming'):
    return {'mechanisms':mechanisms.split(), 'forms':forms.split(),
            'capabilities':capabilities.split(), 'parameters':parameters.split(),
            'intermediates':list(intermediates), 'tool_required':tool, 'physics':physics}


ROUTE_PROFILES = {
    'injection_moulding': _route('melt', 'pellets granules', 'temperature_control injection_unit',
        'melt_temperature mould_temperature injection_pressure', physics='injection_flow_pack_cool'),
    'extrusion_blow_moulding': _route('melt', 'pellets granules', 'temperature_control extrusion_head blow_air',
        'melt_temperature mould_temperature blow_pressure', ('parison',), physics='parison_forming_wall_distribution'),
    'injection_stretch_blow_moulding': _route('melt', 'pellets granules preform', 'temperature_control preform_conditioning stretch_rods blow_air',
        'preform_temperature stretch_ratio_axial stretch_ratio_hoop blow_pressure', ('preform',), physics='preform_conditioning_biaxial_stretch'),
    'lsr_moulding': _route('reaction', 'liquid_components reactive_mixture lsr_components', 'metering mixing heated_mould',
        'mould_temperature cure_time metering_ratio', ('reactive_mixture',), physics='reactive_flow_cure'),
    'compression_blow_forming': _route('melt', 'pellets granules preform', 'temperature_control compression_station blow_air',
        'charge_temperature compression_pressure blow_pressure', ('preform',), physics='compression_preform_blow'),
    'multilayer_coextrusion_blow_moulding': _route('melt', 'pellets granules', 'temperature_control coextrusion_head blow_air',
        'melt_temperature mould_temperature blow_pressure', ('parison',), physics='multilayer_flow_blow_interfaces'),
    'thermoforming': _route('melt', 'sheet film', 'sheet_heating forming_pressure',
        'sheet_temperature forming_pressure', ('sheet',), physics='heated_sheet_forming'),
    'twin_sheet_thermoforming': _route('melt', 'sheet', 'sheet_heating forming_pressure twin_sheet_joining',
        'sheet_temperature forming_pressure joining_pressure', ('sheet',), physics='twin_sheet_forming_joining'),
    'rotational_moulding': _route('melt', 'powder granular_powder', 'rotational_heating cooling',
        'oven_temperature rotation_rate heating_time', ('powder_charge',), physics='rotational_heat_fusion_cooling'),
    'extrusion': _route('melt', 'pellets granules', 'temperature_control extrusion_head cooling',
        'melt_temperature die_temperature line_speed', physics='extrusion_flow_cooling'),
    'reaction_injection_moulding': _route('reaction', 'liquid_components reactive_mixture', 'metering mixing mould_temperature_control',
        'mould_temperature metering_ratio reaction_time', ('reactive_mixture',), physics='mixing_reaction_flow'),
    'compression_moulding': _route('melt reaction sinter', 'powder granular_powder pellets granules sheet prepreg charge partially_cured_body', 'compression_press temperature_control',
        'mould_temperature compression_pressure hold_time', physics='compression_thermal_transformation'),
    'transfer_moulding': _route('reaction', 'powder preform charge reactive_compound partially_cured_body', 'transfer_pot heated_mould',
        'mould_temperature transfer_pressure cure_time', physics='transfer_flow_cure'),
    'sintering': _route('sinter', 'powder granular_powder powder_charge green_body', 'sintering_oven temperature_control',
        'sinter_temperature hold_time', ('powder_charge',), tool=False, physics='compaction_sintering_shrinkage'),
    'paste_extrusion': _route('sinter', 'paste paste_charge powder_with_lubricant', 'paste_extruder lubricant_removal sintering_oven',
        'extrusion_pressure lubricant_removal_temperature sinter_temperature', ('paste_charge',), physics='paste_flow_lubricant_removal_sintering'),
    'machining': _route('machining', 'stock billet rod tube sheet sintered_stock', 'machining_spindle workholding',
        'cutting_speed feed_rate', tool=False, physics='cutting_heat_deformation'),
    'coating': _route('melt reaction', 'liquid_components reactive_mixture liquid_resin powder film', 'coating_application thickness_control',
        'application_temperature coating_thickness', tool=False, physics='coating_flow_drying_or_cure'),
    'lamination': _route('melt reaction', 'film sheet prepreg', 'laminator temperature_control',
        'joining_temperature joining_pressure', physics='layer_joining_adhesion'),
}
PROCESSES = frozenset(ROUTE_PROFILES)
INTERMEDIATE_TYPES = frozenset({'parison','preform','sheet','film','powder_charge','reactive_mixture',
                               'partially_cured_body','green_body','paste_charge','stock','part','extrudate','laminate'})
MECHANISMS = frozenset({'melt','reaction','sinter','machining'})
GROUPS = {
    'length': {'mm':1.,'um':.001,'µm':.001,'nm':1e-6,'cm':10.,'m':1000.},
    'mass': {'g':1.,'mg':.001,'kg':1000.},
    'time': {'s':1.,'ms':.001,'min':60.,'h':3600.},
    'pressure': {'MPa':1.,'kPa':.001,'Pa':1e-6,'bar':.1},
    'force': {'N':1.,'kN':1000.},
    'fraction': {'fraction':1.,'1':1.,'percent':.01,'%':.01},
    'speed': {'mm/s':1.,'m/s':1000.,'m/min':1000./60.,'mm/min':1./60.},
    'feed': {'mm/rev':1.,'m/rev':1000.},
    'rotation': {'rpm':1.},
    'viscosity': {'Pa*s':1.,'mPa*s':.001,'cP':.001},
    'density': {'kg/m3':1.,'g/cm3':1000.},
}


def _object(value, field):
    if not isinstance(value,dict):raise ValueError(f'{field} must be an object')
    return value


def _text(data, field):
    value=data.get(field)
    if not isinstance(value,str) or not value.strip():raise ValueError(f'{field} must be nonempty text')
    return value


def _number(value, field, minimum=None, positive=False):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
        raise ValueError(f'{field} must be finite numeric data')
    if positive and value<=0 or minimum is not None and value<minimum:
        raise ValueError(f'{field} is outside its supported bounds')
    return float(value)


def _strings(value, field, nonempty=False):
    if not isinstance(value,list) or any(not isinstance(v,str) or not v.strip() for v in value):
        raise ValueError(f'{field} must be an array of nonempty strings')
    if nonempty and not value or len(value)!=len(set(value)):
        raise ValueError(f'{field} must contain distinct entries'+(' and be nonempty' if nonempty else ''))
    return value


def _stamp(value, field):
    if not isinstance(value,str):raise ValueError(f'{field} must be an ISO timestamp')
    try:
        result=datetime.fromisoformat(value.replace('Z','+00:00'))
        if result.tzinfo is None:raise ValueError('timezone required')
        return result.astimezone(timezone.utc)
    except ValueError as exc:
        raise ValueError(f'{field} must be an ISO timestamp with timezone') from exc


def _convert(value,unit,target,kind=None):
    _number(value,'quantity value')
    temps={'C','degC','°C','K'}
    if unit in temps or target in temps:
        if unit not in temps or target not in temps:raise ValueError('Incompatible temperature units')
        if kind=='temperature_interval':return float(value)
        if kind not in (None,'absolute_temperature'):raise ValueError('Temperature kind must be absolute_temperature or temperature_interval')
        kelvin=value if unit=='K' else value+273.15
        if kelvin<0:raise ValueError('Absolute temperature is below zero kelvin')
        return kelvin if target=='K' else kelvin-273.15
    for group in GROUPS.values():
        if unit in group and target in group:return float(value)*group[unit]/group[target]
    raise ValueError(f'Unsupported or incompatible units: {unit} -> {target}')


def _quantity(entry,field,target=None,positive=False,minimum=None):
    _object(entry,field)
    value=_number(entry.get('value'),field+'.value',minimum=minimum,positive=positive)
    unit=_text(entry,'unit')
    return _convert(value,unit,target or unit,entry.get('quantity_kind'))


def _conditions(value,field):
    _object(value,field)
    for name,entry in value.items():
        if not isinstance(name,str) or not name:raise ValueError(f'{field} requires named parameters')
        _object(entry,f'{field}.{name}')
        if entry.get('unresolved') is True:
            if 'value' in entry:raise ValueError('An unresolved quantity must not contain an invented value')
            continue
        unit=_text(entry,'unit');kind=entry.get('quantity_kind')
        if 'value' in entry:
            _quantity(entry,f'{field}.{name}')
            if 'min' in entry or 'max' in entry:raise ValueError('Use a value or bounds, not both')
        elif 'min' in entry and 'max' in entry:
            low=_convert(_number(entry['min'],'minimum'),unit,unit,kind)
            high=_convert(_number(entry['max'],'maximum'),unit,unit,kind)
            if low>high:raise ValueError('Parameter minimum exceeds maximum')
        else:raise ValueError(f'{field}.{name} requires explicit value, bounds or unresolved state')
    return value


def _parameter_unit(name, declared_unit):
    if name.endswith('_temperature'):return 'K'
    if name.endswith('_pressure'):return 'MPa'
    if name.endswith('_time'):return 's'
    if name.startswith('stretch_ratio') or name=='metering_ratio':return 'fraction'
    if name=='rotation_rate':return 'rpm'
    if name=='coating_thickness':return 'mm'
    if name in ('cutting_speed','line_speed'):return 'mm/s'
    if name=='feed_rate':return 'mm/rev' if declared_unit in GROUPS['feed'] else 'mm/s'
    return None


class Processes:
    def __init__(self,ledger):self.ledger=ledger

    def _ref(self,key,expected):
        if not isinstance(key,str) or not key:raise ValueError('Retained record ID required')
        record=self.ledger.get(key)
        expected={expected} if isinstance(expected,str) else expected
        if record['kind'] not in expected:raise ValueError(f'Record must reference {sorted(expected)}')
        return record

    def _sources(self,data,required=True):
        ids=_strings(data.get('source_ids',[]),'source_ids',nonempty=required)
        for key in ids:self._ref(key,{'source','evidence_artifact'})
        return ids

    def record(self,kind,data,parents=None):
        data=deepcopy(_object(data,'process record'))
        links=list(_strings([] if parents is None else parents,'parents'))
        if kind=='material_profile':result,required=self._material_profile(data)
        elif kind=='material_architecture':result,required=self._architecture(data)
        elif kind=='process_route':result,required=self._process_route(data)
        elif kind=='intermediate':result,required=self._intermediate(data)
        elif kind=='continuous_run':result,required=self._continuous_run(data)
        elif kind=='production_segment':result,required=self._segment(data)
        else:raise ValueError('Unsupported process record kind')
        result.update(revision=REVISION,input_digest=digest(data),qualification='NOT_QUALIFIED')
        return self.ledger.append(kind,result,list(dict.fromkeys(links+required)))

    def _material_profile(self,data):
        grade=self._ref(data.get('grade_id'),'grade')
        for field in ('polymer_family','supplied_form'):_text(data,field)
        if data.get('mechanism') not in MECHANISMS:raise ValueError('Unsupported transformation mechanism')
        routes=_strings(data.get('supported_routes'),'supported_routes',nonempty=True)
        if any(route not in PROCESSES for route in routes):raise ValueError('Unknown supported route')
        assumptions=_strings(data.get('assumptions',[]),'assumptions')
        sources=self._sources(data)
        if 'properties' in data:_conditions(data['properties'],'properties')
        return dict(data,assumptions=assumptions,status='declared',
                    property_policy='Only supplied properties are retained; missing values remain unknown'),[grade['id']]+sources

    def _architecture(self,data):
        _text(data,'name')
        topology=data.get('topology')
        if topology not in {'multilayer','coating','liner','assembly','blend'}:raise ValueError('Unsupported material architecture topology')
        if topology=='blend':
            if data.get('layers') or data.get('interfaces'):raise ValueError('A blend uses one formulation basis; do not double-count it as layers')
            normalized=validate_formulation(data.get('formulation'))
            grade_ids=[]
            for ingredient in data['formulation']['ingredients']:
                if ingredient.get('grade_id'):
                    grade_ids.append(self._ref(ingredient['grade_id'],'grade')['id'])
            return dict(data,layers=[],interfaces=[],normalized_formulation=normalized,
                        status='declared',unknown_components_retained=True),grade_ids
        if 'formulation' in data:raise ValueError('Use separate blend and layered revisions rather than duplicate composition bases')
        layers=data.get('layers')
        if not isinstance(layers,list) or not layers:raise ValueError('Architecture requires layers/components')
        ids=[];links=[];known=0.;missing=[]
        for layer in layers:
            _object(layer,'layer');identity=_text(layer,'id');_text(layer,'function')
            if identity in ids:raise ValueError('Duplicate layer ID')
            ids.append(identity)
            if layer.get('grade_id'):
                if layer.get('unresolved') is True:raise ValueError('A layer identity must be resolved or explicitly unknown, not both')
                links.append(self._ref(layer['grade_id'],'grade')['id'])
            elif layer.get('unresolved') is not True:raise ValueError('Layer requires a grade or explicit unresolved identity')
            if layer.get('thickness') is not None:
                known+=_quantity(layer['thickness'],'layer thickness','mm',positive=True)
            else:missing.append(identity)
        interfaces=data.get('interfaces',[])
        if not isinstance(interfaces,list):raise ValueError('interfaces must be an array')
        edges=set();graph={identity:[] for identity in ids}
        for interface in interfaces:
            _object(interface,'interface')
            a=_text(interface,'from');b=_text(interface,'to');_text(interface,'joining')
            if a not in graph or b not in graph or a==b:raise ValueError('Interface references invalid layers or a self-cycle')
            if (a,b) in edges:raise ValueError('Duplicate interface')
            if topology!='assembly' and ids.index(b)!=ids.index(a)+1:raise ValueError('Layer interfaces must follow ordered adjacent layers')
            if not isinstance(interface.get('requirements'),list):raise ValueError('Interface requirements must be explicitly retained as an array')
            edges.add((a,b));graph[a].append(b)
        visiting=set();visited=set()
        def visit(node):
            if node in visiting:raise ValueError('Material architecture contains a cycle')
            if node in visited:return
            visiting.add(node)
            for child in graph[node]:visit(child)
            visiting.remove(node);visited.add(node)
        for node in ids:visit(node)
        if topology!='assembly' and edges!={(ids[i],ids[i+1]) for i in range(len(ids)-1)}:
            raise ValueError('Every ordered layer boundary needs an explicit joining interface')
        total=None;closure='underdetermined' if missing else 'closed'
        tolerance=_quantity(data['thickness_tolerance'],'thickness_tolerance','mm',minimum=0) if 'thickness_tolerance' in data else 1e-9
        if 'total_thickness' in data:
            total=_quantity(data['total_thickness'],'total thickness','mm',positive=True)
            if known>total+tolerance or not missing and abs(known-total)>tolerance:
                raise ValueError('Layer thicknesses do not close to the declared total')
        elif not missing:total=known
        return dict(data,interfaces=interfaces,known_thickness_mm=known,total_thickness_mm=total,
                    thickness_closure=closure,unknown_thickness_layer_ids=missing,
                    layer_order='As listed; no missing material or thickness is inferred',status='declared'),links

    def _process_route(self,data):
        _text(data,'name')
        profile=self._ref(data.get('material_profile_id'),'material_profile')
        route=data.get('route')
        if route not in PROCESSES:raise ValueError('Unsupported process route')
        types=_strings(data.get('intermediate_types',[]),'intermediate_types')
        if any(item not in INTERMEDIATE_TYPES for item in types):raise ValueError('Unknown intermediate type')
        capabilities=_strings(data.get('required_capabilities',[]),'required_capabilities')
        _conditions(data.get('conditions',{}),'conditions')
        return dict(data,intermediate_types=types,required_capabilities=capabilities,status='declared'),[profile['id']]

    def _intermediate(self,data):
        _text(data,'name')
        if data.get('type') not in INTERMEDIATE_TYPES:raise ValueError('Unknown intermediate type')
        grade=self._ref(data.get('grade_id'),'grade');sources=self._sources(data)
        state=_conditions(data.get('state'),'state')
        if not state:raise ValueError('Intermediate state requires explicit quantities or unresolved values')
        for name in ('cure_fraction','conversion','porosity','active_fraction'):
            entry=state.get(name)
            if entry and not entry.get('unresolved') and 'value' in entry:
                fraction=_quantity(entry,name,'fraction')
                if not 0<=fraction<=1:raise ValueError(f'{name} is not a closed fraction')
        return dict(data,record_role='declared_material_state',status='declared'),[grade['id']]+sources

    def _continuous_run(self,data):
        _text(data,'name')
        machine=self._ref(data.get('machine_id'),'machine')
        route=self._ref(data.get('route_id'),'process_route')
        profile=self._ref(route['payload']['material_profile_id'],'material_profile')
        if route['payload']['route'] not in machine['payload'].get('processes',[]):raise ValueError('Run route is not declared by this machine')
        grades=data.get('grade_ids')
        if grades is None:grades=[_text(data,'grade_id')]
        _strings(grades,'grade_ids',nonempty=True)
        for key in grades:self._ref(key,'grade')
        if profile['payload']['grade_id'] not in grades:raise ValueError('Run grades must include the route material profile grade')
        lots=_strings(data.get('lot_ids'),'lot_ids',nonempty=True)
        for key in lots:
            if self._ref(key,'lot')['payload'].get('grade_id') not in grades:raise ValueError('Run lot belongs to an undeclared grade')
        started=_stamp(data.get('started_at'),'started_at')
        ended=_stamp(data['ended_at'],'ended_at') if data.get('ended_at') is not None else None
        if ended is not None and ended<=started:raise ValueError('Run end must follow its start')
        nature=data.get('nature',machine['payload'].get('nature'))
        if nature not in {'physical','synthetic'}:raise ValueError('Run nature must be physical or synthetic')
        if nature=='physical' and any(self.ledger.get(key)['payload'].get('nature')=='synthetic' for key in lots+[machine['id']]):
            raise ValueError('Synthetic machine or lot cannot support a physical run')
        feeds=data.get('feed_intervals',[])
        if not isinstance(feeds,list):raise ValueError('feed_intervals must be an array')
        for feed in feeds:
            _object(feed,'feed interval')
            if feed.get('lot_id') not in lots:raise ValueError('Feed interval references a lot outside the run')
            begin=_stamp(feed.get('started_at'),'feed started_at');end=_stamp(feed.get('ended_at'),'feed ended_at')
            if begin<started or end<=begin or ended is not None and end>ended:raise ValueError('Feed interval lies outside the retained run')
        sources=self._sources(data,required=False)
        return dict(data,grade_ids=grades,lot_ids=lots,feed_intervals=feeds,nature=nature,
                    status='closed' if ended is not None else 'open',execution_authorized=False,
                    lineage_policy='Declared time/lot associations, not inferred exact molecular genealogy'),[machine['id'],route['id']]+grades+lots+sources

    def _segment(self,data):
        run=self._ref(data.get('run_id'),'continuous_run');payload=run['payload']
        start=_stamp(data.get('started_at'),'started_at');end=_stamp(data.get('ended_at'),'ended_at')
        run_start=_stamp(payload['started_at'],'run start')
        run_end=_stamp(payload['ended_at'],'run end') if payload.get('ended_at') is not None else None
        if end<=start or start<run_start or run_end is not None and end>run_end:raise ValueError('Segment interval must lie inside the retained run')
        lots=_strings(data.get('lot_ids'),'lot_ids',nonempty=True)
        if not set(lots).issubset(payload['lot_ids']):raise ValueError('Segment references a lot outside the run')
        _text(data,'output_form')
        mapping=data.get('mapping_basis')
        if mapping not in {'recorded','transport_lag_model'}:raise ValueError('Unknown time/lot mapping basis')
        sources=self._sources(data,required=mapping=='recorded')
        result=dict(data,nature=payload['nature'],exact_genealogy=False)
        if mapping=='recorded':
            result.update(genealogy_precision='recorded_interval_association',genealogy_status='declared',
                          genealogy_assumptions='Source-linked recorded association; no molecular ancestry or mixed fraction inferred')
        else:
            assumptions=_object(data.get('lag_assumptions'),'lag_assumptions')
            _text(assumptions,'model_revision')
            lag=_quantity(assumptions.get('lag'),'transport lag','s',minimum=0)
            uncertainty=_quantity(assumptions.get('uncertainty'),'lag uncertainty','s',minimum=0)
            try:
                begin=start-timedelta(seconds=lag+uncertainty)
                finish=end-timedelta(seconds=lag-uncertainty)
            except OverflowError as exc:
                raise ValueError('Transport lag exceeds the supported timestamp range') from exc
            reasons=[]
            if begin<run_start or run_end is not None and finish>run_end:
                reasons.append('Estimated input interval extends outside retained run boundaries')
            feeds=payload.get('feed_intervals',[])
            possible={feed['lot_id'] for feed in feeds if _stamp(feed['started_at'],'feed start')<finish and _stamp(feed['ended_at'],'feed end')>begin}
            if not feeds:reasons.append('No timed lot-feed observations are retained')
            else:
                intervals=sorted((max(begin,_stamp(feed['started_at'],'feed start')),min(finish,_stamp(feed['ended_at'],'feed end'))) for feed in feeds if _stamp(feed['started_at'],'feed start')<finish and _stamp(feed['ended_at'],'feed end')>begin)
                cursor=begin;gap=False
                for a,b in intervals:
                    if a>cursor:gap=True
                    cursor=max(cursor,b)
                if gap or cursor<finish:reasons.append('Timed lot-feed observations do not cover the full estimated input interval')
            if possible-set(lots):reasons.append('Declared segment lot set omits possible input lots in the lag interval')
            result.update(genealogy_precision='estimated_transport_lag',genealogy_status='underdetermined' if reasons else 'estimated',
                          estimated_input_interval={'started_at':begin.isoformat(),'ended_at':finish.isoformat()},
                          possible_input_lot_ids=sorted(possible),genealogy_reasons=reasons,
                          genealogy_assumptions='Declared transport delay plus/minus supplied uncertainty; no mixture weights or exact change point inferred')
        return result,[run['id']]+lots+sources

    def operate(self,operation,data):
        data=deepcopy(_object(data,'process operation'))
        if operation=='compile_manufacturing_plan':
            kind='manufacturing_plan';result,parents=self._compile(data)
        elif operation=='assess_material_efficiency':
            kind='material_efficiency_assessment';result,parents=self._efficiency(data)
        else:raise ValueError('Unsupported process operation')
        result.update(revision=REVISION,input_snapshot=data,input_digest=digest(data))
        record=self.ledger.append(kind,result,list(dict.fromkeys(parents)))
        return {'result':record['payload'],'record':record}

    def _compile(self,data):
        route=self._ref(data.get('route_id'),'process_route')
        machine=self._ref(data.get('machine_id'),'machine')
        profile=self._ref(route['payload']['material_profile_id'],'material_profile')
        grade=self._ref(profile['payload']['grade_id'],'grade')
        route_data=route['payload'];material=profile['payload'];spec=ROUTE_PROFILES[route_data['route']]
        parents=[route['id'],machine['id'],profile['id'],grade['id']]
        diagnostics=[];warnings=[]
        def problem(field,message):diagnostics.append({'field':field,'message':message})
        if route_data['route'] not in material['supported_routes']:problem('material.supported_routes','Material profile does not declare this route')
        if material['mechanism'] not in spec['mechanisms']:problem('material.mechanism','Declared transformation mechanism is incompatible with this route')
        if material['supplied_form'] not in spec['forms']:problem('material.supplied_form','Supplied form is incompatible with this route profile')
        family=''.join(c for c in material['polymer_family'].upper() if c.isalnum())
        if family in {'PTFE','POLYTETRAFLUOROETHYLENE','UHMWPE','ULTRAHIGHMOLECULARWEIGHTPOLYETHYLENE'} and route_data['route']=='injection_moulding':
            problem('material.polymer_family','Conventional PTFE/UHMW-PE is not automatically eligible for ordinary melt injection; a separately supported specialized grade/process is required')
        if route_data['route'] not in machine['payload'].get('processes',[]):problem('machine.processes','Machine does not declare the selected route')
        capabilities=machine['payload'].get('additional_capabilities',[])
        if not isinstance(capabilities,list) or any(not isinstance(v,str) for v in capabilities):
            capabilities=[];problem('machine.additional_capabilities','Machine auxiliary capabilities are unresolved')
        required=set(spec['capabilities'])|set(route_data['required_capabilities'])
        for capability in sorted(required):
            if capability.startswith(('physics:','solver:')):
                problem('required_capabilities','External physics capability is not registered: '+capability)
            elif capability not in capabilities:problem('machine.additional_capabilities','Missing declared auxiliary capability: '+capability)
        for intermediate in spec['intermediates']:
            if intermediate not in route_data['intermediate_types']:problem('intermediate_types','Missing declared intermediate: '+intermediate)
        for parameter in spec['parameters']:
            condition=route_data['conditions'].get(parameter)
            if condition is None or condition.get('unresolved') is True:
                problem('conditions.'+parameter,'Required process quantity or bounds are unresolved')
                continue
            expected=_parameter_unit(parameter,condition.get('unit'))
            try:
                values=[condition['value']] if 'value' in condition else [condition['min'],condition['max']]
                if expected:
                    converted=[_convert(value,condition['unit'],expected,condition.get('quantity_kind')) for value in values]
                    if expected=='K' and condition.get('quantity_kind')=='temperature_interval':raise ValueError('Absolute temperature required')
                    if expected in ('s','fraction','mm','rpm','mm/s','mm/rev') and any(value<=0 for value in converted):raise ValueError('Positive process quantity required')
            except (ValueError,KeyError):
                problem('conditions.'+parameter,'Parameter units, quantity kind or bounds are incompatible with the process quantity')
            if parameter=='metering_ratio' and condition.get('basis') not in ('as_supplied_mass_A_to_B','as_supplied_volume_A_to_B'):
                problem('conditions.metering_ratio.basis','Declare supplied A:B mass or volume ratio; reactive-equivalent ratios are different quantities')
        for parameter,condition in route_data['conditions'].items():
            if condition.get('unresolved') is True and parameter not in spec['parameters']:problem('conditions.'+parameter,'Declared condition remains unresolved')
        if data.get('tool_id'):
            tool=self._ref(data['tool_id'],'tool');parents.append(tool['id'])
            if tool['payload'].get('process')!=route_data['route']:problem('tool.process','Tool process differs from the selected route')
            part=self._ref(tool['payload'].get('part_id'),'part');parents.append(part['id'])
            if part['payload'].get('grade_id')!=material['grade_id']:problem('tool.part.grade_id','Tool part grade differs from the selected material profile')
        elif spec['tool_required']:problem('tool_id','This route requires an explicitly bound tool')
        architecture=None
        if data.get('architecture_id'):
            architecture=self._ref(data['architecture_id'],'material_architecture');parents.append(architecture['id'])
            arch=architecture['payload']
            if arch['topology']!='blend':
                bindings=_object(data.get('layer_profile_ids',{}),'layer_profile_ids')
                layer_grades=[]
                for layer in arch['layers']:
                    if layer.get('unresolved') or not layer.get('grade_id'):
                        problem('architecture.layers.'+layer['id'],'Material identity remains unresolved');continue
                    layer_grades.append(layer['grade_id'])
                    if layer['grade_id']==material['grade_id']:continue
                    key=bindings.get(layer['id'])
                    if not key:problem('architecture.layer_profile_ids.'+layer['id'],'A distinct grade requires an exact material-profile revision');continue
                    selected=self._ref(key,'material_profile');parents.append(selected['id'])
                    if selected['payload']['grade_id']!=layer['grade_id'] or route_data['route'] not in selected['payload']['supported_routes']:
                        problem('architecture.layer_profile_ids.'+layer['id'],'Layer profile does not match its grade and route')
                    if selected['payload']['mechanism'] not in spec['mechanisms'] or selected['payload']['supplied_form'] not in spec['forms']:
                        problem('architecture.layer_profile_ids.'+layer['id'],'Layer mechanism or supplied form is incompatible with the selected route')
                if layer_grades and material['grade_id'] not in layer_grades:problem('architecture.grade_id','The selected profile grade is absent from the architecture')
                if arch.get('thickness_closure')=='underdetermined':problem('architecture.thickness','Layer thickness remains underdetermined')
                if any(interface['joining']=='unresolved' for interface in arch['interfaces']):problem('architecture.interfaces','Joining mechanism remains unresolved')
            elif arch.get('normalized_formulation',{}).get('diagnostics'):
                warnings.append('Blend accounting retains unresolved composition/chemistry; no performance inference is made')
        if route_data['route']=='multilayer_coextrusion_blow_moulding' and (not architecture or architecture['payload']['topology']!='multilayer'):
            problem('architecture_id','Multilayer coextrusion requires an explicit multilayer architecture')
        if route_data.get('require_physics_model') is True:
            problem('physics_models','The required external physics model is not registered')
        status='blocked' if diagnostics else 'ready'
        nature=machine['payload'].get('nature')
        plan={'schema':'polyforge.manufacturing_plan/0.1','compiler_revision':REVISION,
              'route_id':route['id'],'machine_id':machine['id'],'material_profile_id':profile['id'],
              'tool_id':data.get('tool_id'),'architecture_id':data.get('architecture_id'),
              'route':route_data['route'],'grade_id':grade['id'],'mechanism':material['mechanism'],
              'supplied_form':material['supplied_form'],'required_capabilities':sorted(required),
              'conditions':deepcopy(route_data['conditions']),'intermediate_types':list(route_data['intermediate_types']),
              'input_records':{record_id:self.ledger.get(record_id)['hash'] for record_id in dict.fromkeys(parents)},
              'status':status,'machine_write_enabled':False,'execution_authorized':False,
              'qualification':'NOT_QUALIFIED_SYNTHETIC_ONLY' if nature=='synthetic' else 'NOT_QUALIFIED'}
        return {'status':status,'diagnostics':diagnostics,'warnings':warnings,'plan':plan,'digest':digest(plan),
                'physics_models':[{'capability':spec['physics'],'registered':False,'status':'external_model_required_for_prediction'}],
                'interpretation':'Ready denotes encoded parameter/capability contracts only; no machine command, constitutive prediction or process qualification.'},parents

    def _efficiency(self,data):
        _text(data,'boundary')
        fields=('input_mass','accepted','runner_trim','startup','changeover','reject','recovered','inventory_change')
        masses={};reasons=[]
        for field in fields:
            entry=data.get(field)
            if entry is None:
                masses[field]=None;reasons.append('Missing explicit mass: '+field)
            else:masses[field]=_quantity(entry,field,'g',minimum=None if field=='inventory_change' else 0)
        basis=data.get('input_basis')
        if basis not in {'gross_processed','external_net'}:reasons.append('input_basis must explicitly name gross_processed or external_net')
        recovery=data.get('recovery_disposition')
        if masses['recovered'] not in (None,0) and recovery not in {'retained','exported','reused_within_boundary'}:
            reasons.append('Recovered mass needs an explicit recovery_disposition')
        categories=data.get('recovery_source_categories',[])
        _strings(categories,'recovery_source_categories')
        losses=('runner_trim','startup','changeover','reject')
        if any(name not in losses for name in categories):raise ValueError('Recovery source categories must be named loss streams, not accepted material')
        if masses['recovered'] not in (None,0) and not categories:reasons.append('Recovery source categories are unresolved')
        gross_loss=None if any(masses[k] is None for k in losses) else math.fsum(masses[k] for k in losses)
        available=None if any(masses[k] is None for k in categories) else math.fsum(masses[k] for k in categories)
        if gross_loss is not None and masses['recovered'] is not None and masses['recovered']>gross_loss+1e-9:
            raise ValueError('Recovered mass exceeds all generated loss streams')
        if masses['recovered'] is not None and categories and available is not None and masses['recovered']>available+1e-9:
            raise ValueError('Recovered mass exceeds its declared source streams')
        accounted=None;difference=None;discarded=None
        if all(masses[field] is not None for field in fields):
            accounted=masses['accepted']+gross_loss+masses['inventory_change']
            if basis=='external_net' and recovery=='reused_within_boundary':accounted-=masses['recovered']
            difference=masses['input_mass']-accounted
            discarded=gross_loss-masses['recovered']
            tolerance=_quantity(data['closure_tolerance'],'closure_tolerance','g',minimum=0) if data.get('closure_tolerance') is not None else 1e-9*max(1,masses['input_mass'])
            if abs(difference)>tolerance:reasons.append('Mass closure mismatch within the declared boundary/input basis')
            if masses['input_mass']==0:reasons.append('Positive input mass is required to assess yield')
        else:tolerance=None
        ready=not reasons
        sources=self._sources(data,required=False)
        result={'schema':'polyforge.material_efficiency/0.1','status':'ready' if ready else 'blocked',
                'boundary':data['boundary'],'input_basis':basis,'masses_g':masses,
                'accounted_mass_g':accounted,'closure_difference_g':difference,'closure_tolerance_g':tolerance,
                'gross_generated_loss_g':gross_loss,'discarded_loss_g':discarded,
                'accepted_yield':masses['accepted']/masses['input_mass'] if ready else None,
                'recovery_source_categories':categories,'recovery_disposition':recovery,
                'reasons':reasons,'qualification':'NOT_QUALIFIED','output_origin':'declared_mass_accounting',
                'assumptions':['Accepted and loss categories are mutually exclusive generated streams.',
                               'Recovered mass is a subset of declared loss streams and is never added as an extra output.',
                               'For external_net with internal reuse, recovered flow is subtracted once from generated streams.',
                               'inventory_change names other material accumulation, excluding recovered material already counted in a loss stream.',
                               'Recoverability, permitted regrind and retained properties are not established by mass accounting.']}
        return result,sources

    def state(self):
        return {kind:len(self.ledger.list(kind)) for kind in KINDS}
