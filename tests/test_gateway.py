"""Read-only gateway imports and a real isolated loopback OPC UA server/client."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from polyforge.artifacts import ArtifactStore
from polyforge.gateway import Gateway, ROOT
from polyforge.manufacturing_demo import seed_manufacturing
from polyforge.service import Service


def now():
    return datetime.now(timezone.utc).isoformat()


class GatewayFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.service = Service(Path(self.temp.name)/'ledger.sqlite3')
        self.ids = seed_manufacturing(self.service)
        self.artifacts = ArtifactStore(self.service.ledger)
        self.gateway = Gateway(self.service.ledger, self.artifacts)
        self.signal = self.gateway.record('signal_definition', {
            'machine_id': self.ids['machine_id'], 'name': 'Imported pack pressure', 'parameter': 'pack_pressure',
            'quantity_kind': 'pressure', 'unit': 'bar', 'location': 'Machine export channel, not a cavity sensor',
            'semantics': 'machine_reported_actual', 'sample_interval_ms': 1000, 'calibration_status': 'not_applicable'})
        self.interface = self.gateway.record('interface_capability', {
            'machine_id': self.ids['machine_id'], 'protocol': 'euromap63_file', 'mode': 'read_only',
            'source_kind': 'simulator', 'source_mappings': {'PackPressure': self.signal['id']}})
        self.session = self.new_session(self.interface)

    def tearDown(self):
        self.temp.cleanup()

    def new_session(self, interface):
        return self.gateway.record('acquisition_session', {
            'work_order_id': self.ids['work_order_ids'][0], 'interface_id': interface['id'],
            'started_at': now(), 'status': 'open', 'freshness_timeout_s': 60})

    def artifact(self, content, nature='synthetic'):
        return self.artifacts.put(content, 'machine-export.txt', 'text/plain', metadata={
            'nature': nature, 'capture_channel': 'synthetic_generator' if nature=='synthetic' else 'instrument',
            'permitted_uses': ['research']})

    def ingest(self, content, format='json', **overrides):
        artifact = self.artifact(content)
        data={'session_id': self.session['id'], 'artifact_id': artifact['id'], 'format': format}
        data.update(overrides)
        return self.gateway.operate('ingest_gateway_export', data)

    def row(self, number=9, **overrides):
        result={'cycle_number':number, 'started_at':now(), 'status':'completed', 'PackPressure':450}
        result.update(overrides)
        return result


class GatewayTests(GatewayFixture):
    def test_json_import_retains_raw_bytes_and_full_machine_genealogy(self):
        raw=json.dumps({'rows':[self.row()]}).encode()
        response=self.ingest(raw)
        self.assertEqual(response['result']['cycle_count'],1)
        artifact_id=response['result']['artifact_id']
        self.assertEqual(self.artifacts.read(artifact_id),raw)
        cycle=self.service.ledger.get(response['result']['cycle_ids'][0])
        self.assertEqual(cycle['payload']['actuals']['pack_pressure'],{'value':450.0,'unit':'bar'})
        self.assertEqual(cycle['payload']['nature'],'synthetic')
        ancestors={r['id'] for r in self.service.ledger.package(cycle['id'])['records']}
        self.assertTrue({artifact_id,self.session['id'],self.interface['id'],self.signal['id'],self.ids['machine_id']} <= ancestors)
        self.assertFalse(response['result']['writes_enabled'])

    def test_csv_mapping_and_compatible_units(self):
        content=f'cycle_number,started_at,status,PackPressure\n9,{now()},completed,450\n'.encode()
        response=self.ingest(content,'csv')
        analysis=self.gateway.manufacturing.operate('analyze_cycles',{'work_order_id':self.ids['work_order_ids'][0]})['result']
        row=next(r for r in analysis['cycles'] if r['cycle_id']==response['result']['cycle_ids'][0])
        pressure=next(d for d in row['deviations'] if d['parameter']=='pack_pressure')
        self.assertEqual(pressure['actual'],45)
        self.assertEqual(pressure['delta'],0)

    def test_xml_export_shape(self):
        raw=f'<Euromap63Export><Cycle cycle_number="9" started_at="{now()}" status="rejected"><Signal name="PackPressure" value="440"/></Cycle></Euromap63Export>'.encode()
        response=self.ingest(raw,'xml')
        cycle=self.service.ledger.get(response['result']['cycle_ids'][0])['payload']
        self.assertEqual(cycle['status'],'rejected')
        self.assertEqual(cycle['actuals']['pack_pressure']['value'],440)

    def test_import_batch_rolls_back_when_later_row_has_existing_cycle_key(self):
        artifact=self.artifact(json.dumps([self.row(9),self.row(1)]).encode())
        before=len(self.service.ledger.list())
        with self.assertRaises(ValueError):
            self.gateway.operate('ingest_gateway_export',{'session_id':self.session['id'],'artifact_id':artifact['id'],'format':'json'})
        self.assertEqual(len(self.service.ledger.list()),before)
        self.assertFalse(any(r['payload']['cycle_number']==9 for r in self.service.ledger.list('cycle')))
        self.assertTrue(self.service.ledger.verify_chain()['valid'])

    def test_malformed_nonfinite_and_duplicate_fields_rejected(self):
        contents=[(b'{','json'),(json.dumps([self.row(),self.row()]).encode(),'json'),
                  (b'cycle_number,cycle_number\n9,9','csv'),
                  (b'<!DOCTYPE foo><Euromap63Export/>','xml'),
                  (json.dumps([self.row(PackPressure='NaN')]).encode(),'json')]
        for content,format in contents:
            with self.subTest(format=format,content=content[:30]):
                artifact=self.artifact(content)
                before=len(self.service.ledger.list('cycle'))
                with self.assertRaises(ValueError):
                    self.gateway.operate('ingest_gateway_export',{'session_id':self.session['id'],'artifact_id':artifact['id'],'format':format})
                self.assertEqual(len(self.service.ledger.list('cycle')),before)

    def test_missing_signal_is_not_imputed_as_zero(self):
        response=self.ingest(json.dumps([self.row(PackPressure='')]).encode())
        cycle=self.service.ledger.get(response['result']['cycle_ids'][0])['payload']
        self.assertEqual(cycle['actuals'],{})

    def test_setpoint_signal_is_not_relabelled_actual(self):
        signal=self.gateway.record('signal_definition',dict(self.signal['payload'],name='Requested pressure',semantics='setpoint'))
        interface=self.gateway.record('interface_capability',dict(self.interface['payload'],source_mappings={'PackPressure':signal['id']}))
        session=self.new_session(interface)
        response=self.ingest(json.dumps([self.row()]).encode(),session_id=session['id'])
        self.assertEqual(self.service.ledger.get(response['result']['cycle_ids'][0])['payload']['actuals'],{})

    def test_signal_dimensions_and_simulator_origin_are_enforced(self):
        with self.assertRaises(ValueError):
            self.gateway.record('signal_definition',dict(self.signal['payload'],unit='g'))
        artifact=self.artifact(json.dumps([self.row()]).encode(),nature='physical')
        with self.assertRaises(ValueError):
            self.gateway.operate('ingest_gateway_export',{'session_id':self.session['id'],'artifact_id':artifact['id'],'format':'json'})

    def test_close_and_stale_session_states(self):
        stale=self.gateway.record('acquisition_session',{'work_order_id':self.ids['work_order_ids'][0],
            'interface_id':self.interface['id'],'started_at':(datetime.now(timezone.utc)-timedelta(minutes=5)).isoformat(),
            'status':'open','freshness_timeout_s':1})
        self.assertEqual(next(s for s in self.gateway.state()['sessions'] if s['session_id']==stale['id'])['status'],'stale')
        self.gateway.operate('close_acquisition',{'session_id':self.session['id']})
        with self.assertRaises(ValueError):
            self.ingest(json.dumps([self.row()]).encode())

    def test_credentials_and_write_operations_are_not_persisted(self):
        before=len(self.service.ledger.list())
        with self.assertRaises(ValueError):
            self.gateway.record('interface_capability',dict(self.interface['payload'],password='must-not-be-retained'))
        with self.assertRaisesRegex(ValueError,'write'):
            self.gateway.operate('apply_machine_change',{'session_id':self.session['id']})
        self.assertEqual(len(self.service.ledger.list()),before)

    def test_completed_session_cannot_be_reopened_by_status_record(self):
        self.gateway.operate('close_acquisition',{'session_id':self.session['id']})
        with self.assertRaisesRegex(ValueError,'reopened'):
            self.gateway.record('acquisition_status',{'session_id':self.session['id'],'status':'open','observed_at':now()})

    def test_missing_named_authentication_binding_blocks_network_request(self):
        bindings={'username_env':'POLYFORGE_TEST_OPCUA_USER','password_env':'POLYFORGE_TEST_OPCUA_PASSWORD','security_env':'POLYFORGE_TEST_OPCUA_SECURITY'}
        interface=self.gateway.record('interface_capability',dict(self.interface['payload'],protocol='opcua',
            endpoint='opc.tcp://example.com:4840',node_allowlist={'PackPressure':'ns=2;s=PackPressure'},authentication=bindings))
        session=self.new_session(interface)
        before=len(self.service.ledger.list())
        with patch.dict(os.environ,{name:'' for name in bindings.values()}):
            with self.assertRaisesRegex(ValueError,'binding is not present'):
                self.gateway.operate('read_opcua',{'session_id':session['id'],'cycle_number':9,'cycle_status':'completed','started_at':now()})
        self.assertEqual(len(self.service.ledger.list()),before)

    def test_gateway_worker_override_drives_installed_state(self):
        missing=Path(self.temp.name)/'missing-worker-python'
        with patch.dict(os.environ,{'POLYFORGE_GATEWAY_PYTHON':str(missing)}):
            configured=Gateway(self.service.ledger,self.artifacts)
        self.assertEqual(configured.worker_python,missing)
        self.assertFalse(configured.state()['opcua_worker_installed'])

    def test_unknown_external_opcua_target_requires_authenticated_route(self):
        data=dict(self.interface['payload'],protocol='opcua',endpoint='opc.tcp://example.com:4840',node_allowlist={'PackPressure':'ns=2;s=PackPressure'})
        with self.assertRaisesRegex(ValueError,'authenticated'):
            self.gateway.record('interface_capability',data)
        for endpoint in ['http://127.0.0.1:4840','opc.tcp://user:password@localhost:4840']:
            with self.assertRaises(ValueError):
                self.gateway.record('interface_capability',dict(data,endpoint=endpoint))


@unittest.skipUnless((ROOT/'.workers/gateway/bin/python').is_file(), 'Optional OPC UA worker not installed')
class LocalOPCUATests(GatewayFixture):
    def setUp(self):
        super().setUp()
        listener=socket.socket(); listener.bind(('127.0.0.1',0)); self.port=listener.getsockname()[1]; listener.close()
        self.endpoint=f'opc.tcp://127.0.0.1:{self.port}/polyforge-test/'
        self.ready=Path(self.temp.name)/'ready.json'
        script='''
import asyncio,json,sys
from pathlib import Path
from asyncua import Server,ua
async def main():
    server=Server(); await server.init(); server.set_endpoint(sys.argv[1])
    ns=await server.register_namespace('urn:polyforge:gateway-test')
    press=await server.nodes.objects.add_object(ns,'Press')
    node=await press.add_variable(ua.NodeId('PackPressure',ns),ua.QualifiedName('PackPressure',ns),475.0)
    async with server:
        Path(sys.argv[2]).write_text(json.dumps({'PackPressure':node.nodeid.to_string()}))
        await asyncio.Event().wait()
asyncio.run(main())
'''
        self.process=subprocess.Popen([str(ROOT/'.workers/gateway/bin/python'),'-c',script,self.endpoint,str(self.ready)],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        deadline=time.monotonic()+20
        while not self.ready.exists() and self.process.poll() is None and time.monotonic()<deadline:
            time.sleep(.05)
        if not self.ready.exists():
            self.process.terminate(); self.process.wait(timeout=5)
            self.fail('Local OPC UA test server did not become ready')
        nodes=json.loads(self.ready.read_text())
        self.opc=self.gateway.record('interface_capability',{
            'machine_id':self.ids['machine_id'],'protocol':'opcua','mode':'read_only','source_kind':'simulator',
            'source_mappings':{'PackPressure':self.signal['id']},'endpoint':self.endpoint,'node_allowlist':nodes})
        self.opc_session=self.new_session(self.opc)

    def tearDown(self):
        self.process.terminate()
        self.process.wait(timeout=5)
        super().tearDown()

    def request(self,**overrides):
        data={'session_id':self.opc_session['id'],'cycle_number':9,'cycle_status':'completed','started_at':now(),'timeout_s':3}
        data.update(overrides)
        return self.gateway.operate('read_opcua',data)

    def test_live_loopback_numeric_snapshot_is_retained_and_imported(self):
        response=self.request()
        cycle=self.service.ledger.get(response['result']['cycle_ids'][0])['payload']
        self.assertEqual(cycle['actuals']['pack_pressure']['value'],475)
        self.assertEqual(cycle['nature'],'synthetic')
        raw=json.loads(self.artifacts.read(response['result']['artifact_id']))
        self.assertEqual(raw['values']['PackPressure'],475)
        self.assertEqual(raw['samples']['PackPressure']['status_code'],0)
        self.assertIsNotNone(raw['samples']['PackPressure']['source_timestamp'])
        self.assertEqual(raw['node_allowlist'],self.opc['payload']['node_allowlist'])
        self.assertFalse(response['result']['writes_enabled'])
        self.assertTrue(self.service.ledger.verify_chain()['valid'])

    def test_installed_worker_reads_without_checkout_relative_worker_path(self):
        executable=ROOT/'.workers/gateway/bin/python'
        absent_layout=Path(self.temp.name)/'installed-site-packages'
        absent_layout.mkdir()
        with patch('polyforge.gateway.ROOT',absent_layout), patch.dict(os.environ,{'POLYFORGE_GATEWAY_PYTHON':str(executable)}):
            installed=Gateway(self.service.ledger,self.artifacts)
            self.assertTrue(installed.state()['opcua_worker_installed'])
            response=installed.operate('read_opcua',{'session_id':self.opc_session['id'],'cycle_number':9,
                'cycle_status':'completed','started_at':now(),'timeout_s':3})
        raw=json.loads(self.artifacts.read(response['result']['artifact_id']))
        self.assertEqual(raw['values']['PackPressure'],475)
        self.assertEqual(raw['samples']['PackPressure']['status_code'],0)

    def test_disconnect_is_recorded_without_cycle_or_artifact_success(self):
        self.process.terminate(); self.process.wait(timeout=5)
        before=len(self.service.ledger.list('cycle'))
        with self.assertRaisesRegex(ValueError,'disconnected'):
            self.request(timeout_s=1)
        self.assertEqual(len(self.service.ledger.list('cycle')),before)
        statuses=[r for r in self.service.ledger.list('acquisition_status') if r['payload']['session_id']==self.opc_session['id']]
        self.assertEqual(statuses[-1]['payload']['status'],'disconnected')
