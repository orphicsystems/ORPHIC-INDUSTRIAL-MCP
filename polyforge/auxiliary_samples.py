"""Retained auxiliary status exports and bounded, advisory position diagnostics.

These are data-format adapters, not LinuxCNC/Machinekit/ROS installations or
motion interfaces. The caller owns artifact rights, exact machine binding and
the authoritative ledger. Source clocks and missing quality are never inferred.
"""
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
import math
import re

SCHEMA='polyforge.auxiliary_recording/0.1'
PARSED_SCHEMA='polyforge.auxiliary_samples/0.1'
ANALYSIS_SCHEMA='polyforge.auxiliary_health/0.1'
FORMATS=frozenset({'linuxcnc_status','machinekit_status','ros2_joint_state'})
CLOCKS=frozenset({'system_time','ros_time','unknown'})
CHANNEL_FIELDS=frozenset({'channel_id','source_name','joint_type','source_unit','unit'})
POLICY_FIELDS=frozenset({'freshness_s','max_sample_gap_s','limits'})
LIMIT_FIELDS=frozenset({'min','max','max_abs_slew_per_s'})
MAX_BYTES=1024*1024
MAX_SAMPLES=256
MAX_CHANNELS=64
STAMP=re.compile(r'(\d{4}-\d{2}-\d{2})[Tt](\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?([Zz]|[+-]\d{2}:\d{2})',re.ASCII)
IDENTIFIER=re.compile(r'[A-Za-z_][A-Za-z0-9_.:/-]{0,127}',re.ASCII)


def _object(value,fields,name):
    if not isinstance(value,dict) or set(value)!=set(fields):raise ValueError(name+' requires exactly the declared fields')
    return value


def _text(value,name):
    if not isinstance(value,str) or not IDENTIFIER.fullmatch(value):raise ValueError(name+' requires a bounded ASCII identifier')
    return value


def _number(value,name,low=-1e15,high=1e15,nullable=False):
    if value is None and nullable:return None
    try:
        if isinstance(value,bool) or not isinstance(value,(int,float)):raise ValueError()
        result=float(value)
        if not math.isfinite(result) or not low<=result<=high:raise ValueError()
    except (ValueError,OverflowError) as exc:raise ValueError(name+' must be bounded finite numeric data'+(' or null' if nullable else '')) from exc
    return result


def _canonical(value):
    try:return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)
    except (ValueError,TypeError,OverflowError,RecursionError) as exc:raise ValueError('Auxiliary data must be finite JSON') from exc


def _timestamp(value,name):
    """Exact epoch nanoseconds, retaining the source string separately."""
    if not isinstance(value,str) or not (match:=STAMP.fullmatch(value)):
        raise ValueError(name+' needs a timezone-aware ISO timestamp with at most9 fractional digits')
    date,clock,fraction,zone=match.groups()
    try:
        parsed=datetime.fromisoformat(date+'T'+clock+('+00:00' if zone in {'Z','z'} else zone))
        delta=parsed.astimezone(timezone.utc)-datetime(1970,1,1,tzinfo=timezone.utc)
    except (ValueError,OverflowError) as exc:raise ValueError(name+' has invalid calendar or timezone fields') from exc
    return ((delta.days*86400+delta.seconds)*1_000_000_000)+int((fraction or '').ljust(9,'0') or '0')


def _unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Duplicate auxiliary JSON keys are not accepted')
        result[key]=value
    return result


def _json_float(value):
    result=float(value)
    if not math.isfinite(result) or result==0 and Decimal(value)!=0:raise ValueError('Auxiliary JSON numbers must be finite and representable')
    return result


def validate_channels(channels):
    """Freeze explicit source names, joint meaning and canonical position units."""
    if not isinstance(channels,list) or not 1<=len(channels)<=MAX_CHANNELS:raise ValueError('Declare1–64 auxiliary channels')
    result=[];ids=set();names=set()
    for row in channels:
        _object(row,CHANNEL_FIELDS,'Auxiliary channel')
        key=_text(row['channel_id'],'channel_id');name=_text(row['source_name'],'source_name')
        if key in ids or name in names:raise ValueError('Auxiliary channel IDs and source names must be unique')
        ids.add(key);names.add(name);kind=row['joint_type']
        if not isinstance(kind,str) or kind not in {'prismatic','revolute','continuous'}:raise ValueError('Declare prismatic, revolute or continuous joint_type')
        allowed={'mm','m','inch'} if kind=='prismatic' else {'rad','deg'};canonical='mm' if kind=='prismatic' else 'rad'
        if not isinstance(row['source_unit'],str) or row['source_unit'] not in allowed or row['unit']!=canonical:raise ValueError('Joint source/canonical position units are incompatible')
        result.append({'channel_id':key,'source_name':name,'joint_type':kind,'source_unit':row['source_unit'],'unit':canonical})
    return result


def validate_policy(policy,channels):
    selected=validate_channels(channels);p=_object(policy,POLICY_FIELDS,'Auxiliary health policy');result={}
    for key in ('freshness_s','max_sample_gap_s'):
        result[key]=_number(p[key],key,low=1e-9,high=86400,nullable=True)
    limits=p['limits']
    if not isinstance(limits,dict) or set(limits)!={c['channel_id'] for c in selected}:raise ValueError('Freeze limits for exactly the selected channels')
    result['limits']={}
    for key,row in limits.items():
        _object(row,LIMIT_FIELDS,'Channel limits')
        result['limits'][key]={'min':_number(row['min'],'lower position limit',nullable=True),
            'max':_number(row['max'],'upper position limit',nullable=True),
            'max_abs_slew_per_s':_number(row['max_abs_slew_per_s'],'absolute source-time slew limit',low=0,nullable=True)}
        a,b=result['limits'][key]['min'],result['limits'][key]['max']
        if a is not None and b is not None and a>b:raise ValueError('Position limits are reversed')
    return result


def _numeric_map(value,name):
    if not isinstance(value,dict) or len(value)>MAX_CHANNELS:raise ValueError(name+' requires at most64 named values')
    for key,item in value.items():_text(key,name+' key');_number(item,name,nullable=True)
    return value


def _quality_map(value):
    if not isinstance(value,dict) or len(value)>MAX_CHANNELS:raise ValueError('quality requires at most64 named statuses')
    for key,item in value.items():
        _text(key,'Quality source name')
        if not isinstance(item,str) or item not in {'good','bad','unknown'}:raise ValueError('Quality is explicitly good, bad or unknown')
    return value


def _array(value,name,count):
    if not isinstance(value,list) or len(value) not in {0,count}:raise ValueError(name+' must be empty or match the name array')
    return [_number(item,name,nullable=True) for item in value]


def _parse_object(raw,format,channels):
    selected=validate_channels(channels)
    if not isinstance(format,str) or format not in FORMATS:raise ValueError('Unsupported auxiliary export format')
    _object(raw,{'schema','format','clock_domain','samples'},'Auxiliary recording')
    if raw['schema']!=SCHEMA or raw['format']!=format:raise ValueError('Recording schema/format differs from the selected adapter')
    domain=raw['clock_domain']
    if not isinstance(domain,str) or domain not in CLOCKS:raise ValueError('Declare the recording source-clock domain')
    samples=raw['samples']
    if not isinstance(samples,list) or not 1<=len(samples)<=MAX_SAMPLES:raise ValueError('Recording requires1–256 original samples')
    if format=='ros2_joint_state' and any(c['source_unit']!=('m' if c['joint_type']=='prismatic' else 'rad') for c in selected):
        raise ValueError('ROS JointState uses metres for declared prismatic joints and radians for declared angular joints')
    frames=[]
    for index,sample in enumerate(samples,1):
        fields={'captured_at','quality','message'} if format=='ros2_joint_state' else {'captured_at','source_timestamp','positions','quality'}
        _object(sample,fields,'Auxiliary sample');capture_ns=_timestamp(sample['captured_at'],'captured_at');quality=_quality_map(sample['quality'])
        if format=='ros2_joint_state':
            message=_object(sample['message'],{'header','name','position','velocity','effort'},'JointState message')
            header=_object(message['header'],{'stamp','frame_id'},'JointState header');stamp=_object(header['stamp'],{'sec','nanosec'},'JointState stamp')
            if not isinstance(header['frame_id'],str) or len(header['frame_id'])>128 or any(ord(c)<32 for c in header['frame_id']):raise ValueError('JointState frame_id must be bounded text')
            sec,nano=stamp['sec'],stamp['nanosec']
            if isinstance(sec,bool) or not isinstance(sec,int) or not -2147483648<=sec<=2147483647 or isinstance(nano,bool) or not isinstance(nano,int) or not 0<=nano<1_000_000_000:raise ValueError('JointState stamp requires int32 seconds and nanoseconds0..999999999')
            names=message['name']
            if not isinstance(names,list) or len(names)>MAX_CHANNELS:raise ValueError('JointState name requires at most64 distinct names')
            for name in names:_text(name,'JointState joint name')
            if len(names)!=len(set(names)):raise ValueError('JointState names must be unique')
            values=_array(message['position'],'JointState position',len(names))
            _array(message['velocity'],'JointState velocity',len(names));_array(message['effort'],'JointState effort',len(names))
            positions=dict(zip(names,values)) if values else {};source_ns=sec*1_000_000_000+nano
            source_stamp=deepcopy(stamp)
        else:
            positions=_numeric_map(sample['positions'],'positions');source_stamp=sample['source_timestamp']
            source_ns=None if source_stamp is None else _timestamp(source_stamp,'source_timestamp')
        normalized={}
        for channel in selected:
            key=channel['channel_id'];name=channel['source_name'];raw_value=positions.get(name)
            raw_value=None if raw_value is None else _number(raw_value,'Position')
            factor={'mm':1.,'m':1000.,'inch':25.4,'rad':1.,'deg':math.pi/180}[channel['source_unit']]
            converted=None if raw_value is None else _number(raw_value*factor,'Converted position',low=-1e18,high=1e18)
            q=quality.get(name,'unknown');reasons=[]
            if name not in quality or q=='unknown':reasons.append('unknown_quality')
            elif q=='bad':reasons.append('bad_quality')
            if converted is None:reasons.append('missing_value')
            normalized[key]={'source_name':name,'joint_type':channel['joint_type'],'raw_value':raw_value,
                'source_unit':channel['source_unit'],'reported_value':converted,'value':converted if q=='good' else None,
                'unit':channel['unit'],'quality':q,'reasons':reasons}
        frames.append({'sample_index':index,'captured_at':sample['captured_at'],'capture_time_ns':capture_ns,
            'source_timestamp':source_stamp,'source_time_ns':source_ns,'channels':normalized,
            'unmapped_source_names':sorted(set(positions)-{c['source_name'] for c in selected}),'raw_sample':deepcopy(sample)})
    return {'schema':PARSED_SCHEMA,'format':format,'clock_domain':domain,'channels':selected,
        'recording_sha256':sha256(_canonical(raw).encode()).hexdigest(),'raw_recording':deepcopy(raw),'frames':frames,
        'sample_count':len(frames),'controller_runtime_bound':False,'source_authenticity_established':False,
        'machine_write_enabled':False,'physical_execution_authorized':False}


def parse_recording(content,format,channels):
    """Parse original JSON without reordering samples or inventing source clocks."""
    if isinstance(content,str):
        try:content=content.encode('utf-8')
        except UnicodeError as exc:raise ValueError('Auxiliary recording must be UTF-8') from exc
    if not isinstance(content,bytes) or not content or len(content)>MAX_BYTES:raise ValueError('Auxiliary recording requires1byte–1MiB UTF-8 JSON')
    try:
        raw=json.loads(content.decode('utf-8'),object_pairs_hook=_unique,parse_float=_json_float,
            parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite JSON')))
    except (ValueError,UnicodeError,RecursionError) as exc:raise ValueError('Invalid finite, duplicate-free auxiliary JSON') from exc
    return _parse_object(raw,format,channels)


def analyze_recording(recording,policy,as_of):
    """Return source-clock/quality checks and simple position-window statistics.

    Statistics use known good samples only. Slew uses adjacent original samples
    with a positive source-time interval inside the declared gap bound. A breach
    remains visible beside other unknowns; no predictive-maintenance claim or
    control action follows from any result.
    """
    if not isinstance(recording,dict):raise ValueError('A parsed auxiliary recording is required')
    try:replay=_parse_object(recording['raw_recording'],recording['format'],recording['channels'])
    except KeyError as exc:raise ValueError('A complete parsed auxiliary recording is required') from exc
    if _canonical(recording)!=_canonical(replay):raise ValueError('Normalized auxiliary values differ from their original recording')
    selected=recording['channels'];policy=validate_policy(policy,selected);now_ns=_timestamp(as_of,'as_of');frames=recording['frames'];domain=recording['clock_domain']
    checks=[]
    def check(code,status,channel=None,sample=None,**values):
        row={'code':code,'status':status}
        if channel is not None:row['channel_id']=channel
        if sample is not None:row['sample_index']=sample
        row.update(values);checks.append(row)
    fresh=policy['freshness_s'];gap_limit=policy['max_sample_gap_s'];gap_ok={};ages=[]
    if fresh is None:check('unknown_freshness_limit','unresolved')
    if gap_limit is None:check('unknown_gap_limit','unresolved')
    for index,frame in enumerate(frames):
        number=frame['sample_index'];capture=frame['capture_time_ns'];source=frame['source_time_ns'];receive_age=(now_ns-capture)/1e9
        ages.append({'sample_index':number,'receive_age_s':receive_age,'source_age_s':None})
        if receive_age<0:check('future_capture_timestamp','unresolved',sample=number,value_s=receive_age)
        else:check('capture_timestamp','within',sample=number,receive_age_s=receive_age)
        if index and capture<frames[index-1]['capture_time_ns']:check('out_of_order_capture','unresolved',sample=number)
        if source is None:check('missing_source_timestamp','unresolved',sample=number)
        elif domain!='system_time':check('source_clock_not_wall_time' if domain=='ros_time' else 'unknown_source_clock','unresolved',sample=number,clock_domain=domain)
        else:
            age=(now_ns-source)/1e9;ages[-1]['source_age_s']=age
            if age<0:check('future_source_timestamp','unresolved',sample=number,value_s=age)
            elif fresh is None:pass
            elif age>fresh:check('stale_source_sample','unresolved',sample=number,value_s=age,limit_s=fresh)
            else:check('source_freshness','within',sample=number,value_s=age,limit_s=fresh)
            if source>capture:check('source_after_capture','unresolved',sample=number)
        if index:
            previous=frames[index-1]['source_time_ns'];delta=None if source is None or previous is None else (source-previous)/1e9
            valid=False
            if delta is None:check('missing_source_interval','unresolved',sample=number)
            elif delta==0:check('duplicate_source_timestamp','unresolved',sample=number)
            elif delta<0:check('out_of_order_source','unresolved',sample=number)
            elif gap_limit is None:pass
            elif delta>gap_limit:check('sample_gap_exceeded','unresolved',sample=number,value_s=delta,limit_s=gap_limit)
            else:valid=True;check('source_interval','within',sample=number,value_s=delta,limit_s=gap_limit)
            gap_ok[index]=valid
    metrics={}
    for channel in selected:
        key=channel['channel_id'];limits=policy['limits'][key];eligible=[];slews=[]
        for index,frame in enumerate(frames):
            sample=frame['channels'][key];value=sample['value'];number=frame['sample_index']
            for reason in sample['reasons']:check(reason,'unresolved',key,number)
            if value is not None:
                eligible.append(value)
                if limits['min'] is not None:check('lower_limit_breach' if value<limits['min'] else 'lower_position_limit','breach' if value<limits['min'] else 'within',key,number,value=value,limit=limits['min'],unit=channel['unit'])
                if limits['max'] is not None:check('upper_limit_breach' if value>limits['max'] else 'upper_position_limit','breach' if value>limits['max'] else 'within',key,number,value=value,limit=limits['max'],unit=channel['unit'])
            if index and gap_ok.get(index):
                previous=frames[index-1]['channels'][key]['value']
                if previous is not None and value is not None:
                    delta=(frame['source_time_ns']-frames[index-1]['source_time_ns'])/1e9
                    slew=abs(value-previous)/delta
                    if not math.isfinite(slew):raise ValueError('Derived auxiliary slew is not finite')
                    slews.append({'sample_index':number,'value':slew,'source_interval_s':delta})
        for field,code in [('min','unknown_lower_limit'),('max','unknown_upper_limit'),('max_abs_slew_per_s','unknown_slew_limit')]:
            if limits[field] is None:check(code,'unresolved',key)
        if not eligible:check('no_eligible_samples','unresolved',key)
        if not slews:check('insufficient_slew_samples','unresolved',key)
        elif limits['max_abs_slew_per_s'] is not None:
            for row in slews:
                bad=row['value']>limits['max_abs_slew_per_s']
                check('slew_limit_breach' if bad else 'source_time_slew_limit','breach' if bad else 'within',key,row['sample_index'],value=row['value'],limit=limits['max_abs_slew_per_s'],unit=channel['unit']+'/source_s')
        metrics[key]={'unit':channel['unit'],'sample_count':len(frames),'eligible_quality_count':len(eligible),
            'excluded_count':len(frames)-len(eligible),'mean':math.fsum(eligible)/len(eligible) if eligible else None,
            'rms':math.hypot(*eligible)/math.sqrt(len(eligible)) if eligible else None,
            'min':min(eligible) if eligible else None,'max':max(eligible) if eligible else None,
            'max_abs_slew_per_s':max(row['value'] for row in slews) if slews else None,
            'slew_unit':channel['unit']+'/source_s','slew_time_basis':'declared_source_clock_relative',
            'slew_intervals':slews}
    statuses={row['status'] for row in checks};status='threshold_breach' if 'breach' in statuses else 'unresolved' if 'unresolved' in statuses else 'within_declared_limits'
    return {'schema':ANALYSIS_SCHEMA,'status':status,'format':recording['format'],'clock_domain':domain,'as_of':as_of,
        'recording_sha256':recording['recording_sha256'],'policy':policy,'channels':metrics,'sample_times':ages,
        'checks':checks,'reasons':sorted({row['code'] for row in checks if row['status']!='within'}),
        'predictive_maintenance_established':False,'controller_runtime_bound':False,'source_authenticity_established':False,
        'machine_write_enabled':False,'physical_execution_authorized':False,'production_authorized':False,
        'limitations':['Statistics describe retained, explicitly good position samples, not machine health or remaining life.',
            'Source clocks/quality, controller versions and joint types are exporter declarations, not authenticated equipment evidence.',
            'No sorting, gap interpolation, stale-to-fresh relabeling, motion command, collision check or process release is performed.']}
