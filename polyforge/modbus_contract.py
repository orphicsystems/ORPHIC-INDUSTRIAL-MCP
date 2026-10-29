"""Explicit Modbus read maps and source-backed status/clock interpretation.

Protocol read completion is not measurement quality or a controller timestamp.
Vendor status/Unix-clock registers are interpreted only when explicitly mapped.
"""
from copy import deepcopy
from datetime import datetime,timezone
import ipaddress
import math
from urllib.parse import urlsplit

FIELDS={'table','address','data_type','byte_order','word_order','scale','offset'}
WORDS={'uint16':1,'int16':1,'uint32':2,'int32':2,'float32':2,'float64':4,'bool':1}
TABLES={'holding_register','input_register','coil','discrete_input'}


def number(value,name,lo=-1.7976931348623157e308,hi=1.7976931348623157e308):
    try:
        if isinstance(value,bool) or not isinstance(value,(int,float)):raise ValueError()
        value=float(value)
        if not math.isfinite(value) or not lo<=value<=hi:raise ValueError()
    except (ValueError,OverflowError) as exc:raise ValueError(name+' requires bounded finite numeric data') from exc
    return value


def integer(value,name,lo,hi):
    if isinstance(value,bool) or not isinstance(value,int) or not lo<=value<=hi:raise ValueError(name+' requires a bounded integer')
    return value


def endpoint(value):
    if not isinstance(value,str) or len(value)>1024 or any(ord(c)<33 for c in value):raise ValueError('Modbus endpoint requires a bounded explicit URI')
    try:p=urlsplit(value);port=p.port
    except ValueError as exc:raise ValueError('Malformed Modbus endpoint') from exc
    if p.scheme!='modbus.tcp' or not p.hostname or port is None or not 1<=port<=65535 or p.path not in ('','/') or p.username is not None or p.password is not None or p.query or p.fragment or '%' in p.hostname or len(p.hostname)>253:
        raise ValueError('Modbus endpoint requires modbus.tcp host/port without credentials, path, query or fragment')
    try:local=ipaddress.ip_address(p.hostname).is_loopback
    except ValueError:local=p.hostname.lower()=='localhost'
    return p,local


def registers(value):
    if not isinstance(value,dict) or not 1<=len(value)<=64:raise ValueError('Modbus allowlist requires1–64 explicit tags')
    result={};total=0
    for key,item in value.items():
        if not isinstance(key,str) or not key.strip() or len(key)>128 or any(ord(c)<32 for c in key):raise ValueError('Modbus tag names require bounded nonblank text')
        if not isinstance(item,dict) or set(item)-FIELDS-{'invalid_raw_values'} or not FIELDS<=set(item):raise ValueError('Declare exact Modbus read/decode fields')
        p=deepcopy(item);table=p['table'];kind=p['data_type']
        if not isinstance(table,str) or table not in TABLES or not isinstance(kind,str) or kind not in WORDS:raise ValueError('Unsupported Modbus read table or scalar type')
        if (table in {'coil','discrete_input'})!=(kind=='bool'):raise ValueError('Bit tables require bool; register tables require numeric scalars')
        p['address']=integer(p['address'],'Register address',0,65535)
        if p['address']+WORDS[kind]>65536:raise ValueError('Modbus scalar exceeds the protocol address space')
        for field in ('byte_order','word_order'):
            if not isinstance(p[field],str) or p[field] not in {'big','little'}:raise ValueError('Explicit big/little byte and word order required')
        if kind=='bool' and (p['byte_order']!='big' or p['word_order']!='big'):raise ValueError('Bit mappings use explicit big/big markers')
        p['scale']=number(p['scale'],'scale',-1e9,1e9);p['offset']=number(p['offset'],'offset',-1e12,1e12)
        if p['scale']==0:raise ValueError('Zero scale cannot substitute a constant for source data')
        invalid=p.get('invalid_raw_values',[])
        if not isinstance(invalid,list) or len(invalid)>8:raise ValueError('At most8 declared invalid scalar values are supported')
        p['invalid_raw_values']=[number(v,'Invalid scalar sentinel') for v in invalid]
        if kind=='bool' and any(v not in (0,1) for v in p['invalid_raw_values']):raise ValueError('Bit sentinels are0or1')
        result[key]=p;total+=WORDS[kind]
    if total>256:raise ValueError('Modbus read map exceeds256 words/bits')
    return result


def quality_rules(value,mappings,allowlist):
    if not isinstance(value,dict) or set(value)!=set(mappings):raise ValueError('signal_quality must explicitly map every process signal, with null for unknown')
    result={};used=set(mappings)
    for key,rule in value.items():
        if rule is None:result[key]=None;continue
        if not isinstance(rule,dict) or set(rule)!={'source_key','good_values','bad_values','timestamp_key'}:raise ValueError('Quality rules require explicit status codes and optional Unix timestamp key')
        p=deepcopy(rule);status=p['source_key'];clock=p['timestamp_key']
        for name,source,kinds in [('source_key',status,{'uint16','int16','bool'}),('timestamp_key',clock,{'uint32','float64'})]:
            if source is None:continue
            if not isinstance(source,str) or source not in allowlist or source==key:raise ValueError('Status/clock metadata must reference another allowlisted register key')
            tag=allowlist[source]
            if tag['data_type'] not in kinds or tag['scale']!=1 or tag['offset']!=0:raise ValueError('Status/Unix-clock registers require their explicit unscaled scalar types')
            used.add(source)
        for field in ('good_values','bad_values'):
            values=p[field]
            if not isinstance(values,list) or len(values)>16:raise ValueError('Quality code lists require at most16 integer codes')
            p[field]=[integer(v,field,-32768,65535) for v in values]
            if len(set(values))!=len(values):raise ValueError('Quality codes must be distinct')
        if set(p['good_values'])&set(p['bad_values']):raise ValueError('Good and bad device-status codes overlap')
        if status is None and (p['good_values'] or p['bad_values']) or status is not None and not p['good_values']:raise ValueError('Known quality codes require the mapped status register; unknown status cannot have codes')
        result[key]=p
    if used!=set(allowlist):raise ValueError('Read allowlist must contain exactly process signals and their explicitly selected status/clock inputs')
    return result


def normalize(snapshot,config,signal_definitions,session):
    """Return cycle-safe values plus all decoded readings and unknown reasons."""
    if not isinstance(snapshot,dict) or snapshot.get('ok') is not True or snapshot.get('protocol')!='modbus_tcp':raise ValueError('A successful typed Modbus worker snapshot is required')
    def stamp(value):
        try:
            d=datetime.fromisoformat(value.replace('Z','+00:00'))
            if d.utcoffset() is None:raise ValueError()
            return d
        except (ValueError,AttributeError,OverflowError) as exc:raise ValueError('Modbus source/capture time requires an explicit timezone') from exc
    captured=stamp(snapshot.get('captured_at'));values=snapshot.get('values');samples=snapshot.get('samples')
    if not isinstance(values,dict) or not isinstance(samples,dict) or set(values)!=set(config['register_allowlist']) or set(samples)!=set(values):raise ValueError('Modbus output must cover the exact frozen read allowlist')
    for key,value in values.items():
        if value is not None:number(value,'Decoded Modbus scalar')
        sample=samples[key]
        if not isinstance(sample,dict) or sample.get('value')!=value:raise ValueError('Modbus sample values differ from the returned scalar map')
        if any(sample.get(k) is not None for k in ('source_timestamp','server_timestamp','status_code')):raise ValueError('Native Modbus clocks and status codes must remain unknown')
    row={};metadata={};details=[]
    for key,signal_id in config['source_mappings'].items():
        signal=signal_definitions[signal_id];sample=samples[key];rule=config['signal_quality'][key]
        if not isinstance(sample,dict) or sample.get('source_timestamp') is not None or sample.get('server_timestamp') is not None or sample.get('status_code') is not None:
            raise ValueError('Modbus protocol samples must preserve unavailable native clocks and status codes')
        value=values[key];reasons=[];quality='unknown';source_time=None;code=None
        if value is not None:value=number(value,'Decoded Modbus reading')
        if value is None:reasons.append('missing_value')
        if sample.get('transport_status')!='read_complete':quality='bad';reasons.append('transport_or_decode_failure')
        elif rule is not None and rule['source_key'] is not None:
            raw_status=rule['source_key'];status_sample=samples[raw_status]
            if isinstance(status_sample,dict) and status_sample.get('transport_status')=='read_complete':
                code=values[raw_status]
                if code in rule['good_values']:quality='good'
                elif code in rule['bad_values']:quality='bad'
        if quality!='good':reasons.append('source_quality_not_good')
        if rule is not None and rule['timestamp_key'] is not None:
            raw_clock=rule['timestamp_key'];clock_sample=samples[raw_clock];clock=values[raw_clock]
            if isinstance(clock_sample,dict) and clock_sample.get('transport_status')=='read_complete' and clock is not None:
                try:source_time=datetime.fromtimestamp(number(clock,'Controller Unix time',0,253402300799),timezone.utc).isoformat()
                except (ValueError,OverflowError,OSError):reasons.append('invalid_controller_timestamp')
        age=(captured-stamp(source_time)).total_seconds() if source_time is not None else None
        if age is None:reasons.append('source_timestamp_unknown')
        elif age<0:reasons.append('source_timestamp_future')
        elif age>session['freshness_timeout_s']:reasons.append('stale_source_sample')
        calibration=signal['calibration_status']
        if signal['semantics']=='measured' and calibration!='documented':reasons.append('measured_calibration_unverified')
        if signal['semantics'] in {'setpoint','derived'}:reasons.append('not_a_direct_or_machine_reported_actual')
        accepted=not reasons;row[key]=value if accepted else None
        metadata[key]={'source_timestamp':source_time,'server_timestamp':None,'status_code':None,'quality':quality,'calibration_status':calibration}
        details.append({'signal_key':key,'signal_id':signal_id,'parameter':signal['parameter'],'unit':signal['unit'],
            'decoded_value':value,'vendor_status_value':code,'source_quality':quality,'source_timestamp':source_time,
            'source_time_basis':'declared_controller_unix_register' if source_time is not None else 'unavailable',
            'client_read_completed_at':snapshot['captured_at'],'numeric_actual_retained':accepted,'unknown_reasons':reasons,
            'calibration_status':calibration,'snapshot_atomic':False})
    return row,metadata,details
