"""Bounded geometry previews derived from retained source bytes, in declared units."""
from copy import deepcopy
import json
import math
import struct

MAX_POINTS=10000
MAX_TRIANGLES=50000
MAX_FRAME_POINTS=100000
OPERATIONS=frozenset({'import_geometry'})
UNITS={'angstrom','nm','mm','m'}


def finite(value):
    if isinstance(value,bool):
        raise ValueError('Geometry coordinates must be finite numbers')
    try:
        result=float(value)
    except (TypeError,ValueError) as exc:
        raise ValueError('Geometry coordinates must be finite numbers') from exc
    if not math.isfinite(result):
        raise ValueError('Geometry coordinates must be finite numbers')
    return result


def positions(value):
    if not isinstance(value,list) or not 1<=len(value)<=MAX_POINTS:
        raise ValueError('Geometry must contain 1–10000 points')
    if any(not isinstance(row,(list,tuple)) or len(row)!=3 for row in value):
        raise ValueError('Every point needs exactly three coordinates')
    return [[finite(v) for v in row] for row in value]


def parse_xyz(text):
    lines=text.splitlines()
    try: count=int(lines[0])
    except (ValueError,IndexError) as exc:raise ValueError('XYZ requires an atom count') from exc
    if not 1<=count<=MAX_POINTS or len(lines)!=count+2:
        raise ValueError('XYZ needs one complete bounded frame; use trajectory_json for timed frames')
    elements=[];points=[]
    for line in lines[2:]:
        fields=line.split()
        if len(fields)<4 or not fields[0].isalpha() or len(fields[0])>3:
            raise ValueError('Invalid XYZ element/coordinate row')
        elements.append(fields[0]);points.append([finite(x) for x in fields[1:4]])
    return {'positions':points,'elements':elements}


def parse_obj(text):
    points=[];faces=[]
    for line in text.splitlines():
        fields=line.split()
        if not fields or fields[0].startswith('#'):continue
        if fields[0]=='v':
            if len(fields)!=4:raise ValueError('OBJ vertex requires xyz coordinates')
            points.append([finite(v) for v in fields[1:]])
            if len(points)>MAX_POINTS:raise ValueError('Geometry exceeds point limit')
        elif fields[0]=='f':
            if len(fields)<4:raise ValueError('OBJ face requires at least three vertices')
            face=[]
            for field in fields[1:]:
                try:index=int(field.split('/')[0])
                except ValueError as exc:raise ValueError('Invalid OBJ face index') from exc
                if index==0:raise ValueError('OBJ indices cannot be zero')
                index=index-1 if index>0 else len(points)+index
                if not 0<=index<len(points):raise ValueError('OBJ face references a missing vertex')
                face.append(index)
            faces.extend([[face[0],face[i],face[i+1]] for i in range(1,len(face)-1)])
            if len(faces)>MAX_TRIANGLES:raise ValueError('Geometry exceeds triangle limit')
    return {'positions':positions(points),'triangles':faces}


def parse_stl(content):
    raw=[]
    if len(content)>=84 and len(content)==84+50*struct.unpack_from('<I',content,80)[0]:
        count=struct.unpack_from('<I',content,80)[0]
        if count>MAX_TRIANGLES:raise ValueError('STL exceeds triangle limit')
        for i in range(count):
            row=struct.unpack_from('<12fH',content,84+i*50)
            raw.extend([list(row[3:6]),list(row[6:9]),list(row[9:12])])
    else:
        text=content.decode('ascii')
        for line in text.splitlines():
            fields=line.split()
            if fields and fields[0]=='vertex':
                if len(fields)!=4:raise ValueError('STL vertex requires xyz')
                raw.append([finite(v) for v in fields[1:]])
                if len(raw)>MAX_TRIANGLES*3:raise ValueError('STL exceeds triangle limit')
        if not raw or len(raw)%3:raise ValueError('STL requires complete triangular facets')
    unique={};points=[];indices=[]
    for row in raw:
        key=tuple(finite(x) for x in row)
        if key not in unique:
            unique[key]=len(points);points.append(list(key))
        indices.append(unique[key])
    return {'positions':positions(points),'triangles':[indices[i:i+3] for i in range(0,len(indices),3)]}


def parse_pdb(text):
    points=[];elements=[]
    model_seen=False
    for line in text.splitlines():
        if line.startswith('MODEL'):
            if model_seen:raise ValueError('Multiple PDB models need an explicit timed trajectory representation')
            model_seen=True
        if line.startswith(('ATOM  ','HETATM')):
            if len(line)<54:raise ValueError('Truncated PDB coordinate row')
            points.append([finite(line[30:38]),finite(line[38:46]),finite(line[46:54])])
            elements.append(line[76:78].strip() if len(line)>=78 else '')
    return {'positions':positions(points),'elements':elements}


def parse_timed(data,unit):
    if not isinstance(data,dict) or data.get('unit',unit)!=unit:
        raise ValueError('Scene JSON unit must match the declared unit')
    frames=data.get('frames')
    if not isinstance(frames,list) or not 1<=len(frames)<=1000:
        raise ValueError('Timed trajectory needs bounded frames')
    result=[];count=0;previous=None;point_count=None
    for frame in frames:
        if not isinstance(frame,dict):raise ValueError('Frame must be an object')
        points=positions(frame.get('positions'))
        if point_count is not None and len(points)!=point_count:raise ValueError('Frame atom/point count changes')
        point_count=len(points);count+=point_count
        if count>MAX_FRAME_POINTS:raise ValueError('Trajectory preview exceeds total point limit')
        time_unit=frame.get('time_unit','s')
        if 'time_s' in frame:
            stamp=finite(frame['time_s'])
        elif 'time' in frame and time_unit in {'s','ms','us','ns','ps','fs'}:
            stamp=finite(frame['time'])*{'s':1,'ms':1e-3,'us':1e-6,'ns':1e-9,'ps':1e-12,'fs':1e-15}[time_unit]
        else:raise ValueError('Trajectory frames require explicit source time and unit')
        if stamp<0 or previous is not None and stamp<previous:raise ValueError('Frame times must be nonnegative and ordered')
        previous=stamp;result.append({'positions':points,'time_s':stamp})
    parsed={'positions':result[0]['positions'],'frames':result}
    if 'elements' in data:parsed['elements']=data['elements']
    if 'triangles' in data:parsed['triangles']=data['triangles']
    return parsed


class Geometry:
    def __init__(self,ledger,artifacts):self.ledger=ledger;self.artifacts=artifacts

    def operate(self,operation,data):
        if operation!='import_geometry' or not isinstance(data,dict):raise ValueError('Unsupported geometry operation/input')
        if data.get('unit') not in UNITS:raise ValueError('Declare angstrom, nm, mm or m')
        source=self.artifacts.require_use(data.get('artifact_id'))
        content=self.artifacts.read(source['id'])
        fmt=data.get('format');unit=data['unit']
        try:
            if fmt=='xyz':parsed=parse_xyz(content.decode('utf-8'))
            elif fmt=='pdb':
                if unit!='angstrom':raise ValueError('PDB coordinates are in angstrom; declare that unit')
                parsed=parse_pdb(content.decode('ascii'))
            elif fmt=='obj':parsed=parse_obj(content.decode('utf-8'))
            elif fmt=='stl':parsed=parse_stl(content)
            elif fmt=='trajectory_json':parsed=parse_timed(json.loads(content),unit)
            else:raise ValueError('Supported geometry formats: xyz,pdb,obj,stl,trajectory_json')
        except (UnicodeError,struct.error,json.JSONDecodeError) as exc:raise ValueError('Invalid geometry file encoding/structure') from exc
        pts=positions(parsed['positions'])
        if 'elements' in parsed and (not isinstance(parsed['elements'],list) or len(parsed['elements'])!=len(pts) or any(not isinstance(x,str) or len(x)>8 for x in parsed['elements'])):
            raise ValueError('Element labels must match points')
        for tri in parsed.get('triangles',[]):
            if not isinstance(tri,list) or len(tri)!=3 or any(isinstance(x,bool) or not isinstance(x,int) or not 0<=x<len(pts) for x in tri):
                raise ValueError('Triangle indices are outside the geometry')
        if len(parsed.get('triangles',[]))>MAX_TRIANGLES:raise ValueError('Triangle limit exceeded')
        all_points=[p for f in parsed.get('frames',[]) for p in f['positions']] or pts
        payload=dict(parsed,schema='polyforge.scene_geometry/0.1',artifact_id=source['id'],format=fmt,unit=unit,
                     bounds={'min':[min(p[i] for p in all_points) for i in range(3)],'max':[max(p[i] for p in all_points) for i in range(3)]},
                     nature=source['payload']['nature'],source_sha256=source['payload']['sha256'],
                     qualification='NOT_QUALIFIED',algorithm_revision='geometry_preview/0.1',
                     limitations=['Preview parsing does not establish CAD tolerances, chemical bonds, or physical performance'])
        record=self.ledger.append('scene_geometry',payload,[source['id']])
        return {'result':deepcopy(record['payload']),'record':record}
