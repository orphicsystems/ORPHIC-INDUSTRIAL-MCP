"""POLYFORGE local CLI, operation client and MCP bridge."""
import argparse
import json
from pathlib import Path
import time

from . import science
from .demo import seed
from .engine_demo import seed_engine
from .manufacturing_demo import seed_manufacturing
from .service import Service
from .server import make_server
from .mcp import API,serve_stdio
from .jobs import TERMINAL
from .artifacts import MAX_ARTIFACT_BYTES
from .json_input import loads_finite_json


def main():
    parser=argparse.ArgumentParser(description='POLYFORGE materials research, development and manufacturing engine')
    parser.add_argument('--db',default='.polyforge/ledger.sqlite3')
    sub=parser.add_subparsers(dest='command',required=True)
    server=sub.add_parser('serve');server.add_argument('--port',type=int,default=8080);server.add_argument('--host',default='127.0.0.1')
    server.add_argument('--auth-config',type=Path);server.add_argument('--public-origin')
    backup=sub.add_parser('workspace-backup');backup.add_argument('--output',required=True,type=Path)
    restore=sub.add_parser('workspace-restore');restore.add_argument('archive',type=Path);restore.add_argument('--target',required=True,type=Path)
    for name in ('demo','engine-demo','platform-demo','discovery-demo','supply-demo','program-demo','material-lab-demo','development-demo','development-os-demo','mix-simulation-demo','tooling-demo','retrofit-demo','industrial-demo','measurement-demo','candidate-discovery-demo','research-completion-demo','manufacturing-completion-demo','compound-prediction-demo','nvidia-demo','polymer-informatics-demo','manufacturing-demo','integrity','audit-plan'):sub.add_parser(name)
    export=sub.add_parser('export');export.add_argument('record_id')
    operate=sub.add_parser('operate');operate.add_argument('operation');operate.add_argument('input',type=Path)
    submit=sub.add_parser('submit');submit.add_argument('operation');submit.add_argument('input',type=Path);submit.add_argument('--wait',action='store_true')
    mcp=sub.add_parser('mcp')
    compile_workflow=sub.add_parser('workflow-compile');compile_workflow.add_argument('input',type=Path)
    workflow=sub.add_parser('workflow-run');workflow.add_argument('plan_id');workflow.add_argument('--wait',action='store_true')
    checkpoint=sub.add_parser('workflow-checkpoint');checkpoint.add_argument('run_id')
    resume=sub.add_parser('workflow-resume');resume.add_argument('checkpoint_id');resume.add_argument('--request-key');resume.add_argument('--wait',action='store_true')
    for item in (submit,mcp,compile_workflow,workflow,checkpoint,resume):item.add_argument('--endpoint',default='http://127.0.0.1:8080')
    put=sub.add_parser('artifact-put');put.add_argument('file',type=Path);put.add_argument('--media-type',default='application/octet-stream');put.add_argument('--nature',default='reported');put.add_argument('--use',action='append',dest='uses');put.add_argument('--parent',action='append',dest='parents')
    get=sub.add_parser('artifact-get');get.add_argument('record_id');get.add_argument('--output',required=True,type=Path)
    for name in ('validate_formulation','normalize_observation','compile_campaign','simulate_cure','propose_experiments'):
        command=sub.add_parser(name);command.add_argument('input',type=Path)
    args=parser.parse_args()
    try:
        if args.command=='mcp':serve_stdio(args.endpoint);return
        if args.command=='serve':
            from .access import AccessControl
            selected=AccessControl.from_file(args.auth_config) if args.auth_config else None
            server=make_server(args.db,args.host,args.port,access=selected,public_origin=args.public_origin)
            print(f'POLYFORGE listening on loopback port {server.server_port}',flush=True)
            try:server.serve_forever()
            except KeyboardInterrupt:pass
            finally:server.server_close()
            return
        if args.command in ('workspace-backup','workspace-restore'):
            from .workspace_backup import create_backup,restore_backup
            result=(create_backup(args.db,args.output) if args.command=='workspace-backup'
                    else restore_backup(args.archive,args.target))
            print(json.dumps(result,indent=2,allow_nan=False));return
        if args.command in ('submit','workflow-compile','workflow-run','workflow-checkpoint','workflow-resume'):
            api=API(args.endpoint)
            if args.command=='submit':result=api.call('/api/jobs',{'operation':args.operation,'input':loads_finite_json(args.input.read_text())});kind='jobs'
            elif args.command=='workflow-compile':result=api.call('/api/workflows/compile',loads_finite_json(args.input.read_text()));kind=None
            elif args.command=='workflow-checkpoint':result=api.call('/api/workflows/'+args.run_id+'/checkpoint',{});kind=None
            elif args.command=='workflow-resume':result=api.call('/api/workflows/'+args.checkpoint_id+'/resume',{'request_key':args.request_key});kind='workflows'
            else:result=api.call('/api/workflows',{'plan_id':args.plan_id});kind='workflows'
            if getattr(args,'wait',False):
                deadline=time.monotonic()+600
                while result['status'] not in TERMINAL:
                    if time.monotonic()>deadline:raise ValueError('Client wait timed out; operation attempt remains retained')
                    time.sleep(.1);result=api.call('/api/'+kind+'/'+result['id'])
            print(json.dumps(result,indent=2,allow_nan=False))
            if result.get('status') in ('failed','cancelled','interrupted') or result.get('payload',{}).get('status')=='blocked':raise SystemExit(1)
            return
        service=Service(args.db)
        if args.command=='demo':result=seed(service)
        elif args.command=='engine-demo':result=seed_engine(service)
        elif args.command=='platform-demo':
            from .platform_demo import seed_platform
            result=seed_platform(service)
        elif args.command=='discovery-demo':
            from .discovery_demo import seed_discovery
            result=seed_discovery(service)
            compilation=service.operate('compile_material_research',{'spec_id':result['spec_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command=='supply-demo':
            from .supply_demo import seed_supply
            result=seed_supply(service)
            compilation=service.operate('compile_material_research',{'spec_id':result['spec_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command=='program-demo':
            from .program_demo import seed_program
            result=seed_program(service)
            compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command=='material-lab-demo':
            from .material_lab_demo import seed_material_lab
            result=seed_material_lab(service)
            compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command=='development-demo':
            from .development_demo import seed_development
            result=seed_development(service)
            compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command=='compound-prediction-demo':
            from .compound_demo import seed_compound_prediction
            result=seed_compound_prediction(service)
            compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command=='candidate-discovery-demo':
            from .candidate_discovery_demo import seed_candidate_discovery
            result=seed_candidate_discovery(service)
            compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command in ('research-completion-demo','manufacturing-completion-demo'):
            from .completion_demo import seed_research_completion,seed_manufacturing_completion
            result=(seed_research_completion if args.command=='research-completion-demo' else seed_manufacturing_completion)(service)
            compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command=='measurement-demo':
            from .measurement_demo import seed_measurement
            result=seed_measurement(service)
            compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command=='industrial-demo':
            from .industrial_demo import seed_industrial
            result=seed_industrial(service)
            compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command=='retrofit-demo':
            from .retrofit_demo import seed_retrofit
            result=seed_retrofit(service)
            compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command=='tooling-demo':
            from .tooling_demo import seed_tooling
            result=seed_tooling(service)
            compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command=='mix-simulation-demo':
            from .mix_simulation_demo import seed_mix_simulation
            result=seed_mix_simulation(service)
            compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command=='development-os-demo':
            from .development_os_demo import seed_development_os
            result=seed_development_os(service)
            compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command=='polymer-informatics-demo':
            from .polymer_informatics_demo import seed_polymer_informatics
            result=seed_polymer_informatics(service)
            compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command=='nvidia-demo':
            from .nvidia_demo import seed_nvidia
            result=seed_nvidia(service)
            compilation=service.operate('compile_computational_program',{'program_id':result['program_id']})
            result.update(compilation_id=compilation['record']['id'],workflow_plan_id=compilation['result']['workflow_plan_id'],
                          compilation_status=compilation['result']['status'],diagnostics=compilation['result']['diagnostics'])
        elif args.command=='manufacturing-demo':result=seed_manufacturing(service)
        elif args.command=='integrity':result=service.ledger.verify_chain()
        elif args.command=='audit-plan':result=service.implementation_audit()
        elif args.command=='export':result=service.ledger.package(args.record_id)
        elif args.command=='operate':result=service.operate(args.operation,loads_finite_json(args.input.read_text()))
        elif args.command=='artifact-put':
            with args.file.open('rb') as handle:content=handle.read(MAX_ARTIFACT_BYTES+1)
            result=service.artifacts.put(content,args.file.name,args.media_type,args.parents,{'permitted_uses':args.uses or ['research'],'nature':args.nature})
        elif args.command=='artifact-get':
            content=service.artifacts.read(args.record_id)
            with args.output.open('xb') as handle:handle.write(content)
            result={'record_id':args.record_id,'output':str(args.output),'size_bytes':len(content)}
        else:result=getattr(science,args.command)(loads_finite_json(args.input.read_text()))
        print(json.dumps(result,indent=2,allow_nan=False))
        if result.get('valid') is False or result.get('status')=='blocked' or result.get('compilation_status')=='blocked':raise SystemExit(1)
    except (ValueError,OSError) as exc:parser.exit(2,f'Error: {exc}\n')


if __name__=='__main__':main()
