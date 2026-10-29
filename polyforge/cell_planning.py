"""Source-declared, nonpreemptive calendar proposals; no dispatch or reservation."""
from collections import defaultdict
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import math

from .ledger import canonical, digest
from .materials import derived_nature, require_use

KINDS = frozenset({'cell_resource', 'cell_task'})
OPERATIONS = frozenset({'plan_cell_capacity'})
REVISION = 'polyforge.cell_planning/0.1'
SOURCES = {'source', 'claim', 'evidence_artifact'}
PRIORITY = {'paid_production': 0, 'cnc_tooling': 1, 'development': 2}
FLAGS = {'dispatch_authorized': False, 'reservation_created': False, 'production_authorized': False,
         'procurement_authorized': False, 'machine_write_enabled': False,
         'actual_capacity_established': False, 'physical_qualification_established': False}


def obj(value, name, allowed):
    if not isinstance(value, dict) or set(value)-set(allowed):
        raise ValueError('Unsupported '+name+' object or fields')
    return value


def text(value, name, limit=1000):
    if not isinstance(value, str) or not value.strip() or len(value)>limit:
        raise ValueError(name+' requires bounded nonempty text')
    return value


def ids(value, name, minimum=0, maximum=64):
    if not isinstance(value, list) or not minimum<=len(value)<=maximum or any(not isinstance(v, str) or not v for v in value) or len(set(value))!=len(value):
        raise ValueError(name+' requires bounded distinct record IDs')
    return value


def integer(value, name, low, high):
    if type(value) is not int or not low<=value<=high:
        raise ValueError(name+' requires a bounded integer')
    return value


def stamp(value, name):
    text(value, name, 100)
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if result.tzinfo is None or result.utcoffset() is None:
            raise ValueError('Timezone absent')
        return result.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise ValueError(name+' requires a timezone-aware ISO timestamp') from exc


def iso(value):
    return value.isoformat()


def subtract(value, duration):
    try:
        return value-duration
    except OverflowError:
        return datetime.min.replace(tzinfo=timezone.utc)


class CellPlanning:
    def __init__(self, service):
        self.service=service
        self.ledger=service.ledger

    def ref(self, key, kind=None):
        record=self.ledger.get(text(key, 'record ID'))
        if kind and record['kind'] not in ({kind} if isinstance(kind, str) else kind):
            raise ValueError('Cell planning reference has the wrong kind')
        return record

    def sources(self, value):
        values=ids(value, 'source_ids', 1)
        for key in values:
            self.ref(key, SOURCES)
        return values

    def _resource(self, data):
        obj(data, 'cell resource', {'name','resource_type','machine_id','capacity','availability','source_ids','purpose'})
        text(data.get('name'), 'Resource name')
        kind=data.get('resource_type')
        if kind not in ('machine','staff_pool'):
            raise ValueError('Resource type must be machine or staff_pool')
        if 'capacity' not in data or 'availability' not in data:
            raise ValueError('Capacity and availability must be explicit, including null unknowns')
        parents=self.sources(data.get('source_ids'))
        if kind=='machine':
            machine=self.ref(data.get('machine_id'), 'machine')
            parents.append(machine['id'])
            integer(data['capacity'], 'Machine capacity', 1, 1)
        else:
            if 'machine_id' in data:
                raise ValueError('Staff pools cannot claim a machine identity')
            if data['capacity'] is not None:
                integer(data['capacity'], 'Declared staff capacity', 1, 5)
        availability=data['availability']
        if availability is not None:
            if not isinstance(availability, list) or len(availability)>64:
                raise ValueError('Availability supports at most 64 declared windows')
            windows=[]
            for window in availability:
                obj(window, 'availability window', {'start','end'})
                start,end=stamp(window.get('start'),'Availability start'),stamp(window.get('end'),'Availability end')
                if not start<end:
                    raise ValueError('Availability windows require start before end')
                windows.append((start,end))
            merged=[]
            for start,end in sorted(windows):
                if merged and start<=merged[-1][1]:
                    merged[-1]=(merged[-1][0], max(merged[-1][1],end))
                else:
                    merged.append((start,end))
            availability=[{'start':iso(start),'end':iso(end)} for start,end in merged]
        payload=deepcopy(data)
        payload['availability']=availability
        payload['diagnostics']=[key+'_unreported' for key in ('capacity','availability') if data[key] is None]
        return payload,parents

    def _scope(self, data):
        if ('work_order_id' in data)==('definition_id' in data):
            raise ValueError('Task needs exactly one work_order_id or definition_id')
        if 'definition_id' in data:
            definition=self.ref(data['definition_id'], 'material_definition')
            d=definition['payload']
            material=self.ref(d.get('material_id'),'material')
            scope={'definition_id':definition['id'],'material_id':material['id']}
            parents=[definition['id'],material['id']]
            for field,kind in (('grade_id','grade'),('formulation_id','formulation_revision')):
                if d.get(field):
                    scope[field]=self.ref(d[field],kind)['id']
                    parents.append(scope[field])
            return scope,parents
        order=self.ref(data['work_order_id'],'work_order')
        part=self.ref(order['payload'].get('part_id'),'part')
        grade=self.ref(part['payload'].get('grade_id'),'grade')
        material=self.ref(grade['payload'].get('material_id'),'material')
        scope={'work_order_id':order['id'],'part_id':part['id'],'grade_id':grade['id'],'material_id':material['id']}
        parents=[order['id'],part['id'],grade['id'],material['id']]
        for field,kind in (('machine_id','machine'),('tool_id','tool'),('recipe_id','recipe'),('lot_id','lot'),('assembly_id','assembly')):
            if order['payload'].get(field):
                scope[field]=self.ref(order['payload'][field],kind)['id']
                parents.append(scope[field])
        return scope,parents

    def _task(self, data):
        obj(data, 'cell task', {'name','category','work_order_id','definition_id','resource_requirements',
            'duration_minutes','earliest_start','deadline','depends_on_ids','source_ids','purpose'})
        text(data.get('name'),'Task name')
        if not isinstance(data.get('category'),str) or data['category'] not in PRIORITY:
            raise ValueError('Unknown cell task category')
        if data['category']=='paid_production' and 'work_order_id' not in data:
            raise ValueError('Paid production requires an exact work_order_id')
        duration=data.get('duration_minutes')
        if isinstance(duration,bool) or not isinstance(duration,(float,int)) or not math.isfinite(duration) or not 1<=duration<=10080:
            raise ValueError('Task duration requires 1..10080 finite minutes')
        start,end=stamp(data.get('earliest_start'),'Earliest start'),stamp(data.get('deadline'),'Deadline')
        if not start<end:
            raise ValueError('Task deadline must follow earliest_start')
        parents=self.sources(data.get('source_ids'))
        scope,links=self._scope(data)
        parents+=links
        requirements=data.get('resource_requirements')
        if not isinstance(requirements,list) or not 1<=len(requirements)<=16:
            raise ValueError('Task requires 1..16 explicit resource requirements')
        seen=set()
        staff=False
        for requirement in requirements:
            obj(requirement,'resource requirement',{'resource_id','units'})
            if set(requirement)!={'resource_id','units'}:
                raise ValueError('Resource requirement needs resource_id and units')
            resource=self.ref(requirement['resource_id'],'cell_resource')
            if resource['id'] in seen:
                raise ValueError('Task cannot repeat a resource requirement')
            seen.add(resource['id'])
            parents.append(resource['id'])
            integer(requirement['units'],'Required resource units',1,5)
            if resource['payload']['resource_type']=='staff_pool':
                staff=True
            else:
                integer(requirement['units'],'Exact machine requirement',1,1)
                if data['category']=='paid_production' and resource['payload']['machine_id']!=scope.get('machine_id'):
                    raise ValueError('Paid production resource differs from its work-order machine')
        dependencies=ids(data.get('depends_on_ids'),'depends_on_ids')
        for key in dependencies:
            parents.append(self.ref(key,'cell_task')['id'])
        payload=deepcopy(data)
        diagnostics=[] if staff else ['staff_requirement_unreported']
        if data['category']=='paid_production' and not any(self.ref(r['resource_id'],'cell_resource')['payload']['resource_type']=='machine' for r in requirements):
            diagnostics.append('machine_requirement_unreported')
        payload.update(earliest_start=iso(start),deadline=iso(end),scope=scope,diagnostics=diagnostics)
        return payload,parents

    def record(self, kind, data, parents=None):
        if kind not in KINDS:
            raise ValueError('Unsupported cell planning record kind')
        data=deepcopy(data)
        canonical(data)
        payload,links=self._resource(data) if kind=='cell_resource' else self._task(data)
        links=list(dict.fromkeys(links+ids(parents or [],'parents')))
        purpose=data.get('purpose','research')
        require_use(self.ledger,links,purpose)
        payload.update(schema='polyforge.'+kind+'/0.1',revision=REVISION,purpose=purpose,
            nature=derived_nature(self.ledger,links,default='reported'),**FLAGS)
        return self.ledger.append(kind,payload,links)

    @staticmethod
    def _fits(task, start, end, resources, busy):
        for requirement in task['resource_requirements']:
            key=requirement['resource_id']
            resource=resources[key]
            if resource['capacity'] is None or resource['availability'] is None:
                return False
            if not any(a<=start and end<=b for a,b in resource['_windows']):
                return False
            events=defaultdict(int)
            events[start]+=requirement['units']
            events[end]-=requirement['units']
            for a,b,units,_ in busy[key]:
                if a<end and start<b:
                    events[max(a,start)]+=units
                    events[min(b,end)]-=units
            used=0
            for instant,delta in sorted(events.items()):
                used+=delta
                if instant<end and used>resource['capacity']:
                    return False
        return True

    @staticmethod
    def _allocate(task, start, end, busy):
        for requirement in task['resource_requirements']:
            busy[requirement['resource_id']].append((start,end,requirement['units'],task['id']))

    def _plan(self, data):
        obj(data,'capacity plan',{'resource_ids','task_ids','as_of','horizon_end','protected_commitments','purpose'})
        resource_ids=ids(data.get('resource_ids'),'resource_ids',1,16)
        task_ids=ids(data.get('task_ids'),'task_ids',1,64)
        start,end=stamp(data.get('as_of'),'Plan as_of'),stamp(data.get('horizon_end'),'Plan horizon_end')
        if not timedelta(0)<end-start<=timedelta(days=31):
            raise ValueError('Planning horizon must be positive and at most31days')
        purpose=data.get('purpose','research')
        records=[self.ref(key,'cell_resource') for key in resource_ids]
        task_records=[self.ref(key,'cell_task') for key in task_ids]
        parents=resource_ids+task_ids
        require_use(self.ledger,parents,purpose)
        resources={record['id']:deepcopy(record['payload']) for record in records}
        tasks={record['id']:dict(deepcopy(record['payload']),id=record['id']) for record in task_records}
        machines=[]
        for resource in resources.values():
            if resource['resource_type']=='machine':
                machines.append(resource['machine_id'])
            resource['_windows']=[] if resource['availability'] is None else [
                (stamp(window['start'],'Availability'),stamp(window['end'],'Availability')) for window in resource['availability']]
        if len(machines)!=len(set(machines)):
            raise ValueError('Selected resource revisions duplicate an exact machine')
        if sum(resource['resource_type']=='staff_pool' for resource in resources.values())>1:
            raise ValueError('Select one aggregate staff pool to avoid counting people twice')
        # Resolve the selected dependency DAG. Dependencies outside this plan
        # remain unknown rather than being assumed completed.
        visited,active,order=set(),set(),[]
        def visit(key):
            if key in active:
                raise ValueError('Cell task dependency cycle')
            if key in visited:
                return
            active.add(key)
            for dependency in sorted(tasks[key]['depends_on_ids']):
                if dependency in tasks:
                    visit(dependency)
            active.remove(key)
            visited.add(key)
            order.append(key)
        for key in sorted(tasks):
            visit(key)
        raw=data.get('protected_commitments',[])
        if not isinstance(raw,list) or len(raw)>64:
            raise ValueError('Protected commitments must be a bounded list')
        fixed={}
        for commitment in raw:
            obj(commitment,'protected commitment',{'task_id','start','end','source_id'})
            if set(commitment)!={'task_id','start','end','source_id'}:
                raise ValueError('Protected commitment needs exact task/start/end/source')
            key=text(commitment['task_id'],'Protected task ID')
            if key not in tasks or key in fixed or tasks[key]['category']!='paid_production':
                raise ValueError('Protect each selected paid task once')
            source=self.ref(commitment['source_id'],SOURCES)
            parents.append(source['id'])
            a,b=stamp(commitment['start'],'Committed start'),stamp(commitment['end'],'Committed end')
            task=tasks[key]
            duration=timedelta(minutes=task['duration_minutes'])
            if not a<b or b-a!=duration or b<=start or b>end or a<stamp(task['earliest_start'],'Earliest start') or b>stamp(task['deadline'],'Deadline'):
                raise ValueError('Protected commitment conflicts with duration, task bounds or planning horizon')
            fixed[key]=(a,b,source['id'])
        require_use(self.ledger,list(dict.fromkeys(parents)),purpose)
        busy=defaultdict(list)
        completion={}
        scheduled=[]
        unknown={}
        for key,task in tasks.items():
            reasons=[]
            selected=[resources.get(r['resource_id']) for r in task['resource_requirements']]
            if any(resource is None for resource in selected):
                reasons.append('required_resource_not_selected')
            if any(resource and resource['capacity'] is None for resource in selected):
                reasons.append('capacity_unreported')
            if any(resource and resource['availability'] is None for resource in selected):
                reasons.append('availability_unreported')
            if not any(resource and resource['resource_type']=='staff_pool' for resource in selected):
                reasons.append('staff_requirement_unreported')
            if task['category']=='paid_production' and not any(resource and resource['resource_type']=='machine' for resource in selected):
                reasons.append('machine_requirement_unreported')
            if any(resource and resource['capacity'] is not None and requirement['units']>resource['capacity']
                   for requirement,resource in zip(task['resource_requirements'],selected)):
                reasons.append('required_units_exceed_capacity')
            if any(dependency not in tasks for dependency in task['depends_on_ids']):
                reasons.append('dependency_not_selected_completion_unknown')
            unknown[key]=reasons
        for key,(a,b,source) in sorted(fixed.items(),key=lambda item:(item[1][0],item[0])):
            task=tasks[key]
            if unknown[key] or not self._fits(task,a,b,resources,busy):
                raise ValueError('Protected commitment has unknown context, unavailable resources or cumulative capacity conflict')
            self._allocate(task,a,b,busy)
            completion[key]=b
            scheduled.append({'task_id':key,'start':iso(a),'end':iso(b),'protected':True,'commitment_source_id':source})
        latest={key:min(end,stamp(task['deadline'],'Deadline')) for key,task in tasks.items()}
        priority={key:PRIORITY[task['category']] for key,task in tasks.items()}
        for key in reversed(order):
            task=tasks[key]
            latest_start=fixed[key][0] if key in fixed else subtract(latest[key],timedelta(minutes=task['duration_minutes']))
            for dependency in task['depends_on_ids']:
                if dependency in tasks:
                    latest[dependency]=min(latest[dependency],latest_start)
                    priority[dependency]=min(priority[dependency],priority[key])
        unplanned={}
        pending=set(tasks)-set(fixed)
        while pending:
            ready=[key for key in pending if all(dependency not in pending for dependency in tasks[key]['depends_on_ids'])]
            if not ready:
                raise ValueError('Unresolved dependency cycle')
            key=min(ready,key=lambda k:(priority[k],latest[k],stamp(tasks[k]['earliest_start'],'Earliest start'),k))
            pending.remove(key)
            task=tasks[key]
            reasons=list(unknown[key])
            if any(dependency not in completion for dependency in task['depends_on_ids']):
                reasons.append('dependency_unplanned')
            if reasons:
                unplanned[key]=list(dict.fromkeys(reasons))
                continue
            lower=max([start,stamp(task['earliest_start'],'Earliest start')]+[completion[dep] for dep in task['depends_on_ids']])
            duration=timedelta(minutes=task['duration_minutes'])
            candidates={lower}
            for requirement in task['resource_requirements']:
                rid=requirement['resource_id']
                candidates.update(a for a,_ in resources[rid]['_windows'] if a>=lower)
                candidates.update(b for _,b,_,_ in busy[rid] if b>=lower)
            placed=False
            for a in sorted(candidates):
                if a>subtract(latest[key],duration):
                    continue
                b=a+duration
                if b<=latest[key] and self._fits(task,a,b,resources,busy):
                    self._allocate(task,a,b,busy)
                    completion[key]=b
                    scheduled.append({'task_id':key,'start':iso(a),'end':iso(b),'protected':False})
                    placed=True
                    break
            if not placed:
                unplanned[key]=['deadline_passed' if stamp(task['deadline'],'Deadline')<=start else 'no_feasible_contiguous_window']
        for key,(a,b,_) in fixed.items():
            if any(dep not in completion or completion[dep]>a for dep in tasks[key]['depends_on_ids']):
                raise ValueError('Protected commitment prerequisite could not be placed before its fixed start')
        scheduled.sort(key=lambda item:(item['start'],item['task_id']))
        for item in scheduled:
            task=tasks[item['task_id']]
            item.update(category=task['category'],scope=deepcopy(task['scope']),resource_requirements=deepcopy(task['resource_requirements']),
                        duration_minutes=task['duration_minutes'],depends_on_ids=task['depends_on_ids'])
        result={'schema':'polyforge.cell_capacity_plan/0.1','status':'proposed_no_commitment',
            'as_of':iso(start),'horizon_end':iso(end),'resource_ids':resource_ids,'task_ids':task_ids,
            'protected_commitments':deepcopy(raw),'scheduled':scheduled,
            'unplanned':[{'task_id':key,'category':tasks[key]['category'],'scope':deepcopy(tasks[key]['scope']),
                'reasons':unplanned[key]} for key in sorted(unplanned)],
            'scheduled_count':len(scheduled),'unplanned_count':len(unplanned),
            'protected_commitment_count':len(fixed),'protected_commitments_preserved':True,
            'input_digest':digest(data),'algorithm':'deterministic_nonpreemptive_earliest_feasible/0.1',
            'policy':'Protected paid intervals first; downstream-priority/deadline ordering; no paid commitment displaced.',
            'unknowns':[{'resource_id':key,'fields':[field for field in ('capacity','availability') if resource[field] is None]}
                for key,resource in sorted(resources.items()) if resource['capacity'] is None or resource['availability'] is None],
            'global_optimum_established':False,'calendar_freshness_established':False,
            'limitations':['Source-declared one-dimensional calendars and cumulative units only; no staffing skills, equipment rate, OEE, setup, travel or unattended-operation inference.',
                'All requirements occupy the complete nonpreemptive task interval; unknown or omitted staff is not assumed available.',
                'The heuristic can defer a task despite a different feasible global ordering; no reservation or actual capacity guarantee.',
                'Unreported customer work and stale source calendars cannot be protected without explicit retained declarations.']}
        return result,parents

    def operate(self, operation, data):
        if operation not in OPERATIONS:
            raise ValueError('Unsupported cell planning operation')
        data=deepcopy(data)
        canonical(data)
        result,parents=self._plan(data)
        parents=list(dict.fromkeys(parents))
        result.update(revision=REVISION,purpose=data.get('purpose','research'),nature=derived_nature(self.ledger,parents,default='reported'),**FLAGS)
        record=self.ledger.append('cell_capacity_plan',result,parents)
        return {'result':record['payload'],'record':record}

    def state(self):
        return {'schema':'polyforge.cell_planning_workspace/0.1',
            'collections':{kind:self.ledger.list(kind) for kind in ('cell_resource','cell_task','cell_capacity_plan')},
            **FLAGS}
