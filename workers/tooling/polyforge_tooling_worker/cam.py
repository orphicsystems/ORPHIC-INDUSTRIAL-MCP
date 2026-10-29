"""Offline metric 2.5D pocket/drill planning for the declared seating plates.

The path checker checks declared axis/tool/clamp envelopes and feature coverage.
It does not simulate cutting forces, machine dynamics or an authenticated tool
table, and never sends G-code to a machine.
"""
from base64 import b64encode
from hashlib import sha256
import json
import math

from .assembly import features, normalize_assembly
from .cad import fields, number

SCHEMA='polyforge.prismatic_cam_worker/0.1'
POST='linuxcnc_metric_absolute/0.1'
CAM_FIELDS={'postprocessor','tools','feed_mm_min','plunge_mm_min','rapid_mm_min','spindle_rpm',
    'stepdown_mm','stepover_fraction','peck_mm','safe_z_mm','breakthrough_mm','support_gap_mm',
    'travel_envelope_mm','clamps'}
TOOL_FIELDS={'diameter_mm','flute_length_mm','stickout_mm','holder_radius_mm','holder_height_mm','centre_cutting'}
MAX_MOVES=20000


def _vector(value,label):
    if not isinstance(value,list) or len(value)!=3:raise ValueError(label+' requires XYZ')
    return [number(v,label,-10000,10000) for v in value]


def _box(value,label):
    fields(value,['min','max'],label)
    result={k:_vector(value[k],label+'.'+k) for k in ('min','max')}
    if any(a>=b for a,b in zip(result['min'],result['max'])):raise ValueError(label+' has reversed or empty bounds')
    return result


def normalize_cam(data):
    fields(data,['assembly_input','component','cam'],'Prismatic CAM input')
    assembly=normalize_assembly(data['assembly_input'])
    if not isinstance(data['component'],str) or data['component'] not in {'fixed_plate','moving_plate'}:raise ValueError('CAM supports only fixed_plate or moving_plate')
    source=data['cam'];fields(source,CAM_FIELDS,'cam')
    if source['postprocessor']!=POST:raise ValueError('Only the fixed metric absolute LinuxCNC postprocessor is supported')
    result={'postprocessor':POST}
    bounds={'feed_mm_min':(1,5000),'plunge_mm_min':(1,1000),'rapid_mm_min':(1,20000),
        'spindle_rpm':(100,30000),'stepdown_mm':(.1,5),'stepover_fraction':(.1,.75),
        'peck_mm':(.1,10),'safe_z_mm':(2,100),'breakthrough_mm':(.1,2),'support_gap_mm':(1,100)}
    for key,interval in bounds.items():result[key]=number(source[key],'cam.'+key,*interval)
    if result['support_gap_mm']<=result['breakthrough_mm']+1:raise ValueError('Support gap must exceed breakthrough by1mm')
    if result['plunge_mm_min']>result['feed_mm_min']:raise ValueError('Plunge feed cannot exceed declared milling feed')
    fields(source['tools'],['pocket','guide_drill','bore_drill'],'cam.tools')
    result['tools']={}
    for role,tool in source['tools'].items():
        fields(tool,TOOL_FIELDS,'cam.tools.'+role)
        if tool['centre_cutting'] is not True:raise ValueError('The supported plunge/peck path needs explicitly centre-cutting tools')
        item={'centre_cutting':True}
        for key in TOOL_FIELDS-{'centre_cutting'}:
            item[key]=number(tool[key],role+'.'+key,.1,200)
        if item['stickout_mm']<item['flute_length_mm'] or item['holder_radius_mm']<item['diameter_mm']/2:
            raise ValueError('Tool stickout/flute and holder envelopes are inconsistent')
        result['tools'][role]=item
    plate=features(assembly)['plates'][data['component']]
    pocket=plate['pocket'];holes=plate['drilled_holes']
    if not math.isclose(result['tools']['pocket']['diameter_mm'],2*pocket['relief_radius_mm'],rel_tol=0,abs_tol=1e-9):
        raise ValueError('Pocket tool radius must equal the modelled corner-relief radius')
    if result['tools']['pocket']['flute_length_mm']<pocket['depth_mm'] or result['stepdown_mm']>result['tools']['pocket']['diameter_mm']/2:
        raise ValueError('Pocket depth/step exceeds the declared tool geometry')
    if result['tools']['pocket']['stickout_mm']<pocket['depth_mm']+2:
        raise ValueError('Pocket holder must stay at least2mm above stock at full depth')
    for role,selected in [('guide_drill',[h for h in holes if h['id'].startswith('guide_')]),
                          ('bore_drill',[h for h in holes if not h['id'].startswith('guide_')])]:
        if any(not math.isclose(h['diameter_mm'],result['tools'][role]['diameter_mm'],rel_tol=0,abs_tol=1e-9) for h in selected):
            raise ValueError('Drill diameter must match every assigned CAD bore')
        if result['tools'][role]['flute_length_mm']<plate['stock_mm'][2]+result['breakthrough_mm']:
            raise ValueError('Drill flute length must cover stock and breakthrough')
        if result['tools'][role]['stickout_mm']<plate['stock_mm'][2]+result['breakthrough_mm']+2:
            raise ValueError('Drill holder must stay at least2mm above stock at full depth')
    result['travel_envelope_mm']=_box(source['travel_envelope_mm'],'travel_envelope_mm')
    clamps=source['clamps']
    if not isinstance(clamps,list) or not 1<=len(clamps)<=8:raise ValueError('Declare one to eight fixture clamp envelopes')
    result['clamps']=[_box(item,'clamp') for item in clamps]
    if result['safe_z_mm']<=max(c['max'][2] for c in result['clamps'])+1:
        raise ValueError('Safe rapid plane must clear every declared clamp by1mm')
    return {'assembly_input':assembly,'component':data['component'],'cam':result}


def plan_prismatic_cam(data):
    data=normalize_cam(data)
    from . import identity
    cfg=data['cam'];plate=features(data['assembly_input'])['plates'][data['component']]
    pocket=plate['pocket'];safe=cfg['safe_z_mm'];radius=cfg['tools']['pocket']['diameter_mm']/2
    layers=math.ceil(pocket['depth_mm']/cfg['stepdown_mm'])
    rows=math.ceil((pocket['width_mm']-2*radius)/(2*radius*cfg['stepover_fraction']))+1
    estimated=layers*(rows*2+8)+4*layers*5+sum(5+3*math.ceil((h['depth_mm']+cfg['breakthrough_mm'])/cfg['peck_mm']) for h in plate['drilled_holes'])
    if rows<2 or layers<1 or estimated>MAX_MOVES:raise ValueError('Declared pocket/drilling path exceeds the20000-move budget')
    moves=[];current=[0.,0.,safe];tool=None;tool_number=None
    lines=['%','(POLYFORGE OFFLINE PRISMATIC RESEARCH PLAN)',
        '(SOURCE DECLARED TOOL LENGTH TABLE AND G54 SETUP REQUIRE MACHINE REVIEW)',
        'G21 G90 G17 G94 G40 G49 G80','G54']
    def fixed(v):
        value=float(f'{v:.6f}')
        return 0. if value==0 else value
    def move(kind,target,feed=None):
        nonlocal current
        target=[fixed(v) for v in target]
        if len(moves)>=MAX_MOVES:raise ValueError('CAM move budget exceeded')
        # A deliberately conservative swept axis-aligned tool/holder envelope.
        # It may reject feasible motions; it never assumes an unmodelled clamp
        # or holder is absent from a declaration.
        r=max(tool['diameter_mm']/2,tool['holder_radius_mm'])
        low=[min(current[i],target[i])-r for i in (0,1)]+[min(current[2],target[2])]
        high=[max(current[i],target[i])+r for i in (0,1)]+[max(current[2],target[2])+tool['stickout_mm']+tool['holder_height_mm']]
        envelope=cfg['travel_envelope_mm']
        if any(low[i]<envelope['min'][i]-1e-9 or high[i]>envelope['max'][i]+1e-9 for i in range(3)):
            raise ValueError('Tool/holder path exceeds the declared local travel envelope')
        for clamp in cfg['clamps']:
            if all(low[i]<=clamp['max'][i] and high[i]>=clamp['min'][i] for i in range(3)):
                raise ValueError('Conservative swept tool/holder envelope intersects a declared clamp')
        if kind=='rapid' and (target[0]!=current[0] or target[1]!=current[1]) and min(target[2],current[2])<safe:
            raise ValueError('Rapid XY motion must stay on the declared safe plane')
        distance=math.dist(current,target);speed=cfg['rapid_mm_min'] if kind=='rapid' else feed
        moves.append({'kind':kind,'tool_number':tool_number,'from_mm':current[:],'to_mm':target[:],
                      'feed_mm_min':speed,'distance_mm':distance,'ideal_duration_s':60*distance/speed})
        words=('G0' if kind=='rapid' else 'G1')+' '+' '.join(axis+f'{value:.6f}' for axis,value in zip('XYZ',target))
        if kind!='rapid':words+=' F'+f'{speed:.6f}'
        lines.append(words);current=target
    def select(role,number):
        nonlocal tool,tool_number
        if tool is not None:
            move('rapid',[current[0],current[1],safe]);lines.append('M5')
        tool=cfg['tools'][role];tool_number=number
        lines.extend([f'T{number} M6',f'G43 H{number}',f'S{cfg["spindle_rpm"]:.6f} M3'])
        move('rapid',[current[0],current[1],safe])
    def approach(x,y):
        move('rapid',[current[0],current[1],safe]);move('rapid',[x,y,safe])
    select('pocket',1)
    xmin,xmax=-pocket['length_mm']/2+radius,pocket['length_mm']/2-radius
    ymin,ymax=-pocket['width_mm']/2+radius,pocket['width_mm']/2-radius
    for layer in range(1,layers+1):
        z=-min(layer*cfg['stepdown_mm'],pocket['depth_mm'])
        approach(xmin,ymin);move('cut',[xmin,ymin,z],cfg['plunge_mm_min'])
        for row in range(rows):
            y=ymin+(ymax-ymin)*row/(rows-1)
            x=xmax if row%2==0 else xmin
            if row:move('cut',[current[0],y,z],cfg['feed_mm_min'])
            move('cut',[x,y,z],cfg['feed_mm_min'])
        # Raster endpoints alone leave scallops on the short walls. A closed
        # tool-centre contour reaches every straight wall continuously; the
        # separately modelled corner plunges clear its four residual corners.
        if current[0]!=fixed(xmin):move('cut',[xmin,ymax,z],cfg['feed_mm_min'])
        for x,y in [(xmin,ymin),(xmax,ymin),(xmax,ymax),(xmin,ymax)]:
            move('cut',[x,y,z],cfg['feed_mm_min'])
        move('rapid',[current[0],current[1],safe])
    # Four centre plunges reproduce the CAD's explicit dogbone corner reliefs.
    for x,y in pocket['corner_relief_xy_mm']:
        approach(x,y)
        for layer in range(1,layers+1):
            move('cut',[x,y,-min(layer*cfg['stepdown_mm'],pocket['depth_mm'])],cfg['plunge_mm_min'])
            if layer<layers:move('rapid',[x,y,safe])
        move('rapid',[x,y,safe])
    for role,number,holes in [('guide_drill',2,[h for h in plate['drilled_holes'] if h['id'].startswith('guide_')]),
                              ('bore_drill',3,[h for h in plate['drilled_holes'] if not h['id'].startswith('guide_')])]:
        select(role,number)
        for hole in holes:
            x,y=hole['xy_mm'];depth=hole['depth_mm']+cfg['breakthrough_mm'];pecks=math.ceil(depth/cfg['peck_mm'])
            approach(x,y)
            for peck in range(1,pecks+1):
                move('drill',[x,y,-min(peck*cfg['peck_mm'],depth)],cfg['plunge_mm_min'])
                move('rapid',[x,y,safe])
    move('rapid',[current[0],current[1],safe]);lines.extend(['M5','G49','M30','%'])
    gcode=('\n'.join(lines)+'\n').encode('ascii')
    result={**identity(),'schema':SCHEMA,'status':'prepared_for_simulation_review','input_snapshot':data,
        'postprocessor':POST,'component':data['component'],'setup':plate['setup'],
        'features':plate,'moves':moves,'move_count':len(moves),
        'bounds_mm':{'min':[min(m['to_mm'][i] for m in moves) for i in range(3)],
                     'max':[max(m['to_mm'][i] for m in moves) for i in range(3)]},
        'path_length_mm':sum(m['distance_mm'] for m in moves),
        'ideal_motion_time_s':sum(m['ideal_duration_s'] for m in moves),
        'feature_coverage':{'pocket_layers':layers,'raster_rows_per_layer':rows,'perimeter_passes':layers,'corner_reliefs':4,
                            'drilled_hole_ids':[h['id'] for h in plate['drilled_holes']]},
        'checks':{'declared_axis_tool_envelope':'within','declared_clamp_envelopes':'no_conservative_intersection',
                  'rapid_xy_clearance':'within','support_breakthrough_clearance':'within'},
        'simulation_scope':'Declared geometric envelopes and analytic feature path coverage; no material-removal dynamics.',
        'engineering_gaps':['Actual G54 setup, H tool table, tools, fixtures and controller post compatibility need binding.',
            'Feeds/speeds, cutting forces, deflection, chip evacuation, surface finish and machine dynamics are unvalidated.',
            'Ideal motion time excludes acceleration, tool changes, setup and inspection.'],
        'tool_cutting_authorized':False,'machine_write_enabled':False,'production_ready':False}
    raw=json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    if len(gcode)+len(raw)>1024*1024:raise ValueError('CAM artifacts exceed1MiB')
    result['artifacts']=[{'filename':name,'format':fmt,'media_type':media,'role':role,
        'sha256':sha256(content).hexdigest(),'semantic_sha256':sha256(content).hexdigest(),
        'size_bytes':len(content),'content_base64':b64encode(content).decode('ascii')}
        for name,fmt,media,role,content in [('plate.nc','gcode','text/plain','offline_toolpath',gcode),
            ('cam-manifest.json','json','application/json','manifest',raw)]]
    return result
