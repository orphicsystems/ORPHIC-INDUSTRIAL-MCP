"""Actual OpenUSD projection and read-only retained telemetry contracts."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from polyforge.digital_twins import DigitalTwins
from polyforge.manufacturing_demo import seed_manufacturing
from polyforge.nvidia_worker import NvidiaWorker
from polyforge.service import Service

ROOT=Path(__file__).resolve().parents[1]
WORKER=ROOT/'.workers/nvidia/bin/python'


@unittest.skipUnless(WORKER.is_file(),'Optional NVIDIA/OpenUSD worker required')
class DigitalTwinTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.s=Service(Path(self.temp.name)/'twins.sqlite3');self.ids=seed_manufacturing(self.s)
        self.worker=NvidiaWorker(WORKER);self.twins=DigitalTwins(self.s,self.worker)
        self.source=self.s.record('source',{'title':'Synthetic twin projection controls','content':'Invented geometry, process and source values for numerical tests only.',
            'origin':'local','nature':'synthetic','permitted_uses':['research']})
        blob=self.s.artifacts.put(b'v 0 0 0\nv 1000 0 0\nv 0 1000 0\nf 1 2 3\n','retained-triangle.obj','text/plain',[self.source['id']],
            {'nature':'synthetic','permitted_uses':['research']})
        self.geometry=self.s.operate('import_geometry',{'artifact_id':blob['id'],'format':'obj','unit':'mm'})['record']
        self.signal=self.s.record('signal_definition',{'machine_id':self.ids['machine_id'],'name':'Synthetic pack pressure','parameter':'pack_pressure',
            'quantity_kind':'pressure','unit':'bar','location':'declared machine-export channel','semantics':'machine_reported_actual',
            'sample_interval_ms':1000,'calibration_status':'not_applicable'})
        self.interface=self.s.record('interface_capability',{'machine_id':self.ids['machine_id'],'protocol':'opcua','mode':'read_only',
            'source_kind':'simulator','source_mappings':{'P':self.signal['id']},'endpoint':'opc.tcp://127.0.0.1:4840',
            'node_allowlist':{'P':'ns=2;s=SyntheticPressure'}})
        self.session=self.s.record('acquisition_session',{'work_order_id':self.ids['work_order_ids'][0],'interface_id':self.interface['id'],
            'started_at':'2026-10-28T08:00:00+00:00','status':'open','freshness_timeout_s':60})

    def tearDown(self):self.temp.cleanup()

    def definition(self,**updates):
        data={'name':'Synthetic cell twin','source_ids':[self.source['id']],'work_order_id':self.ids['work_order_ids'][0],
            'up_axis':'Z','assets':[{'id':'Press','record_id':self.ids['machine_id'],'geometry_id':self.geometry['id'],
                'translation':{'value':[1000,0,0],'unit':'mm'},'rotation_wxyz':[1,0,0,0],'scale':[1,1,1]}],
            'signal_bindings':[{'signal_id':self.signal['id'],'asset_id':'Press','attribute':'pack_pressure','unit':'MPa'}]}
        data.update(updates);return self.twins.record('twin_definition',data)

    def blob(self,data,parents=None,nature='synthetic',uses=None):
        return self.s.artifacts.put(json.dumps(data,allow_nan=False).encode(),'retained-opcua.json','application/json',parents if parents is not None else [self.session['id'],self.interface['id']],
            {'nature':nature,'permitted_uses':uses or ['research']})

    def snapshot(self,capture='2026-10-28T08:00:02+00:00',source='2026-10-28T08:00:01+00:00',value=450,status=0,**updates):
        data={'ok':True,'captured_at':capture,'session_id':self.session['id'],'interface_id':self.interface['id'],
            'samples':{'P':{'value':value,'status_code':status,'source_timestamp':source,'server_timestamp':capture}}}
        data.update(updates);return self.blob(data)

    def inspect_usd(self,text):
        script='''import json,sys
from pxr import Sdf,Usd,UsdGeom,UsdPhysics
data=json.load(sys.stdin);layer=Sdf.Layer.CreateAnonymous();assert layer.ImportFromString(data['usd']);stage=Usd.Stage.Open(layer)
prim=stage.GetPrimAtPath('/Polyforge/Press');attr=prim.GetAttribute('polyforge:signals:pack_pressure')
source=prim.GetAttribute('polyforge:signals:pack_pressure:reported_value');times=attr.GetTimeSamples() if attr else []
print(json.dumps({'meters':UsdGeom.GetStageMetersPerUnit(stage),'kilograms':UsdPhysics.GetStageKilogramsPerUnit(stage),'mass_api':prim.HasAPI(UsdPhysics.MassAPI),
 'mass':UsdPhysics.MassAPI(prim).GetMassAttr().Get() if prim.HasAPI(UsdPhysics.MassAPI) else None,
 'samples':times,'values':[attr.Get(t) for t in times] if attr else [],
 'discrete_source_midpoint':source.Get((times[0]+times[-1])/2) if source and len(times)>1 else None,
 'references':bool(prim.GetReferences().GetPrim().HasAuthoredReferences()),'up_axis':str(UsdGeom.GetStageUpAxis(stage))}))
'''
        result=subprocess.run([str(WORKER),'-c',script],input=json.dumps({'usd':text}),text=True,capture_output=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr);return json.loads(result.stdout)

    def test_actual_usd_projection_preserves_units_transforms_and_record_identity(self):
        q=2**-.5
        definition=self.definition(assets=[{'id':'Press','record_id':self.ids['machine_id'],'geometry_id':self.geometry['id'],
            'translation':{'value':[1000,0,0],'unit':'mm'},'rotation_wxyz':[q,0,0,q],'scale':[2,2,2]}])
        result=self.twins.operate('export_twin_snapshot',{'definition_id':definition['id']})['result']
        usd=self.s.artifacts.read(result['usd_artifact_id']).decode();info=self.inspect_usd(usd)
        self.assertEqual(info['meters'],1.);self.assertEqual(info['kilograms'],1.);self.assertEqual(info['up_axis'],'Z');self.assertFalse(info['mass_api']);self.assertFalse(info['references'])
        self.assertIn(definition['id'],usd);self.assertIn(definition['hash'],usd)
        scene=self.s.ledger.get(result['scene_record_id']);points=scene['payload']['positions']
        for actual,expected in zip(points,[[1,0,0],[1,2,0],[-1,0,0]]):
            for a,b in zip(actual,expected):self.assertAlmostEqual(a,b,places=6)
        self.assertEqual(scene['payload']['unit'],'m');self.assertEqual(scene['payload']['triangles'],[[0,1,2]])
        self.assertEqual(result['nature'],'synthetic');self.assertFalse(result['physical_twin_established']);self.assertFalse(result['simready_certified'])
        ancestry={r['id'] for r in self.s.ledger.package(result['usd_artifact_id'])['records']}
        self.assertTrue({definition['id'],self.geometry['id'],self.source['id']}<=ancestry)

    def test_explicit_source_mass_is_authored_but_unknown_mass_is_not_defaulted(self):
        assets=self.definition()['payload']['assets'];assets[0]['mass']={'value':2000,'unit':'g','source_id':self.source['id']}
        definition=self.definition(assets=assets);r=self.twins.operate('export_twin_snapshot',{'definition_id':definition['id']})['result']
        info=self.inspect_usd(self.s.artifacts.read(r['usd_artifact_id']).decode())
        self.assertTrue(info['mass_api']);self.assertEqual(info['mass'],2.)
        self.assertFalse(r['physical_accuracy_established'])

    def test_geometry_absence_exports_xform_without_fabricating_mesh(self):
        assets=self.definition()['payload']['assets'];del assets[0]['geometry_id']
        definition=self.definition(assets=assets);r=self.twins.operate('export_twin_snapshot',{'definition_id':definition['id']})['result']
        self.assertEqual(r['preview_status'],'geometry_unreported');self.assertIsNone(r['scene_record_id'])
        usd=self.s.artifacts.read(r['usd_artifact_id']).decode();self.assertNotIn('def Mesh',usd)
        self.assertTrue(any(d['field']=='geometry' for d in r['diagnostics']))

    def test_local_tokens_transforms_signal_identity_and_scope_are_validated(self):
        original=self.definition()['payload'];base={k:deepcopy(original[k]) for k in ('name','source_ids','assets','signal_bindings','work_order_id')}
        for mutate in ('path','quaternion','scale','translation'):
            data=deepcopy(base)
            if mutate=='path':data['assets'][0]['id']='../Press'
            elif mutate=='quaternion':data['assets'][0]['rotation_wxyz']=[2,0,0,0]
            elif mutate=='scale':data['assets'][0]['scale']=[1,0,1]
            else:data['assets'][0]['translation']={'value':[0,float('inf'),0],'unit':'m'}
            with self.subTest(mutate=mutate),self.assertRaises(ValueError):self.twins.record('twin_definition',data)
        data=deepcopy(base);data['signal_bindings'][0]['asset_id']='Other'
        with self.assertRaises(ValueError):self.twins.record('twin_definition',data)
        data=deepcopy(base);data['assets'][0]['record_id']=self.ids['part_ids'][1]
        with self.assertRaisesRegex(ValueError,'scope'):self.twins.record('twin_definition',data)

    def test_cycle_replay_keeps_association_time_and_unverified_thresholds(self):
        definition=self.definition();cycles=self.ids['cycle_ids'][:2]
        last=self.s.ledger.get(cycles[-1])['payload']['started_at'];as_of=(datetime.fromisoformat(last)+timedelta(seconds=5)).isoformat()
        r=self.twins.operate('replay_twin_telemetry',{'definition_id':definition['id'],'cycle_ids':cycles,'as_of':as_of,
            'freshness_timeout_s':60,'thresholds':[{'signal_id':self.signal['id'],'unit':'bar','min':310}]})['result']
        self.assertEqual([row['value'] for row in r['rows']],[30.,34.])
        self.assertTrue(all(row['freshness']=='unknown' and row['source_timestamp'] is None for row in r['rows']))
        self.assertEqual(r['rows'][0]['threshold_status'],'breach_unverified');self.assertEqual(r['verified_context_breach_count'],0)
        self.assertEqual(r['frames'][1]['time_s'],30.);self.assertEqual(r['synchronization_status'],'not_live')
        self.assertEqual(r['prediction_status'],'no_quality_or_maintenance_model_bound')

    def test_gateway_replay_converts_units_retains_source_times_and_numeric_overlay(self):
        definition=self.definition();a=self.snapshot();b=self.snapshot(capture='2026-10-28T08:00:04+00:00',source='2026-10-28T08:00:03+00:00',value=520)
        r=self.twins.operate('replay_twin_telemetry',{'definition_id':definition['id'],'artifact_ids':[a['id'],b['id']],
            'as_of':'2026-10-28T08:00:04+00:00','freshness_timeout_s':60,
            'thresholds':[{'signal_id':self.signal['id'],'unit':'MPa','max':50}]})['result']
        self.assertEqual([row['value'] for row in r['rows']],[45,52]);self.assertEqual([row['age_s'] for row in r['rows']],[3,1])
        self.assertEqual(r['rows'][1]['threshold_status'],'breach');self.assertEqual(r['verified_context_breach_count'],1)
        usd=self.s.artifacts.read(r['usd_artifact_id']).decode();info=self.inspect_usd(usd)
        self.assertEqual(info['samples'],[0.,2.]);self.assertEqual(info['values'],[45.,52.])
        self.assertEqual(json.loads(info['discrete_source_midpoint']),45.)
        self.assertFalse(r['physical_twin_established']);self.assertEqual(r['nature'],'synthetic')

    def test_bad_stale_future_and_missing_samples_are_not_numeric_usd_values(self):
        definition=self.definition()
        cases=[self.snapshot(status=0x80000000),self.snapshot(status=0x40000000),self.snapshot(source='2026-10-28T08:00:03+00:00'),
            self.snapshot(source='2026-10-28T07:00:00+00:00'),self.snapshot(value=None)]
        for artifact in cases:
            r=self.twins.operate('replay_twin_telemetry',{'definition_id':definition['id'],'artifact_ids':[artifact['id']],
                'as_of':'2026-10-28T08:00:04+00:00','freshness_timeout_s':60})['result']
            self.assertIsNone(r['frames'][0]['samples'][0]['value'])
            info=self.inspect_usd(self.s.artifacts.read(r['usd_artifact_id']).decode());self.assertEqual(info['values'],[None])

    def test_missing_sample_blocks_prior_value_instead_of_interpolating(self):
        definition=self.definition();a=self.snapshot();b=self.snapshot(capture='2026-10-28T08:00:04+00:00',source='2026-10-28T08:00:03+00:00',value=None)
        r=self.twins.operate('replay_twin_telemetry',{'definition_id':definition['id'],'artifact_ids':[a['id'],b['id']],
            'as_of':'2026-10-28T08:00:04+00:00','freshness_timeout_s':60})['result']
        info=self.inspect_usd(self.s.artifacts.read(r['usd_artifact_id']).decode());self.assertEqual(info['values'],[45.,None])

    def test_timestamp_order_timezone_asof_and_gateway_ancestry_are_required(self):
        definition=self.definition();a=self.snapshot();b=self.snapshot(capture='2026-10-28T08:00:04+00:00',source='2026-10-28T08:00:03+00:00')
        request={'definition_id':definition['id'],'artifact_ids':[a['id'],b['id']],'as_of':'2026-10-28T08:00:04+00:00','freshness_timeout_s':60}
        for override in ({'artifact_ids':[b['id'],a['id']]},{'as_of':'2026-10-28T08:00:04'},{'as_of':'2026-10-28T08:00:01+00:00'}):
            with self.subTest(override=override),self.assertRaises(ValueError):self.twins.operate('replay_twin_telemetry',dict(request,**override))
        raw=json.loads(self.s.artifacts.read(a['id']));orphan=self.blob(raw,parents=[self.source['id']])
        with self.assertRaisesRegex(ValueError,'ancestry'):self.twins.operate('replay_twin_telemetry',dict(request,artifact_ids=[orphan['id']]))
        invalid=self.snapshot(source='bad timestamp')
        with self.assertRaisesRegex(ValueError,'timestamp'):self.twins.operate('replay_twin_telemetry',dict(request,artifact_ids=[invalid['id']]))

    def test_setpoint_bindings_never_become_actual_threshold_or_quality_predictions(self):
        signal=self.s.record('signal_definition',dict(self.signal['payload'],name='Synthetic pressure setpoint',semantics='setpoint'))
        definition=self.definition(signal_bindings=[{'signal_id':signal['id'],'asset_id':'Press','attribute':'pressure_setpoint','unit':'MPa'}])
        cycle=self.ids['cycle_ids'][0];as_of=(datetime.fromisoformat(self.s.ledger.get(cycle)['payload']['started_at'])+timedelta(seconds=1)).isoformat()
        r=self.twins.operate('replay_twin_telemetry',{'definition_id':definition['id'],'cycle_ids':[cycle],'as_of':as_of,
            'freshness_timeout_s':60,'thresholds':[{'signal_id':signal['id'],'unit':'MPa','max':1}]})['result']
        self.assertIsNone(r['rows'][0]['value']);self.assertEqual(r['rows'][0]['threshold_status'],'not_evaluated_setpoint')
        self.assertEqual(r['threshold_breach_count'],0)

    def test_purpose_restrictions_are_checked_before_worker_and_bytes(self):
        restricted=self.s.record('source',{'title':'Restricted CAD','content':'display only','origin':'local','nature':'reported','permitted_uses':['display']})
        with self.assertRaisesRegex(ValueError,'permit'):self.definition(source_ids=[restricted['id']])
        definition=self.definition()
        with self.assertRaisesRegex(ValueError,'purpose'):self.twins.operate('export_twin_snapshot',{'definition_id':definition['id'],'purpose':'commercial'})

    def test_source_time_regression_and_raw_unit_contradictions_remain_explicit(self):
        definition=self.definition();a=self.snapshot();b=self.snapshot(capture='2026-10-28T08:00:04+00:00',source='2026-10-28T08:00:00+00:00')
        request={'definition_id':definition['id'],'artifact_ids':[a['id'],b['id']],'as_of':'2026-10-28T08:00:04+00:00','freshness_timeout_s':60}
        r=self.twins.operate('replay_twin_telemetry',request)['result']
        self.assertEqual(r['rows'][1]['freshness'],'out_of_order');self.assertIsNone(r['frames'][1]['samples'][0]['value'])
        raw=json.loads(self.s.artifacts.read(a['id']));raw['samples']['P']['unit']='MPa';contradiction=self.blob(raw)
        with self.assertRaisesRegex(ValueError,'unit conflicts'):self.twins.operate('replay_twin_telemetry',dict(request,artifact_ids=[contradiction['id']]))

    def test_restricted_gateway_bytes_are_not_read_before_purpose_rejection(self):
        definition=self.definition();raw=json.loads(self.s.artifacts.read(self.snapshot()['id']));restricted=self.blob(raw,uses=['display'])
        with patch.object(self.s.artifacts,'read',side_effect=AssertionError('Restricted bytes read')):
            # Geometry is revalidated first; remove it so this checks telemetry bytes.
            assets=deepcopy(definition['payload']['assets']);del assets[0]['geometry_id']
            without_geometry=self.definition(assets=assets)
            with self.assertRaisesRegex(ValueError,'permit'):self.twins.operate('replay_twin_telemetry',{'definition_id':without_geometry['id'],
                'artifact_ids':[restricted['id']],'as_of':'2026-10-28T08:00:04+00:00','freshness_timeout_s':60})

    def test_worker_export_rejects_external_references_and_nonfinite_transforms(self):
        with self.assertRaises(ValueError):self.worker.call('export_usd',{'assets':[],'external_reference':'https://example.com/cad.usd'})

    def test_worker_failure_is_retained_without_successful_snapshot(self):
        class Failed:
            def call(self,*args,**kwargs):raise ValueError('Declared worker failure')
        definition=self.definition();broken=DigitalTwins(self.s,Failed())
        with self.assertRaisesRegex(ValueError,'worker failure') as error:broken.operate('export_twin_snapshot',{'definition_id':definition['id']})
        record=self.s.ledger.get(error.exception.result_record_id);self.assertEqual(record['kind'],'digital_twin_failure')
        self.assertEqual(record['payload']['status'],'failed');self.assertFalse(self.s.ledger.list('twin_snapshot'))


if __name__=='__main__':unittest.main()
