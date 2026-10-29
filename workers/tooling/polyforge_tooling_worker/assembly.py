"""Fixed two-plate housing mould concept with explicit, inspectable features.

The model adds seating pockets, guide/ejector bores and pins, a direct sprue/pin
gate and straight cooling bores to the existing open-box insert construction.
It does not determine venting, cooling duty, tool strength, ejection forces,
mounting, seals, fits or a production release.
"""
from base64 import b64encode
from hashlib import sha256
import json
import math
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from .cad import (_housing, _metrics, _mesh_metrics, fields, normalize, number,
                  MAX_ARTIFACT_BYTES)

SCHEMA = 'polyforge.mould_assembly_worker/0.1'
ASSEMBLY_FIELDS = {
    'plate_length_mm', 'plate_width_mm', 'fixed_plate_mm', 'moving_plate_mm',
    'seat_depth_mm', 'seat_clearance_mm', 'seat_relief_radius_mm',
    'guide_diameter_mm', 'guide_clearance_mm', 'guide_edge_mm',
    'cooling_diameter_mm', 'cooling_offset_y_mm', 'sprue_diameter_mm',
    'gate_diameter_mm', 'gate_land_mm', 'ejector_diameter_mm',
    'ejector_clearance_mm', 'ejector_xy_mm',
}


def normalize_assembly(data):
    fields(data, ['cad_input', 'assembly'], 'Mould assembly input')
    cad = normalize(data['cad_input'])
    fields(data['assembly'], ASSEMBLY_FIELDS, 'assembly')
    bounds = {
        'plate_length_mm': (20, 600), 'plate_width_mm': (20, 600),
        'fixed_plate_mm': (10, 100), 'moving_plate_mm': (10, 100),
        'seat_depth_mm': (.5, 10), 'seat_clearance_mm': (.05, 1),
        'seat_relief_radius_mm': (1, 6), 'guide_diameter_mm': (4, 16),
        'guide_clearance_mm': (.02, .5), 'guide_edge_mm': (8, 60),
        'cooling_diameter_mm': (2, 8), 'cooling_offset_y_mm': (5, 200),
        'sprue_diameter_mm': (2, 10), 'gate_diameter_mm': (.5, 3),
        'gate_land_mm': (.5, 3), 'ejector_diameter_mm': (1, 6),
        'ejector_clearance_mm': (.01, .2),
    }
    a = {k: number(data['assembly'][k], 'assembly.' + k, *v) for k, v in bounds.items()}
    points = data['assembly']['ejector_xy_mm']
    if not isinstance(points, list) or not 1 <= len(points) <= 4:
        raise ValueError('Declare one to four ejector centres')
    a['ejector_xy_mm'] = []
    for point in points:
        if not isinstance(point, list) or len(point) != 2:
            raise ValueError('Ejector centres require XY pairs in millimetres')
        a['ejector_xy_mm'].append([number(v, 'ejector centre', -250, 250) for v in point])
    if len({tuple(v) for v in a['ejector_xy_mm']}) != len(points):
        raise ValueError('Ejector centres must be distinct')
    p, stock = cad['part'], cad['stock']
    fx, fy, fz = [1 / (1 - s) for s in cad['shrinkage_fraction']]
    lx, ly, cb, kb = [stock[k] for k in ('length_mm', 'width_mm', 'cavity_backing_mm', 'core_backing_mm')]
    depth, relief, clearance = [a[k] for k in ('seat_depth_mm', 'seat_relief_radius_mm', 'seat_clearance_mm')]
    if depth > min(cb, kb) - 3:
        raise ValueError('Seat depth must retain at least3mm insert backing above its seat')
    pocket = [lx + 2 * clearance, ly + 2 * clearance]
    if a['plate_length_mm'] < pocket[0] + 2 * relief + 10 or a['plate_width_mm'] < pocket[1] + 2 * relief + 10:
        raise ValueError('Plates need at least5mm edge metal beyond pocket reliefs')
    guide_xy = [a['plate_length_mm'] / 2 - a['guide_edge_mm'],
                a['plate_width_mm'] / 2 - a['guide_edge_mm']]
    gr = a['guide_diameter_mm'] / 2 + a['guide_clearance_mm']
    if any(g - gr < extent / 2 + relief + 2 for g, extent in zip(guide_xy, pocket)):
        raise ValueError('Guide bores must clear the complete seating pocket and reliefs')
    if a['guide_edge_mm'] < gr + 3:
        raise ValueError('Guide bores require at least3mm edge metal')
    cr = a['cooling_diameter_mm'] / 2
    cy = a['cooling_offset_y_mm']
    if min(cb, kb) / 2 < cr + 2 or not p['width_mm'] * fy / 2 + cr + 2 <= cy <= ly / 2 - cr - 2:
        raise ValueError('Cooling bores must retain2mm backing and side metal outside the cavity')
    if a['gate_diameter_mm'] >= a['sprue_diameter_mm'] or a['gate_land_mm'] >= cb - 2:
        raise ValueError('Pin gate must be smaller than the sprue and shorter than the cavity backing')
    pinr = a['ejector_diameter_mm'] / 2 + a['ejector_clearance_mm']
    slope = math.tan(math.radians(p['draft_deg']))
    inner = [((p['length_mm'] - 2 * p['wall_mm']) - 2 * (p['height_mm'] - p['floor_mm']) * slope) * fx,
             ((p['width_mm'] - 2 * p['wall_mm']) - 2 * (p['height_mm'] - p['floor_mm']) * slope) * fy]
    for i, point in enumerate(a['ejector_xy_mm']):
        if any(abs(v) + pinr + 2 >= limit / 2 for v, limit in zip(point, inner)):
            raise ValueError('Ejectors require2mm metal within the inner-bottom footprint')
        if any(math.dist(point, other) < 2 * pinr + 2 for other in a['ejector_xy_mm'][:i]):
            raise ValueError('Ejector bores must not intersect')
        if abs(abs(point[1]) - cy) <= pinr + cr + 2:
            raise ValueError('Ejector and cooling bores require2mm separation')
    return {'cad_input': cad, 'assembly': a}


def features(data):
    """Declared physical coordinates and independent prismatic feature accounting."""
    data = normalize_assembly(data)
    cad, a = data['cad_input'], data['assembly']
    s, p = cad['stock'], cad['part']
    fz = 1 / (1 - cad['shrinkage_fraction'][2])
    h, floor = p['height_mm'] * fz, p['floor_mm'] * fz
    cb, kb, fp, mp = (s['cavity_backing_mm'], s['core_backing_mm'], a['fixed_plate_mm'], a['moving_plate_mm'])
    d, relief = a['seat_depth_mm'], a['seat_relief_radius_mm']
    length, width = s['length_mm'] + 2 * a['seat_clearance_mm'], s['width_mm'] + 2 * a['seat_clearance_mm']
    gx, gy = a['plate_length_mm']/2 - a['guide_edge_mm'], a['plate_width_mm']/2 - a['guide_edge_mm']
    guides = [[sx*gx, sy*gy] for sx in (-1, 1) for sy in (-1, 1)]
    guide_d = a['guide_diameter_mm'] + 2*a['guide_clearance_mm']
    ejector_d = a['ejector_diameter_mm'] + 2*a['ejector_clearance_mm']
    pocket = {'length_mm': length, 'width_mm': width, 'depth_mm': d, 'relief_radius_mm': relief,
              'corner_relief_xy_mm': [[sx*length/2, sy*width/2] for sx in (-1,1) for sy in (-1,1)]}
    plates = {}
    for name, thickness, points, bore_d in (
            ('fixed_plate', fp+d, [[0.,0.]], a['sprue_diameter_mm']),
            ('moving_plate', mp+d, [[x,-y] for x,y in a['ejector_xy_mm']], ejector_d)):
        holes = [{'id': f'guide_{i}', 'xy_mm': point[:], 'diameter_mm': guide_d, 'depth_mm': thickness}
                 for i,point in enumerate(guides)]
        holes += [{'id': ('sprue' if name=='fixed_plate' else 'ejector_'+str(i)), 'xy_mm': point[:],
                   'diameter_mm': bore_d, 'depth_mm': thickness} for i,point in enumerate(points)]
        base = a['plate_length_mm']*a['plate_width_mm']*thickness
        pocket_volume = (length*width+3*math.pi*relief**2)*d
        # Guide holes are outside the pocket; central sprue/ejector bores cross
        # pocket air before reaching the remaining plate thickness.
        expected_volume = base-pocket_volume-4*math.pi*(guide_d/2)**2*thickness-len(points)*math.pi*(bore_d/2)**2*(thickness-d)
        plates[name] = {'stock_mm': [a['plate_length_mm'],a['plate_width_mm'],thickness],
            'pocket': pocket, 'drilled_holes': holes, 'expected_volume_mm3': expected_volume,
            'setup': {'origin': 'seating_face_centre', 'length_unit': 'mm', 'stock_top_z_mm': 0.,
                      'component_to_setup': 'X=x,Y=y,Z=z-fixed_plate_seat_face' if name=='fixed_plate'
                          else 'X=x,Y=-y,Z=moving_plate_seat_face-z'}}
    return {'parting_plane_z_mm': h, 'floor_z_mm': floor,
        'assembly_bounds_mm': {'min': [-a['plate_length_mm']/2,-a['plate_width_mm']/2,-cb-fp],
                               'max': [a['plate_length_mm']/2,a['plate_width_mm']/2,h+kb+mp]},
        'plates': plates, 'guide_centres_xy_mm': guides,
        'ejector_centres_xy_mm': a['ejector_xy_mm'],
        'gate': {'type':'direct_centre_floor_pin_gate','diameter_mm':a['gate_diameter_mm'],
                 'land_mm':a['gate_land_mm'],'sprue_diameter_mm':a['sprue_diameter_mm']},
        'cooling': {'type':'two_straight_bores_per_insert','diameter_mm':a['cooling_diameter_mm'],
                    'y_mm':[-a['cooling_offset_y_mm'],a['cooling_offset_y_mm']],
                    'cavity_z_mm':-cb/2,'core_z_mm':h+kb/2},
        'seat_depth_mm': d, 'guide_pin_count':4, 'ejector_pin_count':len(a['ejector_xy_mm'])}


def semantic_bytes(raw, fmt):
    if fmt == 'step':
        # Only the exporter wall-clock timestamp may differ on recomputation.
        # The schema, remaining header and complete entity section stay bound.
        if not raw.startswith(b'ISO-10303-21;') or b'DATA;' not in raw or b'END-ISO-10303-21;' not in raw:
            raise ValueError('STEP entity section is missing')
        pattern=rb"(FILE_NAME\s*\(\s*'[^']*'\s*,\s*)'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d'"
        normalized,count=re.subn(pattern,lambda m:m.group(1)+b"'<EXPORT_TIMESTAMP>'",raw,count=1)
        if count!=1:raise ValueError('Expected fixed STEP exporter timestamp is missing')
        return normalized
    return raw


def generate_mould_assembly(data):
    data = normalize_assembly(data)
    import cadquery as cq
    from . import identity
    cad, a = data['cad_input'], data['assembly']
    p,s,mesh = cad['part'],cad['stock'],cad['mesh']
    factor = [1/(1-v) for v in cad['shrinkage_fraction']]
    outer,inner,polymer = _housing(cq,p,factor)
    h = p['height_mm']*factor[2]; floor = p['floor_mm']*factor[2]
    lx,ly,cb,kb = [s[k] for k in ('length_mm','width_mm','cavity_backing_mm','core_backing_mm')]
    fp,mp,seat = a['fixed_plate_mm'],a['moving_plate_mm'],a['seat_depth_mm']
    def box(x,y,z,z0):return cq.Workplane('XY').box(x,y,z).translate((0,0,z0+z/2)).val()
    def cylinder(r,z0,z1,x=0.,y=0.):return cq.Solid.makeCylinder(r,z1-z0,cq.Vector(x,y,z0),cq.Vector(0,0,1))
    cavity = box(lx,ly,h+cb,-cb).cut(outer).clean()
    core = box(lx,ly,kb,h).fuse(inner).clean()
    fixed = box(a['plate_length_mm'],a['plate_width_mm'],fp+seat,-cb-fp)
    moving = box(a['plate_length_mm'],a['plate_width_mm'],mp+seat,h+kb-seat)
    expected = features(data)
    pocket = expected['plates']['fixed_plate']['pocket']
    for which,z0,z1 in [('fixed',-cb,-cb+seat),('moving',h+kb-seat,h+kb)]:
        cut = box(pocket['length_mm'],pocket['width_mm'],z1-z0,z0)
        for x,y in pocket['corner_relief_xy_mm']:
            cut = cut.fuse(cylinder(pocket['relief_radius_mm'],z0,z1,x,y))
        if which=='fixed':fixed=fixed.cut(cut).clean()
        else:moving=moving.cut(cut).clean()
    guide_pins=[]
    for x,y in expected['guide_centres_xy_mm']:
        bore=cylinder(a['guide_diameter_mm']/2+a['guide_clearance_mm'],-cb-fp,h+kb+mp,x,y)
        fixed=fixed.cut(bore).clean();moving=moving.cut(bore).clean()
        guide_pins.append(cylinder(a['guide_diameter_mm']/2,-cb-fp,h+kb+mp,x,y))
    sprue = cylinder(a['sprue_diameter_mm']/2,-cb-fp,-a['gate_land_mm'])
    gate = cylinder(a['gate_diameter_mm']/2,-a['gate_land_mm'],0.)
    fixed=fixed.cut(sprue).clean();cavity=cavity.cut(sprue).cut(gate).clean()
    for y in expected['cooling']['y_mm']:
        for name,z in [('cavity',-cb/2),('core',h+kb/2)]:
            bore=cq.Solid.makeCylinder(a['cooling_diameter_mm']/2,lx,cq.Vector(-lx/2,y,z),cq.Vector(1,0,0))
            if name=='cavity':cavity=cavity.cut(bore).clean()
            else:core=core.cut(bore).clean()
    ejector_pins=[]
    for x,y in a['ejector_xy_mm']:
        bore=cylinder(a['ejector_diameter_mm']/2+a['ejector_clearance_mm'],floor,h+kb+mp,x,y)
        core=core.cut(bore).clean();moving=moving.cut(bore).clean()
        ejector_pins.append(cylinder(a['ejector_diameter_mm']/2,floor,h+kb+mp,x,y))
    shapes={'fixed_plate':fixed,'moving_plate':moving,'cavity':cavity,'core':core}
    all_shapes=list(shapes.values())+guide_pins+ejector_pins
    metrics={name:_metrics(shape,'declared_mould_assembly') for name,shape in shapes.items()}
    for name in ('fixed_plate','moving_plate'):
        wanted=expected['plates'][name]['expected_volume_mm3']
        if not math.isclose(metrics[name]['volume_mm3'],wanted,rel_tol=1e-8,abs_tol=1e-5):
            raise ValueError('Plate volume differs from independent pocket/bore accounting')
    overlap=0.
    for i,shape in enumerate(all_shapes):
        for other in all_shapes[:i]:overlap+=max(0.,shape.intersect(other).Volume())
    if overlap>1e-5:raise ValueError('Mould components interfere in the declared assembly')
    compound=cq.Compound.makeCompound(all_shapes)
    if not compound.isValid() or len(compound.Solids())!=len(all_shapes):
        raise ValueError('Mould assembly must preserve its valid component solids')
    result={**identity(),'schema':SCHEMA,'status':'generated_for_engineering_review',
        'backend':'CadQuery/OpenCASCADE','input_snapshot':data,'features':expected,'shapes':metrics,
        'units':{'length':'mm','area':'mm2','volume':'mm3'},
        'component_solid_count':len(all_shapes),'metal_intersection_volume_mm3':overlap,
        'verification_basis':'BRep validity, pairwise metal interference, analytic plate volumes, STEP readback and closed STL',
        'engineering_gaps':['Mounting, fasteners, vents, sealing and ejector actuation remain engineering tasks.',
            'The generated feed volume/projected area require a revised full shot, clamp and process binding.',
            'Cooling duty, flow balance, strength, fatigue, fits, surface finish and material/machine qualification are unestablished.',
            'The direct centre-floor gate changes the delivered part and requires product review.'],
        'production_ready':False,'machine_write_enabled':False,'tool_cutting_authorized':False}
    artifacts=[];total=0
    with TemporaryDirectory(prefix='polyforge-mould-assembly-') as temporary:
        root=Path(temporary)
        exports=[(name,shape,fmt) for name,shape in shapes.items() for fmt in ('step','stl')]
        exports += [('mould_assembly',compound,'step'),('guide_pins',cq.Compound.makeCompound(guide_pins),'step'),
                    ('ejector_pins',cq.Compound.makeCompound(ejector_pins),'step')]
        for name,shape,fmt in exports:
            path=root/(name+'.'+fmt)
            if fmt=='step':
                cq.exporters.export(shape,str(path),exportType='STEP')
                restored=cq.importers.importStep(str(path)).val()
                if not restored.isValid() or len(restored.Solids())!=len(shape.Solids()) or not math.isclose(restored.Volume(),shape.Volume(),rel_tol=1e-7,abs_tol=1e-5):
                    raise ValueError('Assembly STEP failed readback')
            else:
                cq.exporters.export(shape,str(path),exportType='STL',tolerance=mesh['linear_tolerance_mm'],angularTolerance=mesh['angular_tolerance_rad'])
            raw=path.read_bytes();total+=len(raw)
            if total>MAX_ARTIFACT_BYTES:raise ValueError('Assembly exports exceed8MiB')
            if fmt=='stl':metrics[name]['saved_mesh']=_mesh_metrics(raw,shape.Volume())
            artifacts.append({'filename':path.name,'format':fmt,'media_type':'model/step' if fmt=='step' else 'model/stl',
                'role':name,'sha256':sha256(raw).hexdigest(),'semantic_sha256':sha256(semantic_bytes(raw,fmt)).hexdigest(),
                'size_bytes':len(raw),'content_base64':b64encode(raw).decode('ascii')})
        manifest=dict(result,files=[{'filename':a['filename'],'format':a['format'],'semantic_sha256':a['semantic_sha256']} for a in artifacts])
        raw=json.dumps(manifest,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
        if total+len(raw)>MAX_ARTIFACT_BYTES:raise ValueError('Assembly exports exceed8MiB')
        artifacts.append({'filename':'manifest.json','format':'json','media_type':'application/json','role':'manifest',
            'sha256':sha256(raw).hexdigest(),'semantic_sha256':sha256(raw).hexdigest(),'size_bytes':len(raw),
            'content_base64':b64encode(raw).decode('ascii')})
    result['artifacts']=artifacts
    return result
