"""Synthetic development-to-toll review, external evidence and residual-cell loop.

All suppliers, limits, calendars, measurements and quotes are software controls.
The fitted model remains synthetic and the procurement gate must remain held.
No vendor is contacted, physical result claimed or production capacity reserved.
"""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
import json
import threading

from .discovery_demo import seed_discovery
from .edge_buffer import EdgeOutbox,PACKET_SCHEMA
from .external_services import REPORT_SCHEMA
from .manufacturing_demo import seed_manufacturing

KEY='polyforge.development_os.demo/0.1'
_LOCK=threading.Lock()


def seed_development_os(service):
    with _LOCK:
        s=service
        markers=[r for r in s.ledger.list('development_os_demo') if r['payload'].get('demo_key')==KEY]
        if markers:return dict(markers[-1]['payload']['ids'],created=False)
        chemical=seed_discovery(s);cell=seed_manufacturing(s)
        now=datetime.now(timezone.utc);today=now.date().isoformat();as_of=now.isoformat()
        source=s.record('source',{'title':'Synthetic outsourced-development and residual-cell controls',
            'origin':'local','nature':'synthetic','permitted_uses':['research','supplier_review'],
            'content':'Invented software controls only. No actual formulation performance, vendor offer, accreditation, personnel, machine capacity or external result is asserted. Synthetic model confidence cannot release procurement. Paid work is a fictional protected calendar interval. All data acquisition is read-only.'})
        src=[source['id']]
        def blob(content,name,uses=None):
            return s.artifacts.put(content,name,'application/json' if name.endswith('.json') else 'text/plain',src,
                {'nature':'synthetic','capture_channel':'synthetic_generator','permitted_uses':uses or ['research']})
        spec=s.ledger.get(chemical['spec_id'])['payload']
        training=s.operate('transform_materials',{'schema_id':chemical['feature_schema_id'],
            'definition_ids':spec['training_definition_ids']})['record']
        dataset=s.operate('build_material_dataset',{'feature_table_id':training['id'],'targets':spec['targets'],
            'rows':spec['rows'],'holdout_group_ids':spec['holdout_group_ids'],'grouping_unit':'lot','fidelity':'synthetic'})['record']
        model=s.operate('fit_material_model',{'dataset_id':dataset['id'],'hyperparameters':spec['hyperparameters']})['record']
        candidate_ids=[spec['candidate_definition_ids'][i] for i in (0,2,4)]
        definition=s.ledger.get(candidate_ids[1])
        features=s.operate('transform_materials',{'schema_id':chemical['feature_schema_id'],'definition_ids':candidate_ids})['record']
        groups=[s.record('lot',{'name':f'Synthetic prospective confirmation group {i+1}',
            'grade_id':chemical['grade_id'],'nature':'synthetic'},src)['id'] for i in range(3)]
        confirmation=s.record('model_confirmation_plan',{'name':'Freeze new groups before their synthetic labels',
            'model_id':model['id'],'feature_table_id':features['id'],'source_ids':src,
            'cases':[{'definition_id':key,'group_id':group} for key,group in zip(candidate_ids,groups)]})
        rows=[]
        for feature,group in zip(features['payload']['rows'],groups):
            f,t=feature['values'];values={'tensile_strength':22+40*f-.003*(t-450)**2,
                'elongation_at_break':4.5-5*f-.002*(t-450)};observations={}
            for target in spec['targets']:
                key=target['property']
                observation=s.operate('normalize_observation',{'nature':'synthetic','channel':'synthetic_generator',
                    'source_id':source['id'],'property':key,'value':values[key],'unit':target['unit'],
                    'uncertainty':.5 if key=='tensile_strength' else .05,'method_revision':target['method_revision'],
                    'conditions':deepcopy(target['conditions']),
                    'scope':{'material_definition_id':feature['definition_id'],'group_id':group}})['record']
                observations[key]=observation['id']
            rows.append({'definition_id':feature['definition_id'],'group_id':group,'observations':observations})
        machine=s.ledger.get(cell['machine_id'])
        profile=s.record('machine_capability_profile',{'name':'Fictional residual injection envelope',
            'machine_id':machine['id'],'controller_revision':machine['payload']['controller_revision'],
            'process':'injection_moulding','limits':{'clamp_force':{'min':0,'max':1000,'unit':'kN'},
                'shot_volume':{'min':10,'max':100,'unit':'cm3'},'melt_temperature':{'min':400,'max':550,'unit':'K'}},
            'source_ids':src,'notes':'Invented envelope for the existing synthetic cell, not a verified Engel specification.'})
        fit_input={'profile_id':profile['id'],'definition_id':definition['id'],'source_ids':src,
            'requirements':{'projected_area':{'value':25,'unit':'cm2','basis':'all_cavities_and_runners'},
                'cavity_pressure':{'value':50,'unit':'MPa'},'clamp_margin':1.2,
                'shot_volume':{'value':30,'unit':'cm3','basis':'all_cavities_and_runners'},
                'melt_temperature':{'min':430,'max':470,'unit':'K'}}}
        application=s.record('model_applicability_review',{'name':'Explicit synthetic application review',
            'model_id':model['id'],'definition_id':definition['id'],'process':'injection_moulding',
            'conditions':{'formulation_id':definition['payload']['formulation_id'],'process':'injection_moulding',
                'conditioning':'fictional dry control/1','ageing':'fictional unaged control/1'},
            'decision':'accepted','actor':'Synthetic reviewer','responsibility':'Software control review',
            'rationale':'Accept only the invented model/formulation context; no actual material suitability is established.',
            'evidence_ids':[model['id']],'source_ids':src})
        scope={'matrix':'fictional thermoplastic','specimen':'fictional moulded_bar'}
        certificate=blob(b'Fictional method/scope declaration; no authenticated accreditation.','fictional-lab-scope.txt')
        public=blob(b'Synthetic sample drawing and service scope; no formulation disclosure.','selected-service-scope.txt',['research','supplier_review'])
        private=blob(b'Private synthetic formulation note; deliberately excluded from external packets.','internal-formulation-note.txt')
        provider=s.record('external_service_provider',{'name':'Fictional contract developer; no company identified',
            'services':['compounding','testing','moulding'],'source_ids':src,
            'accreditation_claims':[{'standard':'Fictional ISO/IEC 17025 scope declaration, unverified',
                'scope_artifact_id':certificate['id'],'valid_from':(now.date()-timedelta(days=30)).isoformat(),
                'valid_until':(now.date()+timedelta(days=30)).isoformat(),
                'methods':[{'method_revision':t['method_revision'],'scope':deepcopy(scope)} for t in spec['targets']]}]})
        batch=s.record('development_batch',{'name':'Fictional ten-kg pilot batch',
            'definition_id':definition['id'],'quantity_kg':10,'lot_id':groups[1],
            'samples':[{'sample_id':'bar-A','state':'prepared','quantity_kg':.1},
                {'sample_id':'bar-B','state':'unknown','quantity_kg':None}],'source_ids':src})
        methods=[dict(id=t['property'],property=t['property'],method_revision=t['method_revision'],
            unit=t['unit'],quantity_kind=t['quantity_kind'],conditions=deepcopy(t['conditions']),scope=deepcopy(scope),min=t['min']) for t in spec['targets']]
        terms={key:{'text':'Fictional declared service terms only; no agreement or legal review.',
            'source_id':source['id']} for key in ('confidentiality','ownership','cleanout','residual_return')}
        common={'provider_id':provider['id'],'definition_id':definition['id'],'batch_id':batch['id'],
            'sample_ids':['bar-A'],'methods':methods,'terms':terms,'disclosure_artifact_ids':[public['id']],
            'source_ids':src,'status':'quote_only'}
        toll=s.record('external_service_request',dict(common,name='Fictional bounded toll quote request',
            service='compounding',quantity_kg=10,accreditation_required=False))
        testing=s.record('external_service_request',dict(common,name='Fictional exact-batch lab request',
            service='testing',quantity_kg=.1,accreditation_required=True))
        quote=s.record('external_service_quote',{'request_id':toll['id'],'quote_reference':'SYNTHETIC-QUOTE-1',
            'quoted_on':today,'valid_until':(now.date()+timedelta(days=7)).isoformat(),
            'minimum_quantity_kg':10,'minimum_samples':1,'price_amount':300,'currency':'CAD','price_basis':'total',
            'turnaround_days':10,'source_ids':src})
        raw_rows=[]
        for target in spec['targets']:
            tensile=target['property']=='tensile_strength'
            raw_rows.append({'id':'result-'+target['property'],'sample_id':'bar-A','criterion_id':target['property'],
                'property':target['property'],'method_revision':target['method_revision'],'unit':target['unit'],
                'conditions':deepcopy(target['conditions']),'scope':deepcopy(scope),'performed_on':today,
                'value':27.7 if tensile else 3.7,'qualifier':'=','reported_bound':None,
                'uncertainty':.5 if tensile else .05,'uncertainty_unit':target['unit'],
                'uncertainty_basis':'Invented uncertainty interval for software verification, no lab result.'})
        # Preserve an additional non-detect separately from the exact point labels.
        raw_rows.append(dict(raw_rows[0],id='censored-repeat',value=None,qualifier='<',reported_bound=24.))
        raw={'schema':REPORT_SCHEMA,'request_id':testing['id'],'provider_id':provider['id'],
            'definition_id':definition['id'],'batch_id':batch['id'],'report_identifier':'SYNTHETIC-LAB-1',
            'issued_on':today,'measurements':raw_rows}
        structured=blob(json.dumps(raw,allow_nan=False).encode(),'fictional-structured-lab-report.json')
        original=blob(b'Fictional original laboratory report; no test occurred.','fictional-original-lab-report.txt')
        intake={'request_id':testing['id'],'structured_artifact_id':structured['id'],'original_report_artifact_id':original['id']}
        report=s.operate('intake_external_service_report',intake)['record']
        review=s.record('external_service_review',{'report_id':report['id'],'reviewer':'Synthetic contract reviewer',
            'reviewed_on':today,'report_authenticity':'accepted','accreditation_authenticity':'accepted',
            'rationale':'Software fixture only; neither report nor accreditation is authenticated.','source_ids':src})
        policy=s.record('procurement_gate_policy',{'name':'Synthetic bounded toll-development policy',
            'definition_id':definition['id'],'process':'injection_moulding','machine_profile_id':profile['id'],
            'model_id':model['id'],'confirmation_plan_id':confirmation['id'],'application_review_id':application['id'],
            'verification_batch_id':batch['id'],'quantity_kg':10,'currency':'CAD','max_cost_amount':500,'max_lead_days':14,
            'min_target_probability':.8,'min_validation_groups':3,'min_coverage_lower_bound':.8,
            'max_validation_rmse':{'tensile_strength':{'value':3,'unit':'MPa'},'elongation_at_break':{'value':.4,'unit':'fraction'}},
            'required_lab_properties':['tensile_strength','elongation_at_break'],'source_ids':src})
        # Four declared hours, with three already protected for fictional paid work.
        start=(now+timedelta(days=1)).replace(minute=0,second=0,microsecond=0);end=start+timedelta(hours=4)
        calendar=[{'start':start.isoformat(),'end':end.isoformat()}]
        press=s.record('cell_resource',{'name':'Synthetic residual press calendar','resource_type':'machine',
            'machine_id':machine['id'],'capacity':1,'availability':calendar,'source_ids':src})
        staff=s.record('cell_resource',{'name':'Declared synthetic two-person rotation','resource_type':'staff_pool',
            'capacity':2,'availability':calendar,'source_ids':src})
        resources=[press['id'],staff['id']]
        demands=[{'resource_id':key,'units':1} for key in resources]
        paid=s.record('cell_task',{'name':'Fictional protected paid short-run','category':'paid_production',
            'work_order_id':cell['work_order_ids'][0],'resource_requirements':demands,'duration_minutes':180,
            'earliest_start':start.isoformat(),'deadline':end.isoformat(),'depends_on_ids':[],'source_ids':src})
        development=s.record('cell_task',{'name':'Uncommitted formulation trial; requires separate material release',
            'category':'development','definition_id':definition['id'],'resource_requirements':demands,'duration_minutes':120,
            'earliest_start':start.isoformat(),'deadline':end.isoformat(),'depends_on_ids':[],'source_ids':src})
        calendar_input={'resource_ids':resources,'task_ids':[development['id'],paid['id']],
            'as_of':start.isoformat(),'horizon_end':end.isoformat(),'protected_commitments':[{'task_id':paid['id'],
                'start':start.isoformat(),'end':(start+timedelta(hours=3)).isoformat(),'source_id':source['id']}]}
        captured=now-timedelta(minutes=5)
        signals={}
        for tag,parameter,unit in [('Pressure','pack_pressure','MPa'),('Temperature','melt_temperature','C')]:
            signals[tag]=s.record('signal_definition',{'machine_id':machine['id'],'name':'Synthetic imported '+parameter,
                'parameter':parameter,'quantity_kind':'pressure' if unit=='MPa' else 'absolute_temperature','unit':unit,
                'location':'Fictional machine-reported export channel','semantics':'machine_reported_actual',
                'sample_interval_ms':1000,'calibration_status':'not_applicable'})['id']
        interface=s.record('interface_capability',{'machine_id':machine['id'],'protocol':'euromap63_file',
            'mode':'read_only','source_kind':'simulator','source_mappings':signals})
        session=s.record('acquisition_session',{'work_order_id':cell['work_order_ids'][0],'interface_id':interface['id'],
            'started_at':(captured-timedelta(minutes=1)).isoformat(),'status':'open','freshness_timeout_s':60})
        meta={'source_timestamp':captured.isoformat(),'server_timestamp':captured.isoformat(),
            'status_code':0,'quality':'good','calibration_status':'not_applicable'}
        packet={'schema':PACKET_SCHEMA,'session_id':session['id'],'interface_id':interface['id'],
            'interface_hash':interface['hash'],'captured_at':captured.isoformat(),
            'rows':[{'cycle_number':900,'started_at':captured.isoformat(),'status':'completed','Pressure':45,
                'Temperature':230,'signal_metadata':{'Pressure':meta}}]}
        raw_packet=json.dumps(packet,allow_nan=False).encode()
        outbox_path=s.ledger.path.with_name(s.ledger.path.name+'.edge-outbox.sqlite3')
        EdgeOutbox(outbox_path).enqueue(raw_packet,'development-os-offline-control',session['id'],interface['hash'])
        queued=EdgeOutbox(outbox_path).get('development-os-offline-control')
        packet_artifact=blob(queued['raw_bytes'],'synthetic-offline-packet.json')
        stages=[
            {'id':'machine_fit','name':'Check declared residual-machine bounds','kind':'operation',
             'operation':'assess_candidate_machine_fit','input':fit_input,
             'criteria':[{'path':['status'],'equals':'within_declared_machine_envelope'}]},
            {'id':'confirmation','name':'Evaluate frozen prospective groups','kind':'operation','operation':'validate_development_model',
             'input':{'plan_id':confirmation['id'],'rows':rows},'criteria':[{'path':['status'],'equals':'evaluated'}]},
            {'id':'supplier_packet','name':'Prepare explicitly selected service disclosure','kind':'operation',
             'operation':'prepare_external_service_packet','input':{'request_id':toll['id'],'artifact_ids':[public['id']],
                'format':'zip','disclosure_use':'supplier_review'},'criteria':[{'path':['status'],'equals':'prepared_not_sent'},
                    {'path':['message_sent'],'equals':False}]},
            {'id':'lab_intake','name':'Retain original and structured exact-batch report','kind':'operation',
             'operation':'intake_external_service_report','input':intake,'criteria':[{'path':['status'],'equals':'reported_unverified'}]},
            {'id':'lab_assessment','name':'Review point evidence and retain a non-detect','kind':'operation',
             'operation':'assess_external_service_report','depends_on':['lab_intake'],
             'input':{'manual_review_id':review['id'],'as_of':today},
             'bindings':{'report_id':{'stage':'lab_intake','path':['record','id']}},
             'criteria':[{'path':['physical_observation_created'],'equals':False}]},
            {'id':'procurement_gate','name':'Hold synthetic confidence before toll procurement','kind':'operation',
             'operation':'assess_procurement_gate','depends_on':['machine_fit','confirmation','lab_assessment'],
             'input':{'policy_id':policy['id'],'feature_table_id':features['id'],'quote_id':quote['id'],'as_of':as_of},
             'bindings':{'machine_fit_id':{'stage':'machine_fit','path':['record','id']},
                 'validation_id':{'stage':'confirmation','path':['record','id']},
                 'external_assessment_id':{'stage':'lab_assessment','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'hold_for_evidence'},{'path':['procurement_authorized'],'equals':False}]},
            {'id':'gate_review','name':'Record the held development review','kind':'operation','operation':'review_procurement_gate',
             'depends_on':['procurement_gate'],'input':{'decision':'hold','actor':'Synthetic development reviewer',
                 'responsibility':'Software contract review','reason':'Synthetic controls and three groups cannot justify real toll procurement.','source_ids':src},
             'bindings':{'assessment_id':{'stage':'procurement_gate','path':['record','id']}},'criteria':[{'path':['status'],'equals':'held'}]},
            {'id':'capacity','name':'Protect paid time and defer the oversized research trial','kind':'operation',
             'operation':'plan_cell_capacity','depends_on':['gate_review'],'input':calendar_input,
             'criteria':[{'path':['status'],'equals':'proposed_no_commitment'},{'path':['scheduled_count'],'equals':1},
                 {'path':['unplanned_count'],'equals':1}]},
            {'id':'edge_retain','name':'Retain the durable offline packet and its quality mask','kind':'operation',
             'operation':'retain_edge_packet','input':{'session_id':session['id'],'artifact_id':packet_artifact['id'],
                 'message_id':'development-os-offline-control','expected_interface_hash':interface['hash']},
             'criteria':[{'path':['unknown_signal_count'],'equals':1},{'path':['accepted_signal_count'],'equals':1}]},
            {'id':'edge_replay','name':'Replay historical actuals without refreshing their clock','kind':'operation',
             'operation':'replay_edge_packet','depends_on':['edge_retain'],
             'bindings':{'packet_id':{'stage':'edge_retain','path':['record','id']}},'input':{},
             'criteria':[{'path':['status'],'equals':'acknowledged'},{'path':['capture_is_current'],'equals':False}]},
            {'id':'edge_retry','name':'Repeat the lost acknowledgement without duplicating a cycle','kind':'operation',
             'operation':'replay_edge_packet','depends_on':['edge_replay','edge_retain'],
             'bindings':{'packet_id':{'stage':'edge_retain','path':['record','id']}},'input':{},
             'criteria':[{'path':['cycle_count'],'equals':1},{'path':['writes_enabled'],'equals':False}]},
            {'id':'review_package','name':'Export the internal gate evidence for review','kind':'operation',
             'operation':'export_material_package','depends_on':['capacity','edge_retry','gate_review'],
             'input':{'requested_use':'research'},'bindings':{'record_id':{'stage':'gate_review','path':['record','id']}},
             'criteria':[]}]
        materials=[chemical['material_id']]
        for key in cell['part_ids']:
            part=s.ledger.get(key);materials.append(s.ledger.get(part['payload']['grade_id'])['payload']['material_id'])
        program=s.record('computational_program',{'name':'POLYFORGE · evidence before outsourced development',
            'objective':'Combine formulation-model confirmation, exact-batch external evidence, a held toll gate, protected paid capacity and source-timed offline PLC evidence. All inputs are synthetic software controls.',
            'material_ids':list(dict.fromkeys(materials)),'source_ids':src,'stages':stages})
        ids={'program_id':program['id'],'source_id':source['id'],'model_id':model['id'],'definition_id':definition['id'],
            'feature_table_id':features['id'],'confirmation_plan_id':confirmation['id'],'machine_profile_id':profile['id'],
            'policy_id':policy['id'],'batch_id':batch['id'],'provider_id':provider['id'],'quote_id':quote['id'],
            'testing_request_id':testing['id'],'toll_request_id':toll['id'],'report_id':report['id'],
            'manual_review_id':review['id'],'selected_artifact_id':public['id'],'private_artifact_id':private['id'],
            'resource_ids':resources,'task_ids':[paid['id'],development['id']],'session_id':session['id'],
            'interface_id':interface['id'],'packet_artifact_id':packet_artifact['id'],'edge_outbox_path':str(outbox_path)}
        s.ledger.append('development_os_demo',{'demo_key':KEY,'ids':ids,'nature':'synthetic',
            'qualification':'NOT_QUALIFIED','procurement_authorized':False,'machine_write_enabled':False},[program['id']])
        return dict(ids,created=True)
