"""Explicit, bounded open-box tooling dimensions; all lengths are millimetres."""
from copy import deepcopy
import math

PART_FIELDS={'length_mm','width_mm','height_mm','wall_mm','floor_mm','draft_deg'}
STOCK_FIELDS={'length_mm','width_mm','cavity_backing_mm','core_backing_mm','material'}
REVIEW_FIELDS={'mould_assembly_mm','required_opening_mm','runner_projected_area_mm2','runner_volume_cm3','cavity_pressure_MPa','clamp_safety_factor'}
PRESS_FIELDS={'platen_mm','tie_bar_mode','tie_bar_clearance_mm','mould_height_mm','opening_stroke_mm'}
CNC_FIELDS={'travel_mm','max_stock_mm','supported_stock_materials'}


def obj(value,name,fields=None):
    if not isinstance(value,dict) or fields is not None and set(value)!=fields:raise ValueError(name+' requires its exact declared fields')
    return value


def number(value,name,lo=0.,hi=1e9,nullable=False):
    if value is None and nullable:return None
    try:
        if isinstance(value,bool) or not isinstance(value,(int,float)):raise ValueError()
        value=float(value)
        if not math.isfinite(value) or not lo<=value<=hi:raise ValueError()
    except (ValueError,OverflowError) as exc:raise ValueError(name+' must be finite and within its declared domain'+(', or null' if nullable else '')) from exc
    return value


def axis(value,name,n=3,lo=0.,hi=1e6,nullable=True):
    if not isinstance(value,list) or len(value)!=n:raise ValueError(name+' requires an explicit '+str(n)+'-axis array')
    return [number(v,name,lo,hi,nullable) for v in value]


def validate_cad(value):
    result=deepcopy(obj(value,'cad_input',{'part','shrinkage_fraction','stock','mesh'}))
    p=obj(result['part'],'part',PART_FIELDS);st=obj(result['stock'],'stock',STOCK_FIELDS)
    for key in ('length_mm','width_mm','height_mm'):p[key]=number(p[key],key,1,300)
    for key in ('wall_mm','floor_mm'):p[key]=number(p[key],key,.5,100)
    p['draft_deg']=number(p['draft_deg'],'draft_deg',0,5)
    if p['floor_mm']>=p['height_mm']:raise ValueError('Floor must leave an open housing interior')
    tangent=math.tan(math.radians(p['draft_deg']))
    for name in ('length_mm','width_mm'):
        if p[name]-2*p['height_mm']*tangent<1 or p[name]-2*p['wall_mm']-2*(p['height_mm']-p['floor_mm'])*tangent<1:
            raise ValueError('Wall and draft leave no positive housing interior')
    result['shrinkage_fraction']=axis(result['shrinkage_fraction'],'shrinkage_fraction',lo=0,hi=.1)
    for key in ('length_mm','width_mm'):st[key]=number(st[key],key,1,500)
    for key in ('cavity_backing_mm','core_backing_mm'):st[key]=number(st[key],key,5,100)
    if not isinstance(st['material'],str) or st['material'] not in {'aluminium','soft_steel'}:raise ValueError('Declared insert stock must be aluminium or soft_steel')
    mesh=obj(result['mesh'],'mesh',{'linear_tolerance_mm','angular_tolerance_rad'})
    mesh['linear_tolerance_mm']=number(mesh['linear_tolerance_mm'],'linear_tolerance_mm',.01,.5)
    mesh['angular_tolerance_rad']=number(mesh['angular_tolerance_rad'],'angular_tolerance_rad',.05,.5)
    s=result['shrinkage_fraction']
    if all(v is not None for v in s):
        if st['length_mm']<p['length_mm']/(1-s[0])+10 or st['width_mm']<p['width_mm']/(1-s[1])+10:
            raise ValueError('Insert stock requires at least5mm metal on every cavity side')
        if p['height_mm']/(1-s[2])+st['cavity_backing_mm']+st['core_backing_mm']>500:raise ValueError('Assembled insert height exceeds500mm')
    return result


def geometry_expectations(cad):
    c=validate_cad(cad);p=c['part'];s=c['shrinkage_fraction'];st=c['stock']
    if any(v is None for v in s):return None
    sx,sy,sz=[1/(1-v) for v in s];L=p['length_mm'];W=p['width_mm'];H=p['height_mm'];t=p['floor_mm'];w=p['wall_mm']
    d=math.tan(math.radians(p['draft_deg']))
    def loft(a,b,h):
        bottom_a=a-2*h*d;bottom_b=b-2*h*d;da=a-bottom_a;db=b-bottom_b
        return h*(bottom_a*bottom_b+(bottom_a*db+bottom_b*da)/2+da*db/3)
    outer=loft(L,W,H);inner=loft(L-2*w,W-2*w,H-t);volume=outer-inner
    return {'nominal_part_volume_mm3':volume,'compensated_part_volume_mm3':volume*sx*sy*sz,
        'projected_area_mm2':L*W*sx*sy,
        'expected_solid_volumes_mm3':{'part':volume,
            'cavity':st['length_mm']*st['width_mm']*(H*sz+st['cavity_backing_mm'])-outer*sx*sy*sz,
            'core':st['length_mm']*st['width_mm']*st['core_backing_mm']+inner*sx*sy*sz},
        'feature_nominals_mm':{
            'part_length_top_mm':L,'part_width_top_mm':W,'part_height_mm':H,'part_wall_top_x_mm':w,'part_wall_top_y_mm':w,'part_floor_mm':t,
            'cavity_length_top_mm':L*sx,'cavity_width_top_mm':W*sy,'cavity_depth_mm':H*sz,
            'cavity_insert_length_mm':st['length_mm'],'cavity_insert_width_mm':st['width_mm'],'cavity_insert_height_mm':H*sz+st['cavity_backing_mm'],
            'core_length_top_mm':(L-2*w)*sx,'core_width_top_mm':(W-2*w)*sy,'core_projection_mm':(H-t)*sz,
            'core_insert_length_mm':st['length_mm'],'core_insert_width_mm':st['width_mm'],'core_insert_height_mm':(H-t)*sz+st['core_backing_mm'],
            'tool_wall_top_x_mm':w*sx,'tool_wall_top_y_mm':w*sy,'tool_floor_mm':t*sz,
            'assembled_insert_height_mm':H*sz+st['cavity_backing_mm']+st['core_backing_mm']}}


def validate_review(value):
    result=deepcopy(obj(value,'review_inputs',REVIEW_FIELDS))
    result['mould_assembly_mm']=axis(result['mould_assembly_mm'],'mould_assembly_mm',lo=1,hi=5000)
    for key in REVIEW_FIELDS-{'mould_assembly_mm'}:
        lo,hi=(1,5) if key=='clamp_safety_factor' else (0,10000) if key=='cavity_pressure_MPa' else (0,1e6)
        result[key]=number(result[key],key,lo,hi,True)
    return result


def validate_cell(press,cnc):
    p=deepcopy(obj(press,'press_limits',PRESS_FIELDS));c=deepcopy(obj(cnc,'cnc_limits',CNC_FIELDS))
    p['platen_mm']=axis(p['platen_mm'],'platen_mm',2,1,10000)
    if not isinstance(p['tie_bar_mode'],str) or p['tie_bar_mode'] not in {'tie_bar_less','clearance_required','unknown'}:raise ValueError('Explicit tie-bar mode required')
    p['tie_bar_clearance_mm']=axis(p['tie_bar_clearance_mm'],'tie_bar_clearance_mm',2,1,10000)
    p['mould_height_mm']=axis(p['mould_height_mm'],'mould_height_mm',2,1,10000)
    a,b=p['mould_height_mm']
    if a is not None and b is not None and a>b:raise ValueError('Mould-height range is reversed')
    if p['tie_bar_mode']=='tie_bar_less' and any(v is not None for v in p['tie_bar_clearance_mm']):raise ValueError('Tie-bar-less declarations use null clearance axes explicitly')
    p['opening_stroke_mm']=number(p['opening_stroke_mm'],'opening_stroke_mm',1,10000,True)
    for key in ('travel_mm','max_stock_mm'):c[key]=axis(c[key],key,lo=1,hi=10000)
    m=c['supported_stock_materials']
    if not isinstance(m,list) or any(not isinstance(x,str) or x not in {'aluminium','soft_steel'} for x in m) or len(m)!=len(set(m)):raise ValueError('CNC stock materials require distinct supported declarations')
    return p,c
