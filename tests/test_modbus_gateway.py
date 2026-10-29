"""Actual TCP -> declared vendor quality/clock -> authoritative gateway evidence."""
from copy import deepcopy
from datetime import datetime,timezone
import json
from pathlib import Path
import selectors
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from polyforge.edge_buffer import PACKET_SCHEMA
from polyforge.manufacturing_demo import seed_manufacturing
from polyforge.service import Service

ROOT=Path(__file__).resolve().parents[1]
WORKER=ROOT/'.workers/gateway/bin/python'


def now():return datetime.now(timezone.utc).isoformat()


def tag(address=0,data_type='uint16',table='holding_register',scale=1.):
    return {'table':table,'address':address,'data_type':data_type,'byte_order':'big','word_order':'big','scale':scale,'offset':0.}


SERVER=r'''
import asyncio,json,sys,time
from pathlib import Path
from pymodbus.server import ModbusTcpServer
from pymodbus.datastore import ModbusServerContext,ModbusDeviceContext,ModbusSequentialDataBlock

async def main():
    settings=json.loads(Path(sys.argv[1]).read_text());log=Path(sys.argv[2]);codes=[]
    words=[0]*65;words[1]=450
    if settings.get('invalid_pressure'):words[1:3]=[0x7fc0,0]
    words[3:5]=[0x7fc0,0] # source MeltTemp at protocol address2
    clock=int(time.time())+settings.get('clock_offset_s',0)
    words[5:7]=[(clock>>16)&65535,clock&65535] # Unix seconds at address4
    ctx=ModbusDeviceContext(hr=ModbusSequentialDataBlock(0,words),
        ir=ModbusSequentialDataBlock(0,[0,settings.get('status',1)]+[0]*63))
    def trace(sending,pdu):
        if not sending:codes.append(pdu.function_code);log.write_text(json.dumps(codes))
        return pdu
    server=ModbusTcpServer(ModbusServerContext(devices={1:ctx},single=False),address=('127.0.0.1',0),trace_pdu=trace)
    await server.serve_forever(background=True)
    print(json.dumps({'port':server.transport.sockets[0].getsockname()[1]}),flush=True)
    try:await asyncio.Event().wait()
    finally:await server.shutdown()
asyncio.run(main())
'''


@unittest.skipUnless(WORKER.is_file(),'Optional gateway worker requires scripts/setup-gateway.sh')
class ActualModbusGatewayTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.server=None;self.stderr=None
        self.s=Service(self.root/'ledger.sqlite3');self.g=self.s.gateway;self.ids=seed_manufacturing(self.s)
        self.source=self.s.record('source',{'title':'Synthetic software Modbus register/status/clock map','origin':'local',
            'nature':'synthetic','content':'Fictional pressure/status/time data from an actual local software TCP server; no physical equipment or vendor specification.',
            'permitted_uses':['research']})
        self.pressure=self.g.record('signal_definition',{'machine_id':self.ids['machine_id'],'name':'Mapped pressure control',
            'parameter':'pack_pressure','quantity_kind':'pressure','unit':'MPa','location':'Fictional software register map',
            'semantics':'machine_reported_actual','sample_interval_ms':1000,'calibration_status':'not_applicable'})
        self.temperature=self.g.record('signal_definition',{'machine_id':self.ids['machine_id'],'name':'Mapped temperature control',
            'parameter':'melt_temperature','quantity_kind':'absolute_temperature','unit':'K','location':'Fictional software register map',
            'semantics':'machine_reported_actual','sample_interval_ms':1000,'calibration_status':'not_applicable'})

    def tearDown(self):
        if self.server:
            self.server.terminate()
            try:self.server.wait(timeout=3)
            except subprocess.TimeoutExpired:self.server.kill();self.server.wait(timeout=3)
            self.server.stdout.close()
        if self.stderr:self.stderr.close()
        self.temp.cleanup()

    def start_server(self,**settings):
        script=self.root/'software-server.py';script.write_text(SERVER);config=self.root/'server-config.json';config.write_text(json.dumps(settings))
        self.codes=self.root/'function-codes.json';self.codes.write_text('[]');self.stderr=(self.root/'server-stderr.log').open('w+')
        self.server=subprocess.Popen([str(WORKER),'-u',str(script),str(config),str(self.codes)],stdout=subprocess.PIPE,stderr=self.stderr,text=True,cwd='/tmp')
        selector=selectors.DefaultSelector();selector.register(self.server.stdout,selectors.EVENT_READ)
        try:
            self.assertTrue(selector.select(timeout=5),'Software server did not report a ready loopback port')
            line=self.server.stdout.readline();self.assertTrue(line,'Software server stopped before readiness')
            port=json.loads(line)['port']
        finally:selector.close()
        return f'modbus.tcp://127.0.0.1:{port}'

    def interface_input(self,endpoint,*,status=True,clock=True,temperature=True):
        mappings={'PackPressure':self.pressure['id']}
        registers={'PackPressure':tag(scale=.1)}
        if temperature:mappings['MeltTemp']=self.temperature['id'];registers['MeltTemp']=tag(address=2,data_type='float32')
        if status:registers['DeviceStatus']=tag(table='input_register')
        if clock:registers['UnixTime']=tag(address=4,data_type='uint32')
        rule={'source_key':'DeviceStatus' if status else None,'good_values':[1] if status else [],'bad_values':[0] if status else [],
            'timestamp_key':'UnixTime' if clock else None}
        quality={key:deepcopy(rule) if status or clock else None for key in mappings}
        return {'machine_id':self.ids['machine_id'],'protocol':'modbus_tcp','mode':'read_only','source_kind':'simulator',
            'endpoint':endpoint,'device_id':1,'source_mappings':mappings,'register_allowlist':registers,'signal_quality':quality,
            'transport_boundary':'loopback_simulator','source_ids':[self.source['id']]}

    def session(self,interface,freshness=60):
        return self.g.record('acquisition_session',{'work_order_id':self.ids['work_order_ids'][0],'interface_id':interface['id'],
            'started_at':now(),'status':'open','freshness_timeout_s':freshness})

    def read_input(self,session,cycle=900):
        return {'session_id':session['id'],'cycle_number':cycle,'started_at':now(),'cycle_status':'completed','timeout_s':2}

    def acquire(self,*,settings=None,status=True,clock=True,temperature=True,cycle=900):
        interface=self.g.record('interface_capability',self.interface_input(self.start_server(**(settings or {})),status=status,clock=clock,temperature=temperature))
        session=self.session(interface);result=self.s.operate('read_modbus',self.read_input(session,cycle))
        raw=self.s.artifacts.read(result['result']['artifact_id']);snapshot=json.loads(raw)
        return result,snapshot,interface,session

    def test_actual_good_vendor_status_and_unix_clock_retain_scaled_pressure_once(self):
        result,snapshot,interface,session=self.acquire()
        self.assertEqual(result['record']['kind'],'gateway_import');self.assertEqual(result['result']['cycle_count'],1)
        cycle=self.s.ledger.get(result['result']['cycle_ids'][0])
        self.assertEqual(cycle['payload']['actuals'],{'pack_pressure':{'value':45.,'unit':'MPa'}})
        self.assertEqual(snapshot['values']['PackPressure'],45.);self.assertEqual(snapshot['samples']['PackPressure']['raw_decoded_value'],450)
        self.assertEqual(snapshot['normalized_signal_metadata']['PackPressure']['quality'],'good')
        self.assertEqual(snapshot['samples']['PackPressure']['quality'],'unknown')
        self.assertIsNone(snapshot['samples']['PackPressure']['source_timestamp'])
        self.assertIsNotNone(snapshot['normalized_signal_metadata']['PackPressure']['source_timestamp'])
        self.assertFalse(result['result']['writes_enabled']);self.assertEqual(snapshot['cycle_association_basis'],'caller_declared; not a read machine cycle counter')
        self.assertTrue(set(json.loads(self.codes.read_text()))<={1,2,3,4});self.assertIn(4,json.loads(self.codes.read_text()))
        ancestry={r['id'] for r in self.s.ledger.package(cycle['id'])['records']}
        self.assertTrue({interface['id'],session['id'],self.pressure['id'],self.source['id']}<=ancestry)

    def test_actual_nan_temperature_is_retained_as_raw_words_and_omitted_from_actuals(self):
        result,snapshot,_,_=self.acquire();cycle=self.s.ledger.get(result['result']['cycle_ids'][0])['payload']
        self.assertIsNone(snapshot['values']['MeltTemp']);self.assertEqual(snapshot['samples']['MeltTemp']['raw_registers'],[0x7FC0,0])
        detail=next(row for row in snapshot['normalized_samples'] if row['signal_key']=='MeltTemp')
        self.assertFalse(detail['numeric_actual_retained']);self.assertIn('missing_value',detail['unknown_reasons'])
        self.assertNotIn('melt_temperature',cycle['actuals']);self.assertIn('pack_pressure',cycle['actuals'])

    def test_unknown_quality_and_clock_are_not_replaced_by_read_success(self):
        result,snapshot,_,_=self.acquire(status=False,clock=False,temperature=False)
        cycle=self.s.ledger.get(result['result']['cycle_ids'][0])['payload'];self.assertEqual(cycle['actuals'],{})
        detail=snapshot['normalized_samples'][0];self.assertEqual(detail['decoded_value'],45.)
        self.assertEqual(detail['source_quality'],'unknown');self.assertIsNone(detail['source_timestamp'])
        self.assertIn('source_quality_not_good',detail['unknown_reasons']);self.assertIn('source_timestamp_unknown',detail['unknown_reasons'])

    def test_explicit_good_status_without_controller_clock_remains_unknown_actual(self):
        result,snapshot,_,_=self.acquire(status=True,clock=False,temperature=False)
        self.assertEqual(self.s.ledger.get(result['result']['cycle_ids'][0])['payload']['actuals'],{})
        detail=snapshot['normalized_samples'][0];self.assertEqual(detail['source_quality'],'good');self.assertIsNone(detail['source_timestamp'])
        self.assertIn('source_timestamp_unknown',detail['unknown_reasons']);self.assertIsNotNone(snapshot['captured_at'])

    def test_explicit_clock_without_device_quality_does_not_qualify_numeric_actual(self):
        result,snapshot,_,_=self.acquire(status=False,clock=True,temperature=False)
        self.assertEqual(self.s.ledger.get(result['result']['cycle_ids'][0])['payload']['actuals'],{})
        detail=snapshot['normalized_samples'][0];self.assertIsNotNone(detail['source_timestamp']);self.assertEqual(detail['source_quality'],'unknown')
        self.assertIn('source_quality_not_good',detail['unknown_reasons'])

    def test_actual_bad_vendor_status_masks_pressure_without_relabelling_native_quality(self):
        result,snapshot,_,_=self.acquire(settings={'status':0},temperature=False)
        self.assertEqual(self.s.ledger.get(result['result']['cycle_ids'][0])['payload']['actuals'],{})
        detail=snapshot['normalized_samples'][0];self.assertEqual(detail['vendor_status_value'],0)
        self.assertEqual(detail['source_quality'],'bad');self.assertEqual(snapshot['samples']['PackPressure']['quality'],'unknown')

    def test_actual_stale_controller_clock_does_not_become_client_read_time(self):
        result,snapshot,_,_=self.acquire(settings={'clock_offset_s':-120},temperature=False)
        self.assertEqual(self.s.ledger.get(result['result']['cycle_ids'][0])['payload']['actuals'],{})
        detail=snapshot['normalized_samples'][0];self.assertIn('stale_source_sample',detail['unknown_reasons'])
        self.assertNotEqual(detail['source_timestamp'],detail['client_read_completed_at'])

    def test_actual_future_controller_clock_is_not_clamped_to_now(self):
        result,snapshot,_,_=self.acquire(settings={'clock_offset_s':120},temperature=False)
        self.assertEqual(self.s.ledger.get(result['result']['cycle_ids'][0])['payload']['actuals'],{})
        self.assertIn('source_timestamp_future',snapshot['normalized_samples'][0]['unknown_reasons'])

    def test_duplicate_cycle_is_rejected_before_any_worker_io_or_new_record(self):
        _,_,_,session=self.acquire(temperature=False);before={r['id']:r['hash'] for r in self.s.ledger.list()}
        with patch('polyforge.gateway.subprocess.run',side_effect=AssertionError('Duplicate cycle reached worker')),self.assertRaisesRegex(ValueError,'already retained'):
            self.s.operate('read_modbus',self.read_input(session))
        self.assertEqual(before,{r['id']:r['hash'] for r in self.s.ledger.list()})

    def test_purpose_restriction_is_rejected_before_worker_io(self):
        endpoint=self.start_server();config=self.interface_input(endpoint,temperature=False);config['permitted_uses']=['display']
        interface=self.g.record('interface_capability',config);session=self.session(interface)
        with patch('polyforge.gateway.subprocess.run',side_effect=AssertionError('Restricted capture reached worker')),self.assertRaisesRegex(ValueError,'permit'):
            self.s.operate('read_modbus',self.read_input(session))
        self.assertEqual(json.loads(self.codes.read_text()),[])

    def test_no_usable_process_scalars_retain_failure_and_disconnect_without_cycle(self):
        endpoint=self.start_server();config=self.interface_input(endpoint,status=False,clock=False,temperature=False)
        config['register_allowlist']['PackPressure']['address']=5000;interface=self.g.record('interface_capability',config);session=self.session(interface)
        before=len(self.s.ledger.list('cycle'))
        with self.assertRaises(ValueError) as caught:self.s.operate('read_modbus',self.read_input(session))
        failure=self.s.ledger.get(caught.exception.result_record_id);self.assertEqual(failure['kind'],'gateway_read_failure')
        self.assertEqual(len(self.s.ledger.list('cycle')),before)
        raw=json.loads(self.s.artifacts.read(failure['payload']['artifact_id']));self.assertEqual(raw['status'],'no_usable_samples')
        current=next(r for r in self.g.state()['sessions'] if r['session_id']==session['id']);self.assertEqual(current['status'],'disconnected')

    def test_metadata_read_success_cannot_hide_that_every_process_scalar_is_invalid(self):
        endpoint=self.start_server(invalid_pressure=True);config=self.interface_input(endpoint,temperature=False)
        config['register_allowlist']['PackPressure'].update(data_type='float32',scale=1.)
        interface=self.g.record('interface_capability',config);session=self.session(interface);before=len(self.s.ledger.list('cycle'))
        with self.assertRaises(ValueError) as caught:self.s.operate('read_modbus',self.read_input(session))
        failure=self.s.ledger.get(caught.exception.result_record_id);self.assertEqual(failure['kind'],'gateway_read_failure')
        self.assertEqual(len(self.s.ledger.list('cycle')),before)

    def test_external_equipment_route_and_map_sources_are_explicit_before_io(self):
        config=self.interface_input('modbus.tcp://192.0.2.10:502',temperature=False)
        config.update(source_kind='equipment',transport_boundary='operator_managed_private_network',source_ids=[])
        with patch('polyforge.gateway.subprocess.run',side_effect=AssertionError('Registration attempted I/O')),self.assertRaisesRegex(ValueError,'source'):
            self.g.record('interface_capability',config)
        config['source_ids']=[self.source['id']];config['transport_boundary']='loopback_simulator'
        with self.assertRaisesRegex(ValueError,'network'):self.g.record('interface_capability',config)

    def test_edge_replay_preserves_original_declared_controller_clock_once(self):
        result,snapshot,interface,session=self.acquire(temperature=False);before=len(self.s.ledger.list('cycle'))
        row={'cycle_number':901,'started_at':now(),'status':'completed','PackPressure':snapshot['values']['PackPressure'],
            'signal_metadata':snapshot['normalized_signal_metadata']}
        packet={'schema':PACKET_SCHEMA,'session_id':session['id'],'interface_id':interface['id'],'interface_hash':interface['hash'],
            'captured_at':snapshot['captured_at'],'rows':[row]}
        artifact=self.s.artifacts.put(json.dumps(packet).encode(),'modbus-edge-control.json','application/json',[result['record']['id']],
            {'nature':'synthetic','capture_channel':'synthetic_generator','permitted_uses':['research']})
        retained=self.s.operate('retain_edge_packet',{'session_id':session['id'],'artifact_id':artifact['id'],'message_id':'actual-modbus-control',
            'expected_interface_hash':interface['hash']})['record']
        a=self.s.operate('replay_edge_packet',{'packet_id':retained['id']});b=self.s.operate('replay_edge_packet',{'packet_id':retained['id']})
        self.assertTrue(b['idempotent']);self.assertEqual(a['record']['id'],b['record']['id'])
        self.assertEqual(len(self.s.ledger.list('cycle')),before+1)
        cycle=self.s.ledger.get(a['result']['cycle_ids'][0])['payload'];self.assertEqual(cycle['actuals'],{'pack_pressure':{'value':45.,'unit':'MPa'}})
        self.assertEqual(a['result']['source_captured_at'],snapshot['captured_at'])
        self.assertTrue(self.s.ledger.verify_chain()['valid']);self.assertEqual(self.s.state()['physical_observations'],0)


if __name__=='__main__':unittest.main()
