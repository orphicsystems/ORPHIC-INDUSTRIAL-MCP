"""Real BRep loft/cut/fuse construction of one bounded open-box insert concept."""
from base64 import b64encode
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

MAX_ARTIFACT_BYTES = 8 * 1024 * 1024
MAX_POINTS = 10000
MAX_TRIANGLES = 50000


def fields(value, names, label):
    if not isinstance(value, dict) or set(value) != set(names):
        raise ValueError(f'{label} requires exactly {", ".join(names)}')


def number(value, label, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f'{label} must be a bounded finite number')
    try:
        result = float(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError(f'{label} must be a bounded finite number') from exc
    if not math.isfinite(result) or not low <= result <= high:
        raise ValueError(f'{label} must be between {low} and {high}')
    return result


def normalize(data):
    fields(data, ['part', 'shrinkage_fraction', 'stock', 'mesh'], 'Tooling input')
    fields(data['part'], ['length_mm', 'width_mm', 'height_mm', 'wall_mm', 'floor_mm', 'draft_deg'], 'part')
    fields(data['stock'], ['length_mm', 'width_mm', 'cavity_backing_mm', 'core_backing_mm', 'material'], 'stock')
    fields(data['mesh'], ['linear_tolerance_mm', 'angular_tolerance_rad'], 'mesh')
    part = {k: number(v, f'part.{k}', .5 if k in {'wall_mm', 'floor_mm'} else 0 if k == 'draft_deg' else 1,
                      5 if k == 'draft_deg' else 100 if k in {'wall_mm', 'floor_mm'} else 300) for k, v in data['part'].items()}
    shrink = data['shrinkage_fraction']
    if not isinstance(shrink, list) or len(shrink) != 3:
        raise ValueError('shrinkage_fraction needs exactly three explicit X/Y/Z fractions')
    shrink = [number(v, 'shrinkage_fraction', 0, .1) for v in shrink]
    stock = {k: number(v, f'stock.{k}', 5 if k.endswith('backing_mm') else 1, 100 if k.endswith('backing_mm') else 500)
             for k, v in data['stock'].items() if k != 'material'}
    if not isinstance(data['stock']['material'], str) or data['stock']['material'] not in {'aluminium', 'soft_steel'}:
        raise ValueError('stock.material must be aluminium or soft_steel')
    stock['material'] = data['stock']['material']
    mesh = {'linear_tolerance_mm': number(data['mesh']['linear_tolerance_mm'], 'mesh.linear_tolerance_mm', .01, .5),
            'angular_tolerance_rad': number(data['mesh']['angular_tolerance_rad'], 'mesh.angular_tolerance_rad', .05, .5)}
    length, width, height, wall, floor = (part[k] for k in ['length_mm', 'width_mm', 'height_mm', 'wall_mm', 'floor_mm'])
    slope = math.tan(math.radians(part['draft_deg']))
    if floor >= height or min(length, width) - 2 * wall - 2 * (height - floor) * slope < 1:
        raise ValueError('Housing requires floor<height and at least 1mm inner-bottom length/width')
    if min(length, width) - 2 * height * slope < 1:
        raise ValueError('Housing outer bottom must retain at least 1mm length/width')
    factors = [1 / (1 - s) for s in shrink]
    if stock['length_mm'] < length * factors[0] + 10 or stock['width_mm'] < width * factors[1] + 10:
        raise ValueError('Insert stock needs at least 5mm margin on every side of the compensated cavity')
    if height * factors[2] + stock['cavity_backing_mm'] + stock['core_backing_mm'] > 500:
        raise ValueError('Assembled insert envelope exceeds 500mm height')
    return {'part': part, 'shrinkage_fraction': shrink, 'stock': stock, 'mesh': mesh}


def _loft(cq, bottom, top, z0, z1):
    return (cq.Workplane('XY', origin=(0, 0, z0)).rect(*bottom)
            .workplane(offset=z1-z0).rect(*top).loft(combine=True).val())


def _housing(cq, part, factors):
    length, width, height, wall, floor, draft = (part[k] for k in ['length_mm', 'width_mm', 'height_mm', 'wall_mm', 'floor_mm', 'draft_deg'])
    fx, fy, fz = factors
    slope = math.tan(math.radians(draft))
    outer = _loft(cq, ((length-2*height*slope)*fx, (width-2*height*slope)*fy),
                  (length*fx, width*fy), 0, height*fz)
    inner = _loft(cq, ((length-2*wall-2*(height-floor)*slope)*fx, (width-2*wall-2*(height-floor)*slope)*fy),
                  ((length-2*wall)*fx, (width-2*wall)*fy), floor*fz, height*fz)
    return outer, inner, outer.cut(inner).clean()


def _metrics(shape, space):
    box = shape.BoundingBox()
    result = {
        'geometry_space': space,
        'brep_valid': shape.isValid(), 'solid_count': len(shape.Solids()),
        'volume_mm3': shape.Volume(), 'surface_area_mm2': shape.Area(),
        'face_count': len(shape.Faces()), 'edge_count': len(shape.Edges()),
        'bounds_mm': {'min': [box.xmin, box.ymin, box.zmin], 'max': [box.xmax, box.ymax, box.zmax],
                      'size': [box.xlen, box.ylen, box.zlen]},
    }
    if not result['brep_valid'] or result['solid_count'] != 1 or result['volume_mm3'] <= 0:
        raise ValueError('Generated geometry must be one valid positive-volume BRep solid')
    return result


def _mesh_metrics(raw, brep_volume):
    if len(raw) < 84:
        raise ValueError('Generated STL is incomplete')
    count = struct.unpack_from('<I', raw, 80)[0]
    if not 1 <= count <= MAX_TRIANGLES or len(raw) != 84 + 50 * count:
        raise ValueError('Generated binary STL exceeds triangle budget or is incomplete')
    vertices, points, triangles = {}, [], []
    edges = Counter()
    signed_volume = 0.
    for i in range(count):
        row = struct.unpack_from('<12fH', raw, 84 + 50 * i)
        if any(not math.isfinite(v) for v in row[:12]):
            raise ValueError('Generated STL must have finite coordinates/normals')
        tri = []
        for start in [3, 6, 9]:
            point = tuple(row[start:start+3])
            if point not in vertices:
                vertices[point] = len(points)
                points.append(point)
            tri.append(vertices[point])
        if len(set(tri)) != 3:
            raise ValueError('Generated STL has a degenerate triangle')
        triangles.append(tri)
        for a, b in [(tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])]:
            edges[tuple(sorted((a, b)))] += 1
        a, b, c = [points[j] for j in tri]
        signed_volume += (a[0]*(b[1]*c[2]-b[2]*c[1]) + a[1]*(b[2]*c[0]-b[0]*c[2]) + a[2]*(b[0]*c[1]-b[1]*c[0])) / 6
    if len(points) > MAX_POINTS:
        raise ValueError('Generated STL exceeds point budget')
    manifold = all(v == 2 for v in edges.values())
    relative_error = abs(signed_volume - brep_volume) / brep_volume
    if not manifold or signed_volume <= 0 or relative_error > 5e-4:
        raise ValueError('Generated STL failed closed-manifold/orientation/volume check')
    return {'point_count': len(points), 'triangle_count': count, 'closed_manifold': manifold,
            'oriented_volume_mm3': signed_volume, 'relative_volume_error': relative_error,
            'bounds_mm': {'min': [min(p[i] for p in points) for i in range(3)],
                          'max': [max(p[i] for p in points) for i in range(3)]}}


def _features(data, factors):
    p, s = data['part'], data['stock']
    l, w, h, wall, floor = (p[k] for k in ['length_mm', 'width_mm', 'height_mm', 'wall_mm', 'floor_mm'])
    fx, fy, fz = factors
    return {
        'part_length_top_mm': l, 'part_width_top_mm': w, 'part_height_mm': h,
        'part_wall_top_x_mm': wall, 'part_wall_top_y_mm': wall, 'part_floor_mm': floor,
        'cavity_length_top_mm': l*fx, 'cavity_width_top_mm': w*fy, 'cavity_depth_mm': h*fz,
        'cavity_insert_length_mm': s['length_mm'], 'cavity_insert_width_mm': s['width_mm'],
        'cavity_insert_height_mm': h*fz+s['cavity_backing_mm'],
        'core_length_top_mm': (l-2*wall)*fx, 'core_width_top_mm': (w-2*wall)*fy,
        'core_projection_mm': (h-floor)*fz,
        'core_insert_length_mm': s['length_mm'], 'core_insert_width_mm': s['width_mm'],
        'core_insert_height_mm': (h-floor)*fz+s['core_backing_mm'],
        'tool_wall_top_x_mm': wall*fx, 'tool_wall_top_y_mm': wall*fy, 'tool_floor_mm': floor*fz,
        'assembled_insert_height_mm': h*fz+s['cavity_backing_mm']+s['core_backing_mm'],
    }


def generate_insert_pair(data):
    data = normalize(data)
    import cadquery as cq
    from . import identity
    p, stock, mesh = data['part'], data['stock'], data['mesh']
    factors = [1 / (1 - s) for s in data['shrinkage_fraction']]
    _, _, nominal = _housing(cq, p, [1, 1, 1])
    outer, inner, compensated = _housing(cq, p, factors)
    height = p['height_mm']*factors[2]
    lx, ly, cb, kb = (stock[k] for k in ['length_mm', 'width_mm', 'cavity_backing_mm', 'core_backing_mm'])
    cavity_blank = cq.Workplane('XY').box(lx, ly, height+cb).translate((0, 0, (height-cb)/2)).val()
    plate = cq.Workplane('XY').box(lx, ly, kb).translate((0, 0, height+kb/2)).val()
    cavity, core = cavity_blank.cut(outer).clean(), plate.fuse(inner).clean()
    envelope = cq.Workplane('XY').box(lx, ly, height+cb+kb).translate((0, 0, (height+kb-cb)/2)).val()
    actual_gap = envelope.cut(cavity).cut(core).clean()
    shapes = {'part': nominal, 'cavity': cavity, 'core': core}
    metrics = {name: _metrics(shape, 'nominal_finished_part' if name == 'part' else 'compensated_insert_assembly')
               for name, shape in shapes.items()}
    gap_metrics = _metrics(actual_gap, 'compensated_polymer_gap')
    _metrics(compensated, 'compensated_polymer_gap')
    intersection = cavity.intersect(core).Volume()
    symmetric_gap_error = actual_gap.cut(compensated).Volume() + compensated.cut(actual_gap).Volume()
    volume_tolerance = max(1e-6, compensated.Volume()*1e-8)
    if intersection > volume_tolerance or symmetric_gap_error > volume_tolerance:
        raise ValueError('Insert interference or polymer-gap complementarity check failed')
    result = {
        **identity(),
        'schema': 'polyforge.tooling_geometry/0.1', 'status': 'generated_concept',
        'backend': 'CadQuery/OpenCASCADE', 'input_snapshot': data,
        'units': {'length': 'mm', 'area': 'mm2', 'volume': 'mm3', 'angle': 'deg'},
        'coordinate_system': {'origin': 'nominal_part_floor_outer_centre', 'pull_direction': '+Z',
                              'nominal_part_opening_z_mm': p['height_mm'],
                              'parting_plane_z_mm': height,
                              'part_export_space': 'nominal_finished_part',
                              'insert_export_space': 'compensated_insert_assembly'},
        'shrinkage_convention': 'fraction_of_tool_dimension: tool_dimension=nominal_part_dimension/(1-shrinkage_fraction)',
        'scale_factors_xyz': factors,
        'nominal_draft_deg': p['draft_deg'],
        'compensated_draft_deg': {'x': math.degrees(math.atan(math.tan(math.radians(p['draft_deg']))*factors[0]/factors[2])),
                                  'y': math.degrees(math.atan(math.tan(math.radians(p['draft_deg']))*factors[1]/factors[2]))},
        'feature_nominals_mm': _features(data, factors),
        'projected_area_mm2': p['length_mm']*factors[0]*p['width_mm']*factors[1],
        'nominal_part_volume_mm3': nominal.Volume(), 'compensated_part_volume_mm3': compensated.Volume(),
        'shapes': metrics,
        'complementarity': {'metal_intersection_volume_mm3': intersection,
                            'symmetric_gap_error_mm3': symmetric_gap_error,
                            'volume_tolerance_mm3': volume_tolerance,
                            'polymer_gap': gap_metrics, 'passed': True},
        'stock_material': stock['material'],
        'mesh_tolerances': mesh,
        'warnings': (['zero_draft_no_pull_clearance'] if p['draft_deg'] == 0 else []) + [
            'source_declared_shrinkage_not_grade_calibration', 'sharp_corner_research_concept',
            'no_gates_runners_vents_cooling_ejectors_fasteners_alignment_or_mould_base',
            'no_tool_access_fixtures_surface_finish_or_cutting_parameters_established'],
        'production_ready': False, 'machining_authorized': False, 'machine_write_enabled': False,
    }
    artifacts = []
    total = 0
    with TemporaryDirectory(prefix='polyforge-tooling-') as temporary:
        root = Path(temporary)
        for name, shape in shapes.items():
            for fmt in ['step', 'stl']:
                path = root/f'{name}.{fmt}'
                if fmt == 'step':
                    cq.exporters.export(shape, str(path), exportType='STEP')
                    restored = cq.importers.importStep(str(path)).val()
                    if not restored.isValid() or len(restored.Solids()) != 1 or abs(restored.Volume()-shape.Volume()) > max(1e-5, shape.Volume()*1e-7):
                        raise ValueError('Generated STEP failed independent read-back volume/validity check')
                else:
                    cq.exporters.export(shape, str(path), exportType='STL', tolerance=mesh['linear_tolerance_mm'], angularTolerance=mesh['angular_tolerance_rad'])
                raw = path.read_bytes()
                total += len(raw)
                if total > MAX_ARTIFACT_BYTES:
                    raise ValueError('Generated CAD exports exceed 8MiB budget')
                if fmt == 'stl':
                    metrics[name]['saved_mesh'] = _mesh_metrics(raw, shape.Volume())
                artifacts.append({'filename': path.name, 'format': fmt, 'role': name,
                                  'media_type': 'model/step' if fmt == 'step' else 'model/stl',
                                  'sha256': sha256(raw).hexdigest(), 'size_bytes': len(raw),
                                  'content_base64': b64encode(raw).decode('ascii')})
        manifest = dict(result, files=[{k: v for k, v in a.items() if k != 'content_base64'} for a in artifacts])
        raw = json.dumps(manifest, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
        if total + len(raw) > MAX_ARTIFACT_BYTES:
            raise ValueError('Generated CAD exports exceed 8MiB budget')
        artifacts.append({'filename': 'manifest.json', 'format': 'json', 'role': 'manifest',
                          'media_type': 'application/json', 'sha256': sha256(raw).hexdigest(),
                          'size_bytes': len(raw), 'content_base64': b64encode(raw).decode('ascii')})
    result['artifacts'] = artifacts
    return result
