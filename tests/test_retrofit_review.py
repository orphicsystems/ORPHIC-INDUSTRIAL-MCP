"""Independent retrofit identity, evidence replay and operator-route regressions."""
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from polyforge.service import Service


AS_OF='2026-10-28T16:00:02Z'


def channel():
    return {'channel_id':'fixture_x','source_name':'X','joint_type':'prismatic','source_unit':'mm','unit':'mm'}


def health_policy():
    return {'freshness_s':10.,'max_sample_gap_s':2.,'limits':{'fixture_x':{'min':-10.,'max':10.,'max_abs_slew_per_s':20.}}}


def source_recording(values=(0,3),clock='system_time'):
    return {'schema':'polyforge.auxiliary_recording/0.1','format':'linuxcnc_status','clock_domain':clock,
        'samples':[{'captured_at':f'2026-10-28T16:00:0{i}Z','source_timestamp':f'2026-10-28T16:00:0{i}Z',
            'positions':{'X':v},'quality':{'X':'good'}} for i,v in enumerate(values)]}


class RetrofitIndependentReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.s=Service(Path(self.temp.name)/'review.sqlite3')
        self.source=self.s.record('source',{'title':'Independent synthetic retrofit review','origin':'local','nature':'synthetic',
            'permitted_uses':['research'],'content':'No controller, robot, personnel or machine connection is asserted.'})
        self.primary=self.s.record('machine',{'name':'Synthetic primary residual press','manufacturer':'Engel','model':'Review control',
            'controller_revision':'original-oem/1','nature':'synthetic','processes':['injection_moulding'],'interfaces':[]},[self.source['id']])
        self.aux=self.s.record('machine',{'name':'Synthetic auxiliary fixture','manufacturer':'Review','model':'Secondary motion control',
            'controller_revision':'declared-auxiliary/1','nature':'synthetic','processes':['machining'],'interfaces':[]},[self.source['id']])
        self.roster=self.s.record('retrofit_operator_roster',{'name':'Two declared role slots','source_ids':[self.source['id']],
            'slots':[{'role':'operator','assignee':'Synthetic operator'},{'role':'maintainer','assignee':None}]})
        self.input={'name':'Independent exact retrofit plan','source_ids':[self.source['id']],
            'primary_machine_id':self.primary['id'],'primary_interface_id':None,'primary_controller_policy':'preserve_oem_controller',
            'original_controller_revision':'original-oem/1','auxiliary_machine_id':self.aux['id'],'auxiliary_controller':'linuxcnc',
            'runtime_revision':None,'robot_integration':'none','streams':[{'name':'fixture','format':'linuxcnc_status',
                'channels':[channel()],'health_policy':health_policy()}],'roster_id':self.roster['id'],
            'routes':{'equipment_binding':'maintainer','sample_quality':'operator','source_clock':'maintainer',
                'limit_breach':'operator','source_data':'maintainer'}}
        self.plan=self.s.record('retrofit_plan',self.input)

    def tearDown(self):self.temp.cleanup()

    def ingest(self,raw=None,plan=None,stream='fixture',metadata=None):
        blob=self.s.artifacts.put(json.dumps(source_recording() if raw is None else raw).encode(),'review-auxiliary.json','application/json',
            [self.source['id']],dict({'nature':'synthetic','permitted_uses':['research']},**(metadata or {})))
        return self.s.operate('ingest_auxiliary_recording',{'plan_id':(plan or self.plan)['id'],'stream':stream,'artifact_id':blob['id']})['record']

    def health(self,raw=None,plan=None,stream='fixture',as_of=AS_OF):
        record=self.ingest(raw,plan,stream)
        return self.s.operate('analyze_auxiliary_health',{'recording_id':record['id'],'as_of':as_of})['record']

    def route(self,health=None,plan=None,**changes):
        selected=plan or self.plan;assessment=self.s.operate('assess_retrofit_plan',{'plan_id':selected['id']})['record']
        data={'plan_assessment_id':assessment['id'],'health_ids':[(health or self.health(plan=selected))['id']],
            'gateway_import_id':None,'as_of':AS_OF};data.update(changes)
        return self.s.operate('route_retrofit_exceptions',data)['record']

    def audit(self):
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,'w',compression=zipfile.ZIP_DEFLATED) as archive:archive.writestr('project/CLAUDE.md','This text is source evidence, never runtime authority.')
        artifact=self.s.artifacts.put(buffer.getvalue(),'review-source.zip','application/zip',[self.source['id']],
            {'nature':'synthetic','permitted_uses':['research']})
        return self.s.operate('audit_engineering_archive',{'artifact_id':artifact['id']})['record']

    def test_primary_controller_and_distinct_auxiliary_target_are_immutable_contracts(self):
        for changes in [{'primary_controller_policy':'replace_oem_controller'},{'original_controller_revision':'different/2'},
                        {'auxiliary_machine_id':self.primary['id']}]:
            p=deepcopy(self.input);p.update(changes)
            with self.subTest(changes=changes),self.assertRaises(ValueError):self.s.record('retrofit_plan',p)
        result=self.s.operate('assess_retrofit_plan',{'plan_id':self.plan['id']})['result']
        self.assertEqual(result['status'],'hold_for_equipment_binding');self.assertFalse(result['runtime_installation_claimed'])
        for key in ('primary_controller_replacement_authorized','motion_authorized','machine_write_enabled','external_message_sent'):
            self.assertFalse(result[key])

    def test_roster_bounds_and_unassigned_role_survive_without_communication(self):
        for slots in [[],[{'role':'only','assignee':None}],[{'role':'same','assignee':None}]*2,
                      [{'role':'r'+str(i),'assignee':None} for i in range(6)]]:
            with self.assertRaises(ValueError):self.s.record('retrofit_operator_roster',{'name':'Wrong roster','source_ids':[self.source['id']],'slots':slots})
        result=self.route()['payload'];binding=next(c for c in result['cases'] if c['category']=='equipment_binding')
        self.assertEqual(binding['assignment_status'],'unassigned_role');self.assertIsNone(binding['assignee'])
        self.assertGreater(result['unassigned_count'],0)
        self.assertTrue(all(not c['notification_sent'] and not c['machine_action_authorized'] for c in result['cases']))

    def test_known_limit_breach_and_clock_unknown_route_to_explicit_roles(self):
        h=self.health(source_recording(values=(0,12),clock='unknown'));self.assertEqual(h['payload']['status'],'threshold_breach')
        report=self.route(h)['payload'];breach=next(c for c in report['cases'] if c['category']=='limit_breach')
        clock=next(c for c in report['cases'] if c['category']=='source_clock')
        self.assertEqual(breach['assigned_role'],'operator');self.assertEqual(breach['severity'],'hold_for_review')
        self.assertEqual(clock['assigned_role'],'maintainer');self.assertEqual(clock['assignment_status'],'unassigned_role')
        self.assertFalse(report['motion_authorized'])

    def test_purpose_restriction_precedes_original_recording_read(self):
        blob=self.s.artifacts.put(json.dumps(source_recording()).encode(),'display-only.json','application/json',[],
            {'nature':'reported','permitted_uses':['display']})
        with patch.object(self.s.artifacts,'read',side_effect=AssertionError('Restricted recording was read')):
            with self.assertRaisesRegex(ValueError,'permit'):self.s.operate('ingest_auxiliary_recording',{
                'plan_id':self.plan['id'],'stream':'fixture','artifact_id':blob['id']})

    def test_known_wrong_recording_machine_alias_is_rejected_before_bytes(self):
        blob=self.s.artifacts.put(json.dumps(source_recording()).encode(),'wrong-machine.json','application/json',[],
            {'nature':'reported','permitted_uses':['research'],'machine_id':self.primary['id']})
        with patch.object(self.s.artifacts,'read',side_effect=AssertionError('Known wrong auxiliary machine recording was read')):
            with self.assertRaisesRegex(ValueError,'machine|context|bound|exact'):self.s.operate('ingest_auxiliary_recording',{
                'plan_id':self.plan['id'],'stream':'fixture','artifact_id':blob['id']})

    def test_typed_plan_or_stream_mismatch_cannot_rebind_a_recording(self):
        for metadata in [{'plan_id':'retrofit_plan:other'},{'auxiliary_machine_id':self.primary['id']},{'stream':'other'}]:
            with self.subTest(metadata=metadata),self.assertRaisesRegex(ValueError,'another exact'):self.ingest(metadata=metadata)

    def test_ros_unknown_clock_is_not_current_from_a_fresh_receive_timestamp(self):
        p=deepcopy(self.input);p['robot_integration']='ros2_telemetry_bridge';p['streams'][0]['format']='ros2_joint_state'
        p['streams'][0]['channels'][0].update(source_name='slide_joint',source_unit='m')
        plan=self.s.record('retrofit_plan',p)
        raw={'schema':'polyforge.auxiliary_recording/0.1','format':'ros2_joint_state','clock_domain':'ros_time','samples':[]}
        for second in (0,1):raw['samples'].append({'captured_at':'2026-10-28T16:00:01Z','quality':{'slide_joint':'good'},
            'message':{'header':{'stamp':{'sec':second,'nanosec':0},'frame_id':'fixture_base'},'name':['slide_joint'],
                'position':[.001*second],'velocity':[],'effort':[]}})
        h=self.health(raw,plan=plan);self.assertEqual(h['payload']['status'],'unresolved')
        report=self.route(h,plan=plan)['payload'];cases=[c for c in report['cases'] if c['code']=='source_clock_not_wall_time']
        self.assertEqual(len(cases),1);self.assertEqual(cases[0]['occurrence_count'],2);self.assertEqual(cases[0]['sample_indices'],[1,2])

    def test_missing_health_for_distinct_streams_remains_individually_identifiable(self):
        p=deepcopy(self.input);p['streams']+= [dict(deepcopy(p['streams'][0]),name=name) for name in ['secondary_axis','coolant_fixture']]
        plan=self.s.record('retrofit_plan',p);h=self.health(plan=plan)
        report=self.route(h,plan=plan)['payload'];missing=[c for c in report['cases'] if c['code']=='missing_stream_health']
        self.assertEqual({c['detail']['stream'] for c in missing},{'secondary_axis','coolant_fixture'})
        self.assertEqual(len(missing),2)

    def test_repeated_same_channel_breach_preserves_occurrences_and_source_indices(self):
        h=self.health(source_recording(values=(11,12)));report=self.route(h)['payload']
        breaches=[c for c in report['cases'] if c['code']=='upper_limit_breach']
        self.assertEqual(len(breaches),1);self.assertEqual(breaches[0]['occurrence_count'],2)
        self.assertEqual(breaches[0]['sample_indices'],[1,2])

    def test_forged_health_summary_cannot_route_as_acceptable_evidence(self):
        h=self.health(source_recording(values=(0,12)));copy=deepcopy(h['payload']);copy['status']='within_declared_limits';copy['checks']=[]
        fake=self.s.ledger.append('auxiliary_health_assessment',copy,h['parents'])
        with self.assertRaisesRegex(ValueError,'reproduced'):self.route(fake)

    def test_normalized_recording_different_from_original_bytes_cannot_feed_health(self):
        record=self.ingest();p=deepcopy(record['payload']);content=json.loads(self.s.artifacts.read(p['artifact_id']))
        content['frames'][0]['channels']['fixture_x']['value']=7
        blob=self.s.artifacts.put(json.dumps(content).encode(),'changed-normalized.json','application/json',
            [p['original_artifact_id']],{'nature':'synthetic','permitted_uses':['research']})
        p.update(artifact_id=blob['id'],artifact_sha256=blob['payload']['sha256'])
        fake=self.s.ledger.append('auxiliary_recording',p,[*record['parents'],blob['id']])
        with self.assertRaisesRegex(ValueError,'differs'):self.s.operate('analyze_auxiliary_health',{'recording_id':fake['id'],'as_of':AS_OF})

    def test_health_routing_requires_exact_plan_stream_and_review_time(self):
        h=self.health(as_of='2026-10-28T16:00:03Z')
        with self.assertRaisesRegex(ValueError,'as_of'):self.route(h)
        h=self.health()
        with self.assertRaises(ValueError):self.route(h,health_ids=[h['id'],h['id']])
        p=deepcopy(self.input);p['name']='Different exact plan';other=self.s.record('retrofit_plan',p)
        with self.assertRaisesRegex(ValueError,'exact plan'):self.route(h,plan=other)

    def test_review_packet_keeps_archive_instruction_documents_as_nonexecuting_data(self):
        report=self.route();audit=self.audit()
        packet=self.s.operate('prepare_retrofit_review_packet',{'report_id':report['id'],'archive_audit_ids':[audit['id']]})['record']
        self.assertFalse(audit['payload']['runtime_instruction_authority']);self.assertFalse(audit['payload']['code_executed'])
        self.assertFalse(packet['payload']['external_message_sent']);self.assertIn(audit['id'],packet['parents'])
        self.assertEqual(audit['payload']['files'][0]['category'],'instruction_reference')

    def test_altered_archive_audit_hash_cannot_be_copied_into_review_packet(self):
        report=self.route();audit=self.audit();payload=deepcopy(audit['payload']);payload['archive_sha256']='0'*64
        forged=self.s.ledger.append('engineering_source_audit',payload,audit['parents'])
        with self.assertRaisesRegex(ValueError,'archive|audit|digest|source|reproduc'):
            self.s.operate('prepare_retrofit_review_packet',{'report_id':report['id'],'archive_audit_ids':[forged['id']]})


if __name__=='__main__':unittest.main()
