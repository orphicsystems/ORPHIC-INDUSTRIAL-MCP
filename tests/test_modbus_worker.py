"""Fixed Modbus decoding and actual isolated TCP reads against software servers."""
from copy import deepcopy
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import selectors
import subprocess
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]
WORKER=ROOT/'.workers/gateway/bin/python'
SOURCE=ROOT/'workers/gateway'
spec=importlib.util.spec_from_file_location('modbus_worker_contract',SOURCE/'polyforge_modbus_read.py')
modbus=importlib.util.module_from_spec(spec);spec.loader.exec_module(modbus)


def tag(table='holding_register',address=0,data_type='uint16',**changes):
    result={'table':table,'address':address,'data_type':data_type,'byte_order':'big','word_order':'big','scale':1.,'offset':0.}
    result.update(changes);return result


def request(endpoint='modbus.tcp://127.0.0.1:502',**changes):
    result={'protocol':'modbus_tcp','endpoint':endpoint,'timeout_s':2.,'device_id':1,'registers':{'pressure':tag()}}
    result.update(changes);return result


SERVER=r'''
import asyncio,json,sys
from pathlib import Path
from pymodbus.server import ModbusTcpServer
from pymodbus.datastore import ModbusServerContext,ModbusDeviceContext,ModbusSequentialDataBlock

async def main():
    log=Path(sys.argv[1]);mode=sys.argv[2];codes=[]
    values=[0]*129
    entries={0:450,1:65526,2:1,3:2,4:65535,5:65534,6:16320,7:0,
        8:16388,9:0,10:0,11:0,12:0,13:16320,14:49215,15:0,
        16:32704,17:0,18:32640,19:0,20:65535,21:0,22:32768,
        24:32751,25:65535,26:65535,27:65535}
    for address,value in entries.items():values[address+1]=value
    class Context(ModbusDeviceContext):
        async def async_getValues(self,func_code,address,count=1):
            if mode=='delay':await asyncio.sleep(.6)
            if mode=='short' and address==30:return [123]
            return self.getValues(func_code,address,count)
    ctx=Context(hr=ModbusSequentialDataBlock(0,values),ir=ModbusSequentialDataBlock(0,[0,1234]+[0]*127),
        co=ModbusSequentialDataBlock(0,[False,True,False]+[False]*126),
        di=ModbusSequentialDataBlock(0,[False,False,True]+[False]*126))
    def trace(sending,pdu):
        if not sending:
            codes.append(pdu.function_code);log.write_text(json.dumps(codes))
        return pdu
    server=ModbusTcpServer(ModbusServerContext(devices={1:ctx},single=False),address=('127.0.0.1',0),trace_pdu=trace)
    await server.serve_forever(background=True)
    print(json.dumps({'port':server.transport.sockets[0].getsockname()[1]}),flush=True)
    try:await asyncio.Event().wait()
    finally:await server.shutdown()
asyncio.run(main())
'''


class ModbusScalarTests(unittest.TestCase):
    def test_exact_request_and_read_only_table_fields_reject_commands_credentials_and_paths(self):
        for key in ['write','function_code','commands','username','password','output_path']:
            p=request();p[key]=True
            with self.subTest(key=key),self.assertRaises(ValueError):modbus.validate_request(p)
            p=request();p['registers']['pressure'][key]=True
            with self.subTest(tag_key=key),self.assertRaises(ValueError):modbus.validate_request(p)
        for value in ['write_register','read_write_register','holding','tcp']:
            p=request();p['registers']['pressure']['table']=value
            with self.assertRaises(ValueError):modbus.validate_request(p)

    def test_endpoint_requires_explicit_bounded_modbus_origin(self):
        for endpoint in ['tcp://127.0.0.1:502','modbus.tcp://user:secret@127.0.0.1:502',
            'modbus.tcp://127.0.0.1','modbus.tcp://127.0.0.1:0','modbus.tcp://127.0.0.1:70000',
            'modbus.tcp://127.0.0.1:502/write','modbus.tcp://127.0.0.1:502?method=6',
            'modbus.tcp://127.0.0.1:502#action','modbus.tcp:// host:502']:
            with self.subTest(endpoint=endpoint),self.assertRaises(ValueError):modbus.validate_request(request(endpoint))
        self.assertEqual(modbus.validate_request(request('modbus.tcp://[::1]:502'))['endpoint'],'modbus.tcp://[::1]:502')

    def test_addresses_device_id_budget_and_global_timeout_are_bounded(self):
        for field,value in [('device_id',0),('device_id',248),('device_id',True),('timeout_s',0),('timeout_s',11),('timeout_s',float('nan'))]:
            p=request();p[field]=value
            with self.assertRaises(ValueError):modbus.validate_request(p)
        for address,dtype in [(65536,'uint16'),(-1,'uint16'),(65535,'uint32'),(65533,'float64'),(True,'uint16')]:
            with self.assertRaises(ValueError):modbus.validate_request(request(registers={'x':tag(address=address,data_type=dtype)}))
        p=request(registers={str(i):tag() for i in range(65)})
        with self.assertRaises(ValueError):modbus.validate_request(p)
        normalized=modbus.validate_request(request(registers={str(i):tag(data_type='float64') for i in range(64)}))
        self.assertEqual(sum(modbus.FORMATS[v['data_type']][1] for v in normalized['registers'].values()),256)

    def test_explicit_table_and_scalar_types_do_not_mix_bits_and_words(self):
        for table,dtype in [('coil','uint16'),('discrete_input','float32'),('holding_register','bool')]:
            with self.assertRaises(ValueError):modbus.validate_request(request(registers={'x':tag(table=table,data_type=dtype)}))
        for endian in ['byte_order','word_order']:
            with self.assertRaises(ValueError):modbus.validate_request(request(registers={'x':tag(table='coil',data_type='bool',**{endian:'little'})}))

    def test_literal_endian_and_signed_oracles(self):
        cases=[(tag(data_type='uint16'),[0x1234],4660.),(tag(data_type='int16'),[0xFFF6],-10.),
            (tag(data_type='uint32'),[0x0001,0x0002],65538.),(tag(data_type='int32'),[0xFFFF,0xFFFE],-2.),
            (tag(data_type='float32'),[0x3FC0,0x0000],1.5),
            (tag(data_type='float64'),[0x4004,0,0,0],2.5),
            (tag(data_type='float32',word_order='little'),[0,0x3FC0],1.5),
            (tag(data_type='float32',byte_order='little'),[0xC03F,0],1.5),
            (tag(table='coil',data_type='bool',scale=100),[True],100.)]
        for settings,raw,expected in cases:
            normalized=modbus.validate_request(request(registers={'x':settings}))['registers']['x']
            with self.subTest(settings=settings,raw=raw):
                value,decoded,reason=modbus.decode(normalized,raw);self.assertIsNone(reason);self.assertEqual(value,expected)

    def test_scaling_and_decoded_raw_sentinel_preserve_their_distinct_meaning(self):
        settings=modbus.validate_request(request(registers={'x':tag(scale=.1,offset=2)}))['registers']['x']
        self.assertEqual(modbus.decode(settings,[450]),(47.,450,None))
        settings['invalid_raw_values']=[450]
        self.assertEqual(modbus.decode(settings,[450]),(None,450,'declared_invalid_raw_value'))

    def test_nonfinite_and_truncated_results_cannot_be_usable_numbers(self):
        settings=modbus.validate_request(request(registers={'x':tag(data_type='float32')}))['registers']['x']
        for raw in [[0x7FC0,0],[0x7F80,0],[1],[],None,[True,0],[65536,0]]:
            with self.subTest(raw=raw):
                value,decoded,reason=modbus.decode(settings,raw);self.assertIsNone(value);self.assertIsNotNone(reason)
        settings=modbus.validate_request(request(registers={'x':tag(data_type='float64',scale=1e9)}))['registers']['x']
        self.assertEqual(modbus.decode(settings,[0x7FEF,0xFFFF,0xFFFF,0xFFFF])[2],'nonfinite_scaled_value')

    def test_configuration_numbers_reject_booleans_nonfinite_overflow_and_zero_scale(self):
        for field,value in [('scale',True),('scale',0),('scale',10**400),('offset',float('inf')),
            ('offset','1'),('invalid_raw_values',[float('nan')]),('invalid_raw_values',[False])]:
            p=request();p['registers']['pressure'][field]=value
            with self.subTest(field=field,value=str(value)[:20]),self.assertRaises(ValueError):modbus.validate_request(p)


@unittest.skipUnless(WORKER.is_file(),'Optional gateway worker requires scripts/setup-gateway.sh')
class ModbusInstalledTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.server=None;self.server_stderr=None

    def tearDown(self):
        if self.server:
            self.server.terminate()
            try:self.server.wait(timeout=3)
            except subprocess.TimeoutExpired:self.server.kill();self.server.wait(timeout=3)
            self.server.stdout.close()
        if self.server_stderr:self.server_stderr.close()
        self.temp.cleanup()

    def start_server(self,mode='normal'):
        script=self.root/'server.py';script.write_text(SERVER);self.codes=self.root/'function-codes.json';self.codes.write_text('[]')
        self.server_stderr=(self.root/'server-stderr.txt').open('w+')
        self.server=subprocess.Popen([str(WORKER),'-u',str(script),str(self.codes),mode],stdout=subprocess.PIPE,stderr=self.server_stderr,text=True,cwd='/tmp')
        selector=selectors.DefaultSelector();selector.register(self.server.stdout,selectors.EVENT_READ)
        try:
            ready=selector.select(timeout=5);self.assertTrue(ready,'Software Modbus server failed to report a bound loopback port')
            row=self.server.stdout.readline();self.assertTrue(row,'Software Modbus server ended before readiness')
            port=json.loads(row)['port']
        finally:selector.close()
        return f'modbus.tcp://127.0.0.1:{port}'

    def call(self,data=None,raw=None):
        req=self.root/'request.json';res=self.root/'response.json'
        req.write_bytes(raw if raw is not None else json.dumps(data,allow_nan=False).encode())
        start=time.monotonic();done=subprocess.run([str(WORKER),'-m','polyforge_gateway_worker',str(req),str(res)],capture_output=True,timeout=15,cwd='/tmp')
        self.assertEqual(done.returncode,0,done.stderr[-1000:]);self.assertTrue(res.is_file());self.elapsed=time.monotonic()-start
        return json.loads(res.read_text())

    def test_actual_numeric_and_bit_tables_send_only_four_read_function_codes(self):
        endpoint=self.start_server();p=request(endpoint,registers={'pressure':tag(),
            'input':tag(table='input_register'), 'coil':tag(table='coil',data_type='bool'),
            'discrete':tag(table='discrete_input',address=1,data_type='bool')})
        result=self.call(p);self.assertTrue(result['ok']);self.assertEqual(result['status'],'completed')
        self.assertEqual(result['values'],{'pressure':450.,'input':1234.,'coil':1.,'discrete':1.})
        self.assertEqual(json.loads(self.codes.read_text()),[3,4,1,2]);self.assertEqual(result['function_codes_sent'],[3,4,1,2])
        self.assertFalse(result['machine_write_enabled']);self.assertFalse(result['snapshot_atomic'])

    def test_actual_mixed_width_signed_endian_and_scaling_match_literal_registers(self):
        endpoint=self.start_server();p=request(endpoint,registers={
            'scaled':tag(scale=.1,offset=2),'negative':tag(address=1,data_type='int16'),
            'u32':tag(address=2,data_type='uint32'),'i32':tag(address=4,data_type='int32'),
            'f32':tag(address=6,data_type='float32'),'f64':tag(address=8,data_type='float64'),
            'word_swapped':tag(address=12,data_type='float32',word_order='little'),
            'byte_swapped':tag(address=14,data_type='float32',byte_order='little')})
        r=self.call(p);self.assertTrue(r['ok']);self.assertEqual(r['values'],
            {'scaled':47.,'negative':-10.,'u32':65538.,'i32':-2.,'f32':1.5,'f64':2.5,'word_swapped':1.5,'byte_swapped':1.5})
        self.assertEqual(set(json.loads(self.codes.read_text())),{3})

    def test_valid_transport_does_not_invent_source_time_or_device_quality(self):
        r=self.call(request(self.start_server()));sample=r['samples']['pressure']
        self.assertEqual(sample['value'],450.);self.assertEqual(sample['quality'],'unknown');self.assertEqual(sample['transport_status'],'read_complete')
        for key in ['status_code','source_timestamp','server_timestamp']:self.assertIsNone(sample[key])
        self.assertFalse(r['native_quality_available']);self.assertEqual(r['clock_basis'],'gateway_read_completion')
        self.assertIsNotNone(sample['gateway_read_started_at']);self.assertIsNotNone(sample['gateway_read_completed_at'])

    def test_nonfinite_sentinel_and_protocol_exception_keep_other_actual_results(self):
        r=self.call(request(self.start_server(),registers={'valid':tag(),
            'nan':tag(address=16,data_type='float32'),'sentinel':tag(address=20,invalid_raw_values=[65535]),
            'outside':tag(address=1000)}))
        self.assertTrue(r['ok']);self.assertEqual(r['status'],'partial');self.assertEqual(r['values'],{'valid':450.,'nan':None,'sentinel':None,'outside':None})
        self.assertEqual(r['samples']['nan']['raw_registers'],[0x7FC0,0]);self.assertEqual(r['samples']['nan']['quality'],'bad')
        self.assertEqual(r['samples']['sentinel']['raw_decoded_value'],65535)
        self.assertEqual(r['samples']['outside']['transport_status'],'protocol_exception');self.assertEqual(r['samples']['outside']['exception_code'],2)
        self.assertEqual(json.loads(self.codes.read_text()),[3,3,3,3])

    def test_short_actual_response_is_bad_without_fabricating_a_word(self):
        r=self.call(request(self.start_server('short'),registers={'short':tag(address=30,data_type='uint32'),'valid':tag()}))
        self.assertTrue(r['ok']);self.assertIsNone(r['values']['short']);self.assertEqual(r['samples']['short']['raw_registers'],[123])
        self.assertEqual(r['samples']['short']['transport_status'],'incomplete_or_excess_scalar_response');self.assertEqual(r['values']['valid'],450.)

    def test_one_total_deadline_bounds_multiple_reads_without_retries(self):
        r=self.call(request(self.start_server('delay'),timeout_s=1,registers={'first':tag(),'second':tag(),'unread':tag()}))
        self.assertTrue(r['ok']);self.assertLess(self.elapsed,2.8);self.assertEqual(r['status'],'partial')
        self.assertEqual(r['values']['first'],450.);self.assertIsNone(r['values']['second']);self.assertIsNone(r['values']['unread'])
        self.assertEqual(r['samples']['second']['transport_status'],'read_deadline_exceeded');self.assertIsNone(r['samples']['unread']['gateway_read_started_at'])
        self.assertEqual(json.loads(self.codes.read_text()),[3,3])

    def test_wire_rejects_duplicate_nonfinite_oversize_and_write_fields_before_reads(self):
        endpoint=self.start_server()
        raws=[b'{"protocol":"modbus_tcp","protocol":"opcua"}',b'{"protocol":"modbus_tcp","timeout_s":NaN}',b' '*(65536+1)]
        p=request(endpoint);p['function_code']=6;raws.append(json.dumps(p).encode())
        for raw in raws:
            with self.subTest(raw=raw[:60]):
                r=self.call(raw=raw);self.assertFalse(r['ok']);self.assertIn(r['error_type'],['ValueError','JSONDecodeError'])
        self.assertEqual(json.loads(self.codes.read_text()),[])

    def test_installed_module_and_dependency_identity_match_the_selected_source(self):
        r=self.call(request(self.start_server()));self.assertEqual(r['pymodbus_version'],'3.11.4')
        raw=b''.join(name.encode()+b'\0'+(SOURCE/name).read_bytes() for name in ['polyforge_gateway_worker.py','polyforge_modbus_read.py'])
        self.assertEqual(r['worker_code_sha256'],hashlib.sha256(raw).hexdigest())


if __name__=='__main__':unittest.main()
