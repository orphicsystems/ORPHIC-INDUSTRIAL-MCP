"""Versioned dependency plans over registered operations; durable attempt lineage."""
from copy import deepcopy
import re
import threading
import time

from .jobs import TERMINAL,input_record_ids
from .ledger import canonical,digest


def result_value(record):
    """The shared output port used by workflow bindings and program checks."""
    payload=record['payload']
    return payload.get('result',payload) if record['kind']=='operation_result' else payload


def binding_ports(binding,producer='node'):
    """One explicit port or an ordered, bounded list of explicit ports."""
    if not isinstance(binding,dict):raise ValueError('Binding must be an object')
    if set(binding)=={'items'}:
        ports=binding['items']
        if not isinstance(ports,list) or not 1<=len(ports)<=16:raise ValueError('Collected bindings require1–16 explicit result ports')
    else:ports=[binding]
    for port in ports:
        if not isinstance(port,dict) or set(port)!={producer,'path'} or not isinstance(port[producer],str) or not port[producer] or len(port[producer])>80:
            raise ValueError('Binding ports require an exact producer and output path')
        path=port['path']
        if not isinstance(path,list) or not 1<=len(path)<=16 or any(isinstance(v,bool) or not isinstance(v,(str,int)) or isinstance(v,int) and v<0 or isinstance(v,str) and not v for v in path):
            raise ValueError('Binding paths require nonblank keys or nonnegative list indices')
    return ports


def resolve_binding(binding,outputs):
    values=[]
    for port in binding_ports(binding):
        value=outputs[port['node']]
        for part in port['path']:
            if isinstance(value,dict) and isinstance(part,str):value=value[part]
            elif isinstance(value,list) and isinstance(part,int) and 0<=part<len(value):value=value[part]
            else:raise ValueError('Binding cannot resolve the specified output path')
        values.append(deepcopy(value))
    return values if 'items' in binding else values[0]


def project_runs(records):
    roots={r['id']:dict(r['payload'],id=r['id'],status='queued',created_at=r['created_at'],latest_event_id=None)
           for r in records if r['kind']=='workflow_run'}
    for event in records:
        if event['kind']!='workflow_event':continue
        key=event['payload']['run_id']
        if key in roots:roots[key].update(event['payload'],latest_event_id=event['id'])
    return list(roots.values())


class Workflows:
    def __init__(self,service,jobs):
        self.service=service;self.jobs=jobs;self.ledger=service.ledger
        self.lock=threading.RLock();self.tasks={};self.closed=False
        for run in self.list():
            if run['status'] not in TERMINAL:
                self._event(run['id'],'interrupted',nodes=run.get('nodes',{}),error='Workflow owner restarted; a new attempt is required')

    def compile(self,data):
        return self.compile_plan(self.service,data)

    @staticmethod
    def compile_plan(service,data,parents=None):
        """Seal a dependency plan without starting a worker or acquiring its lease."""
        if not isinstance(data,dict) or not isinstance(data.get('name'),str) or not data['name'].strip():
            raise ValueError('Workflow requires a name')
        nodes=deepcopy(data.get('nodes'));canonical(nodes)
        if not isinstance(nodes,list) or not 1<=len(nodes)<=32:raise ValueError('Workflow requires 1–32 nodes')
        ids=set();diagnostics=[];parents=list(parents or [])
        for node in nodes:
            if not isinstance(node,dict) or not isinstance(node.get('id'),str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',node['id']):
                raise ValueError('Node IDs must be bounded alphanumeric identifiers')
            if node['id'] in ids:raise ValueError('Duplicate workflow node')
            ids.add(node['id'])
            if node.get('operation') not in service.operation_names():diagnostics.append({'node':node['id'],'message':'Operation is not registered'})
            if not isinstance(node.get('input',{}),dict):raise ValueError('Node input must be an object')
            node.setdefault('input',{})
            deps=node.setdefault('depends_on',[])
            if not isinstance(deps,list) or any(not isinstance(x,str) for x in deps) or len(set(deps))!=len(deps):raise ValueError('Dependencies must be distinct node IDs')
            bindings=node.setdefault('bindings',{})
            if not isinstance(bindings,dict):raise ValueError('Bindings must be an object')
            for field,binding in bindings.items():
                if not isinstance(field,str) or not field or field in node['input'] or not isinstance(binding,dict):raise ValueError('Each binding must name a distinct missing input field')
                for port in binding_ports(binding):
                    if port['node'] not in deps:raise ValueError('Bound output must be a declared dependency')
            for record_id in input_record_ids(node['operation'],node['input']):
                service.ledger.get(record_id);parents.append(record_id)
        remaining={node['id']:set(node['depends_on']) for node in nodes}
        for key,deps in remaining.items():
            if not deps<=ids:diagnostics.append({'node':key,'message':'Dependency does not exist'})
        ordered=[]
        while remaining:
            ready=sorted(key for key,deps in remaining.items() if deps<=set(ordered))
            if not ready:
                diagnostics.append({'node':None,'message':'Workflow contains a cycle or unresolved dependency'});break
            for key in ready:ordered.append(key);del remaining[key]
        plan={'schema':'polyforge.workflow_plan/0.1','name':data['name'],'nodes':nodes,'order':ordered,
              'status':'blocked' if diagnostics else 'ready','diagnostics':diagnostics,'compiler_revision':'workflow/0.1',
              'machine_write_enabled':False}
        plan['digest']=digest(plan)
        return service.ledger.append('workflow_plan',plan,list(dict.fromkeys(parents)))

    def list(self):
        return project_runs(self.ledger.list())

    def get(self,key):
        for run in self.list():
            if run['id']==key:return run
        raise ValueError('Unknown workflow run')

    def _event(self,key,status,**fields):
        with self.lock:
            prior=self.get(key)
            if prior['status'] in TERMINAL:
                return prior
            parents=[key]
            if prior.get('latest_event_id'):parents.append(prior['latest_event_id'])
            for node in fields.get('nodes',{}).values():
                if node.get('job_id'):parents.append(node['job_id'])
                if node.get('result_record_id'):parents.append(node['result_record_id'])
            self.ledger.append('workflow_event',{'run_id':key,'status':status,**deepcopy(fields)},list(dict.fromkeys(parents)))
            return self.get(key)

    def checkpoint(self,run_id):
        from .workflow_checkpoint import snapshot
        with self.lock:
            payload,parents=snapshot(self,run_id)
            return self.ledger.append('workflow_checkpoint',payload,list(dict.fromkeys(parents)))

    def resume(self,checkpoint_id,request_key=None):
        from .workflow_checkpoint import validated_checkpoint
        with self.lock:
            checkpoint=validated_checkpoint(self,checkpoint_id)
            return self._submit(checkpoint['payload']['plan_id'],request_key,checkpoint)

    def submit(self,plan_id,request_key=None):
        return self._submit(plan_id,request_key)

    def _submit(self,plan_id,request_key=None,checkpoint=None):
        with self.lock:
            if self.closed:raise ValueError('Workflow manager is closed')
            if request_key is not None and (not isinstance(request_key,str) or not request_key.strip()):raise ValueError('request_key must be nonempty text')
            for run in self.list():
                if request_key and run.get('request_key')==request_key:
                    if (run['plan_id']!=plan_id or run.get('resume_checkpoint_id')!=(checkpoint['id'] if checkpoint else None)):
                        raise ValueError('request_key belongs to another plan/checkpoint or start mode')
                    return run
            if sum(run['status'] not in TERMINAL for run in self.list())>=8:raise ValueError('Workflow capacity is full')
            plan=self.ledger.get(plan_id)
            if plan['kind']!='workflow_plan' or plan['payload']['status']!='ready':raise ValueError('Workflow requires a ready plan')
            payload={'plan_id':plan_id,'request_key':request_key,'machine_write_enabled':False}
            parents=[plan_id]
            if checkpoint is not None:
                payload.update(resume_checkpoint_id=checkpoint['id'],resume_of=checkpoint['payload']['run_id'])
                parents.append(checkpoint['id'])
            record=self.ledger.append('workflow_run',payload,parents)
            stop=threading.Event();thread=threading.Thread(target=self._run,args=(record['id'],stop),name='polyforge-workflow',daemon=True)
            self.tasks[record['id']]=(stop,thread);self._event(record['id'],'queued',nodes={})
            thread.start();return self.get(record['id'])

    def _run(self,key,stop):
        run=self.get(key);plan=self.ledger.get(run['plan_id'])['payload']
        nodes={n['id']:n for n in plan['nodes']};states={n:{'status':'pending'} for n in nodes};outputs={}
        failure=None;active_node=None
        try:
            if run.get('resume_checkpoint_id'):
                from .workflow_checkpoint import validated_checkpoint,intact_record
                checkpoint=validated_checkpoint(self,run['resume_checkpoint_id'])
                for node_id,completed in checkpoint['payload']['completed_nodes'].items():
                    record=intact_record(self.ledger,completed['result_record_id'])
                    states[node_id]={'status':'succeeded','job_id':completed['job_id'],
                        'result_record_id':record['id'],'reused_from_checkpoint':checkpoint['id']}
                    outputs[node_id]={'record':record,'result':result_value(record)}
            self._event(key,'running',nodes=states)
            while True:
                changed=False
                for node_id in plan['order']:
                    state=states[node_id];node=nodes[node_id]
                    if state['status']=='pending':
                        active_node=node_id
                        if stop.is_set() or failure:
                            state['status']='blocked';changed=True;continue
                        if not all(states[d]['status']=='succeeded' for d in node['depends_on']):continue
                        inputs=deepcopy(node['input'])
                        for field,binding in node['bindings'].items():
                            inputs[field]=resolve_binding(binding,outputs)
                        job=self.jobs.submit(node['operation'],inputs,request_key=key+'/'+node_id)
                        state.update(status=job['status'],job_id=job['id']);changed=True
                    if state['status'] in {'queued','running'}:
                        if stop.is_set():self.jobs.cancel(state['job_id'])
                        job=self.jobs.get(state['job_id'])
                        if state['status']!=job['status']:changed=True;state['status']=job['status']
                        if job['status'] in TERMINAL:
                            if job.get('result_record_id'):
                                record=self.ledger.get(job['result_record_id']);state['result_record_id']=record['id']
                                outputs[node_id]={'record':record,'result':result_value(record)}
                            if job['status']!='succeeded':failure=job.get('error','Dependency did not succeed')
                if changed:self._event(key,'running',nodes=states,cancellation_requested=stop.is_set())
                if all(x['status'] in TERMINAL|{'blocked'} for x in states.values()):break
                time.sleep(.03)
            status='cancelled' if stop.is_set() else ('failed' if failure else 'succeeded')
            self._event(key,status,nodes=states,error=failure)
        except Exception as exc:
            if active_node and states[active_node]['status']=='pending':
                states[active_node].update(status='failed',error=str(exc))
            for state in states.values():
                if state['status']=='pending':state['status']='blocked'
                if state.get('job_id') and state['status'] not in TERMINAL:self.jobs.cancel(state['job_id'])
            # Keep ownership until already-started computations have quiesced.
            for state in states.values():
                if not state.get('job_id'):continue
                while state['status'] not in TERMINAL:
                    job=self.jobs.get(state['job_id']);state['status']=job['status']
                    if job.get('result_record_id'):state['result_record_id']=job['result_record_id']
                    if state['status'] not in TERMINAL:time.sleep(.03)
            self._event(key,'failed',nodes=states,error=str(exc),error_node=active_node)

    def cancel(self,key):
        with self.lock:
            run=self.get(key)
            if run['status'] in TERMINAL:return run
            if key not in self.tasks:raise ValueError('Workflow is not owned by this process')
            self.tasks[key][0].set()
            return self._event(key,'running',nodes=run.get('nodes',{}),cancellation_requested=True)

    def close(self):
        with self.lock:
            self.closed=True
            for stop,_ in self.tasks.values():stop.set()
        for _,thread in self.tasks.values():thread.join()
