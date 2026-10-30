"""POLYFORGE local operation, retained-evidence and workflow API."""
import base64
import binascii
import json
import logging
from . import __version__
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote,urlsplit,parse_qs,quote

from .demo import seed
from .engine_demo import seed_engine
from .manufacturing_demo import seed_manufacturing
from .jobs import JobManager
from .service import Service
from .workflows import Workflows
from .artifacts import MAX_ARTIFACT_BYTES
from .ledger import canonical
from .json_input import loads_finite_json
from .access import AccessControl
from .http_access import AccessDenied,authenticate_request,authorize_effective_input

STATIC=Path(__file__).parent/'static'
MAX_BODY=1024*1024


def capabilities(service):
    return {'product':'POLYFORGE','version':__version__,'operations':sorted(service.operation_names()),
            'machine_write_enabled':False,'live_machine_adapter_registered':False,
            'external_tools':service.adapters.capabilities(),
            'materials_learning_worker':{'configured':service.material_ml.worker.worker_python.is_file(),
                'isolated':True,'setup_script':'scripts/setup-materials.sh',
                'limits':{'max_rows':4096,'max_features':4096,'matrix_bytes':64*1024*1024},
                'models':['mean','ridge','random_forest'],
                'runtime_identity':'Exact code and package versions are retained by each worker execution'},
            'nvidia_worker':{'configured':service.nvidia_research.worker.worker_python.is_file(),
                'setup_script':'scripts/setup-nvidia.sh','isolated':True,
                'runtime_probe':next((r for r in reversed(service.ledger.list('nvidia_runtime_probe'))),None),
                'hardware_policy':'CUDA must be explicitly requested and verified; CPU execution is not a GPU benchmark'},
            'tooling_worker':{'configured':service.tooling.worker.worker_python.is_file(),
                'setup_script':'scripts/setup-tooling.sh','isolated':True,
                'runtime_probe':next(iter(reversed(service.ledger.list('tooling_runtime_probe'))),None),
                'template':'single_cavity_open_box/0.1','cam_available':False,'tool_cutting_authorized':False,
                'offline_cam_available':True,'offline_cam_profiles':['prismatic_seating_plate/0.1']},
            'protocol_adapters':{'euromap63_mapped_export':{'registered':True,'mode':'read_only'},
                                 'opcua':{'registered':True,'installed':service.gateway.state()['opcua_worker_installed'],'mode':'read_only'},
                                 'modbus_tcp':{'registered':True,'worker_configured':service.gateway.state()['modbus_worker_configured'],'mode':'read_only',
                                     'function_codes':[1,2,3,4],'native_quality_available':False,'native_source_timestamp_available':False}},
            'auxiliary_controllers':{'formats':['linuxcnc_status','machinekit_status','ros2_joint_state'],'controller_runtime_bound':False,'motion_authorized':False},
            'machine_binding_status':'No physical machine connection is established by software registration'}


def make_server(path,host='127.0.0.1',port=8080,access=None,public_origin=None):
    if host not in ('127.0.0.1','localhost'):
        raise ValueError('Bind the workspace to loopback; use the configured HTTPS reverse proxy for remote access')
    access=access if access is not None else AccessControl()
    if not isinstance(access,AccessControl):raise ValueError('Selected access configuration required')
    if public_origin is not None:
        parsed_origin=urlsplit(public_origin)
        if (not access.enabled or parsed_origin.scheme!='https' or not parsed_origin.hostname or
                parsed_origin.username or parsed_origin.password or parsed_origin.path or
                parsed_origin.query or parsed_origin.fragment):
            raise ValueError('A public HTTPS origin requires enabled access control and an exact origin')
    service=Service(path);jobs=JobManager(service);workflows=Workflows(service,jobs)

    class Handler(BaseHTTPRequestHandler):
        def valid_host(self):
            return len(self.headers.get_all('Host',[]))==1 and self.headers.get('Host','') in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}')

        def expected_origin(self):
            return public_origin or f"http://{self.headers.get('Host')}"

        def check_access(self,method,path):
            try:
                self.principal=authenticate_request(access,self.headers,method,path,self.expected_origin())
                return True
            except AccessDenied as exc:
                if method=='GET' and path=='/' and exc.status==401:
                    self.reply(303,b'','text/plain',{'Location':'/login'})
                else:
                    self.reply(exc.status,{'error':str(exc)},headers={'WWW-Authenticate':'Bearer'} if exc.status==401 else None)
                return False

        def reply(self,code,value,content_type='application/json; charset=utf-8',headers=None):
            raw=value if isinstance(value,bytes) else json.dumps(value,allow_nan=False).encode()
            try:
                self.send_response(code);self.send_header('Content-Type',content_type)
                self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store')
                self.send_header('X-Content-Type-Options','nosniff')
                self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
                for name,text in (headers or {}).items():self.send_header(name,text)
                self.end_headers();self.wfile.write(raw)
            except (BrokenPipeError,ConnectionResetError):logging.debug('Workspace client disconnected')

        def do_GET(self):
            if not self.valid_host():return self.reply(403,{'error':'Invalid workspace host'})
            parsed=urlsplit(self.path);path=unquote(parsed.path);query=parse_qs(parsed.query)
            if path in ('/login','/login.js','/style.css'):
                name='login.html' if path=='/login' else path[1:]
                mime='text/html' if name.endswith('.html') else 'text/javascript' if name.endswith('.js') else 'text/css'
                return self.reply(200,(STATIC/name).read_bytes(),mime+'; charset=utf-8')
            if not self.check_access('GET',self.path):return
            try:
                if path=='/api/auth/session':
                    self.reply(200,{'enabled':access.enabled,'user':None if self.principal is None else {'user_id':self.principal.user_id,'role':self.principal.role}})
                elif path=='/api/state':self.reply(200,dict(service.state(),jobs=jobs.list(),workflows=workflows.list()))
                elif path=='/api/capabilities':self.reply(200,capabilities(service))
                elif path=='/api/implementation':self.reply(200,service.implementation_audit())
                elif path=='/api/manufacturing':self.reply(200,service.manufacturing.state())
                elif path=='/api/gateway':self.reply(200,service.gateway.state())
                elif path=='/api/lifecycle':self.reply(200,service.lifecycle.state())
                elif path=='/api/research':self.reply(200,service.research.state())
                elif path=='/api/discovery':self.reply(200,service.discovery.state())
                elif path=='/api/supply':self.reply(200,service.supply.state())
                elif path=='/api/platform':self.reply(200,service.programs.state())
                elif path=='/api/benchmark-data':self.reply(200,service.benchmark_data.state())
                elif path=='/api/material-models':self.reply(200,service.material_ml.state())
                elif path=='/api/thermal-research':self.reply(200,service.thermal_research.state())
                elif path=='/api/composites':self.reply(200,service.composites.state())
                elif path=='/api/development-trials':self.reply(200,service.development_trials.state())
                elif path=='/api/material-handoffs':self.reply(200,service.material_handoff.state())
                elif path=='/api/nvidia':self.reply(200,service.nvidia_research.state())
                elif path=='/api/polymer-informatics':self.reply(200,service.polymer_informatics.state())
                elif path=='/api/material-assets':self.reply(200,service.material_assets.state())
                elif path=='/api/development-gate':self.reply(200,service.development_gate.state())
                elif path=='/api/external-services':self.reply(200,service.external_services.state())
                elif path=='/api/cell-planning':self.reply(200,service.cell_planning.state())
                elif path=='/api/edge-buffer':self.reply(200,service.edge_buffer.state())
                elif path=='/api/mix-simulation':self.reply(200,service.mix_simulation.state())
                elif path=='/api/tooling':self.reply(200,service.tooling.state())
                elif path=='/api/retrofit':self.reply(200,service.retrofit.state())
                elif path=='/api/engineering-sources':self.reply(200,service.engineering_sources.state())
                elif path=='/api/signal-drift':self.reply(200,service.signal_drift.state())
                elif path=='/api/measurement-dynamics':self.reply(200,service.measurement_dynamics.state())
                elif path=='/api/material-optimization':self.reply(200,service.material_optimization.state())
                elif path=='/api/tooling-completion':self.reply(200,service.tooling_completion.state())
                elif path=='/api/commercial-operations':self.reply(200,service.commercial_operations.state())
                elif path=='/api/service-exchange':self.reply(200,service.service_exchange.state())
                elif path=='/api/compound-evidence':self.reply(200,service.compound_evidence.state())
                elif path=='/api/compound-models':self.reply(200,service.compound_models.state())
                elif path=='/api/compound-confirmation':self.reply(200,service.compound_validation.state())
                elif path=='/api/continuum':self.reply(200,service.continuum.state())
                elif path=='/api/measurement-evidence':self.reply(200,service.measurement_evidence.state())
                elif path=='/api/molecular-screening':self.reply(200,service.molecular_screening.state())
                elif path=='/api/discovery-review':self.reply(200,service.discovery_review.state())
                elif path=='/api/digital-twins':self.reply(200,service.digital_twins.state())
                elif path=='/api/workflows':self.reply(200,{'runs':workflows.list()})
                elif path.startswith('/api/workflows/'):self.reply(200,workflows.get(path[len('/api/workflows/'):]))
                elif path=='/api/records' or path=='/api/artifacts':
                    self.reply(200,service.ledger.page(int(query.get('after',['0'])[0]),int(query.get('limit',['200'])[0]),
                        'evidence_artifact' if path=='/api/artifacts' else query.get('kind',[None])[0]))
                elif path.startswith('/api/artifacts/'):
                    key=path[len('/api/artifacts/'):]
                    if key.endswith('/content'):
                        key=key[:-len('/content')];record=service.ledger.get(key);content=service.artifacts.read(key)
                        self.reply(200,content,'application/octet-stream',{
                            'Content-Disposition':"attachment; filename*=UTF-8''"+quote(record['payload']['filename'],safe=''),
                            'X-Content-SHA256':record['payload']['sha256']})
                    else:
                        record=service.ledger.get(key)
                        if record['kind']!='evidence_artifact':raise ValueError('Not an artifact')
                        self.reply(200,record)
                elif path=='/api/jobs':self.reply(200,{'jobs':jobs.list()})
                elif path.startswith('/api/jobs/'):self.reply(200,jobs.get(path[len('/api/jobs/'):]))
                elif path.startswith('/api/records/'):
                    key=path[len('/api/records/'):]
                    if key.endswith('/canonical'):
                        record=service.ledger.get(key[:-len('/canonical')])
                        identity={k:v for k,v in record.items() if k not in {'sequence','hash'}}
                        self.reply(200,canonical(identity).encode(),'application/json; charset=utf-8',
                            {'X-Record-SHA256':record['hash']})
                    else:self.reply(200,service.ledger.get(key))
                elif path.startswith('/api/export/'):self.reply(200,service.ledger.package(path[len('/api/export/'):]))
                elif path in ('/','/app.js','/style.css','/engine.js','/engine.css','/programs.js','/session.js'):
                    name='index.html' if path=='/' else path[1:]
                    mime='text/html' if name.endswith('.html') else ('text/javascript' if name.endswith('.js') else 'text/css')
                    self.reply(200,(STATIC/name).read_bytes(),mime+'; charset=utf-8')
                else:self.reply(404,{'error':'Not found'})
            except (ValueError,TypeError) as exc:self.reply(404,{'error':str(exc)})

        def do_POST(self):
            if not self.valid_host():return self.reply(403,{'error':'Invalid workspace host'})
            origin=self.headers.get('Origin')
            if origin and origin!=self.expected_origin():return self.reply(403,{'error':'Cross-origin mutation forbidden'})
            parsed=urlsplit(self.path);path=unquote(parsed.path)
            if path=='/api/auth/login':
                if not access.enabled:return self.reply(409,{'error':'Access control is not configured'})
                if origin!=self.expected_origin():return self.reply(403,{'error':'Login requires the exact workspace Origin'})
            elif not self.check_access('POST',self.path):return
            try:
                size=int(self.headers.get('Content-Length','0'))
                if path=='/api/artifacts/raw':
                    if self.headers.get_content_type()!='application/octet-stream':return self.reply(415,{'error':'Raw uploads require application/octet-stream'})
                    if not 0<=size<=MAX_ARTIFACT_BYTES:return self.reply(413,{'error':'Artifact exceeds 64 MiB'})
                    header=self.headers.get('X-Artifact-Metadata','')
                    if len(header)>16384:raise ValueError('Artifact metadata header too large')
                    metadata=loads_finite_json(base64.b64decode(header,validate=True))
                    content=self.rfile.read(size)
                    if len(content)!=size:raise ValueError('Incomplete upload')
                    return self.reply(201,service.artifacts.put(content,metadata.get('filename'),metadata.get('media_type','application/octet-stream'),metadata.get('parents'),metadata.get('metadata')))
                if self.headers.get_content_type()!='application/json':return self.reply(415,{'error':'Content-Type application/json required'})
                maximum=16*1024*1024 if path=='/api/artifacts' else MAX_BODY
                if not 0<size<=maximum:return self.reply(413,{'error':f'Request must be between 1 byte and {maximum} bytes'})
                body=loads_finite_json(self.rfile.read(size))
                if not isinstance(body,dict):raise ValueError('JSON object required')
                if path=='/api/auth/login':
                    if set(body)!={'token'}:raise ValueError('Login requires a token')
                    try:opaque,principal=access.issue_session(body['token'])
                    except PermissionError:return self.reply(401,{'error':'Invalid credentials'})
                    cookie=f'{access.cookie_name}={opaque}; Path=/; HttpOnly; SameSite=Strict; Max-Age={access.session_ttl_seconds}'
                    if public_origin:cookie+='; Secure'
                    return self.reply(200,{'user_id':principal.user_id,'role':principal.role},headers={'Set-Cookie':cookie})
                authorize_effective_input(access,self.principal,path,body,service,jobs,workflows)
                if path=='/api/auth/logout':
                    if body:raise ValueError('Logout requires an empty object')
                    access.revoke_session(self.headers.get('Cookie'))
                    return self.reply(200,{'logged_out':True},headers={'Set-Cookie':f'{access.cookie_name}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'})
                elif path=='/api/artifacts':
                    encoded=body.get('content_base64')
                    if not isinstance(encoded,str):raise ValueError('content_base64 must be text')
                    result=service.artifacts.put(base64.b64decode(encoded,validate=True),body.get('filename'),body.get('media_type','application/octet-stream'),body.get('parents'),body.get('metadata'))
                elif path=='/api/records':result=service.record(body.get('kind'),body.get('data',{}),body.get('parents'))
                elif path.startswith('/api/operations/'):result=service.operate(path[len('/api/operations/'):],body)
                elif path=='/api/workflows/compile':result=workflows.compile(body)
                elif path=='/api/workflows':return self.reply(202,workflows.submit(body.get('plan_id'),body.get('request_key')))
                elif path.startswith('/api/workflows/') and path.endswith('/checkpoint'):
                    if body:raise ValueError('Checkpoint requires an empty object')
                    result=workflows.checkpoint(path[len('/api/workflows/'):-len('/checkpoint')])
                elif path.startswith('/api/workflows/') and path.endswith('/resume'):
                    if set(body)-{'request_key'}:raise ValueError('Unsupported workflow resume input')
                    return self.reply(202,workflows.resume(path[len('/api/workflows/'):-len('/resume')],body.get('request_key')))
                elif path.startswith('/api/workflows/') and path.endswith('/cancel'):result=workflows.cancel(path[len('/api/workflows/'):-len('/cancel')])
                elif path=='/api/jobs':return self.reply(202,jobs.submit(body.get('operation'),body.get('input',{}),body.get('request_key')))
                elif path.startswith('/api/jobs/') and path.endswith('/cancel'):result=jobs.cancel(path[len('/api/jobs/'):-len('/cancel')])
                elif path.startswith('/api/jobs/') and path.endswith('/retry'):return self.reply(202,jobs.retry(path[len('/api/jobs/'):-len('/retry')]))
                elif path=='/api/demo':result=seed(service)
                elif path=='/api/manufacturing/demo':result=seed_manufacturing(service)
                elif path=='/api/engine/demo':result=seed_engine(service)
                elif path=='/api/platform/demo':
                    from .program_demo import seed_program
                    result=seed_program(service)
                elif path=='/api/material-lab/demo':
                    from .material_lab_demo import seed_material_lab
                    result=seed_material_lab(service)
                elif path=='/api/nvidia/demo':
                    from .nvidia_demo import seed_nvidia
                    result=seed_nvidia(service)
                elif path=='/api/polymer-informatics/demo':
                    from .polymer_informatics_demo import seed_polymer_informatics
                    result=seed_polymer_informatics(service)
                elif path=='/api/mix-simulation/demo':
                    from .mix_simulation_demo import seed_mix_simulation
                    result=seed_mix_simulation(service)
                    compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
                    result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                        compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
                elif path=='/api/compound-prediction/demo':
                    if body:raise ValueError('Compound control preparation does not accept measurement values')
                    from .compound_demo import seed_compound_prediction
                    result=seed_compound_prediction(service)
                    compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
                    result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                        compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
                elif path=='/api/candidate-discovery/demo':
                    if set(body)-{'audit_artifact_ids'}:raise ValueError('Unsupported candidate discovery demo input')
                    from .candidate_discovery_demo import seed_candidate_discovery
                    result=seed_candidate_discovery(service,body.get('audit_artifact_ids'))
                    compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
                    result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                        compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
                elif path=='/api/research-completion/demo':
                    if body:raise ValueError('Research completion preparation requires an empty object')
                    from .completion_demo import seed_research_completion
                    result=seed_research_completion(service)
                    compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
                    result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                        compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
                elif path=='/api/manufacturing-completion/demo':
                    if body:raise ValueError('Manufacturing completion preparation requires an empty object')
                    from .completion_demo import seed_manufacturing_completion
                    result=seed_manufacturing_completion(service)
                    compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
                    result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                        compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
                elif path=='/api/measurement/demo':
                    if set(body)-{'audit_artifact_ids'}:raise ValueError('Unsupported measurement demo input')
                    from .measurement_demo import seed_measurement
                    result=seed_measurement(service,body.get('audit_artifact_ids'))
                    compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
                    result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                        compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
                elif path=='/api/industrial/demo':
                    if set(body)-{'archive_artifact_ids'}:raise ValueError('Unsupported industrial demo input')
                    from .industrial_demo import seed_industrial
                    result=seed_industrial(service,body.get('archive_artifact_ids'))
                    compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
                    result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                        compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
                elif path=='/api/retrofit/demo':
                    if set(body)-{'archive_artifact_ids'}:raise ValueError('Unsupported retrofit demo input')
                    from .retrofit_demo import seed_retrofit
                    result=seed_retrofit(service,body.get('archive_artifact_ids'))
                    compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
                    result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                        compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
                elif path=='/api/tooling/demo':
                    from .tooling_demo import seed_tooling
                    result=seed_tooling(service)
                    compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
                    result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                        compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
                elif path=='/api/development-os/demo':
                    from .development_os_demo import seed_development_os
                    result=seed_development_os(service)
                    compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
                    result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                        compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
                elif path=='/api/development/demo':
                    from .development_demo import seed_development
                    result=seed_development(service)
                else:return self.reply(404,{'error':'Not found'})
                self.reply(201,result)
            except AccessDenied as exc:self.reply(exc.status,{'error':str(exc)})
            except (ValueError,TypeError,KeyError,AttributeError,binascii.Error) as exc:
                result={'error':str(exc)}
                if getattr(exc,'result_record_id',None):result['result_record_id']=exc.result_record_id
                self.reply(422,result)
            except Exception:
                logging.exception('POLYFORGE operation failed');self.reply(500,{'error':'Internal operation failed; inspect server logs'})

        def log_message(self,format,*args):logging.info(format,*args)

    class Server(ThreadingHTTPServer):
        def server_close(self):
            super().server_close();workflows.close();jobs.close()

    try:server=Server((host,port),Handler)
    except Exception:workflows.close();jobs.close();raise
    server.service=service;server.jobs=jobs;server.workflows=workflows;server.access=access
    return server
