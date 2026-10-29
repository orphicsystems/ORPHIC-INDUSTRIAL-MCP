"""Bounded OpenUSD projections of already-resolved POLYFORGE scene evidence."""
import math
import json
import re

TOKEN=re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,47}$')
MAX_POINTS=10000
MAX_TRIANGLES=50000
MAX_SAMPLES=4096


def number(value,name):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError(name+' must be finite numeric data')
    return float(value)


def vector(value,length,name):
    if not isinstance(value,list) or len(value)!=length:raise ValueError(name+' has an invalid vector shape')
    return [number(v,name) for v in value]


def export_usd(data):
    """Create text USD in memory; no external asset, URI or script is executed."""
    from pxr import Gf,Sdf,Usd,UsdGeom,UsdPhysics,Vt
    if not isinstance(data,dict) or set(data)-{'name','definition_id','definition_hash','up_axis','assets','bindings','frames'}:raise ValueError('Unsupported USD export fields')
    assets=data.get('assets');bindings=data.get('bindings',[]);frames=data.get('frames',[])
    if not isinstance(assets,list) or not 1<=len(assets)<=32:raise ValueError('USD export requires 1–32 assets')
    if not isinstance(bindings,list) or len(bindings)>64 or not isinstance(frames,list) or len(frames)>256:raise ValueError('USD telemetry budget exceeded')
    if data.get('up_axis','Z') not in {'Y','Z'}:raise ValueError('USD up_axis requires Y or Z')
    stage=Usd.Stage.CreateInMemory();UsdGeom.SetStageMetersPerUnit(stage,1.);UsdPhysics.SetStageKilogramsPerUnit(stage,1.)
    UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z if data.get('up_axis','Z')=='Z' else UsdGeom.Tokens.y)
    stage.SetInterpolationType(Usd.InterpolationTypeHeld)
    root=UsdGeom.Xform.Define(stage,'/Polyforge');stage.SetDefaultPrim(root.GetPrim())
    root.GetPrim().SetCustomDataByKey('polyforge:definition_id',str(data.get('definition_id','')))
    root.GetPrim().SetCustomDataByKey('polyforge:definition_hash',str(data.get('definition_hash','')))
    root.GetPrim().SetCustomDataByKey('polyforge:authority','projection_of_ledger_evidence')
    root.GetPrim().SetCustomDataByKey('polyforge:physical_accuracy_established',False)
    root.GetPrim().SetCustomDataByKey('polyforge:simready_certified',False)
    root.GetPrim().SetCustomDataByKey('polyforge:simready_validated',False)
    names=set();asset_map={};geometry=[];total_points=0;total_triangles=0
    for asset in assets:
        allowed={'id','record_id','record_hash','kind','nature','geometry_id','points_m','triangles','translation_m','rotation_wxyz','scale','mass_kg','mass_source_id'}
        if not isinstance(asset,dict) or set(asset)-allowed:raise ValueError('Unsupported USD asset fields')
        name=asset.get('id')
        if not isinstance(name,str) or not TOKEN.fullmatch(name) or name in names:raise ValueError('USD assets require unique safe local tokens')
        names.add(name);path='/Polyforge/'+name;xform=UsdGeom.Xform.Define(stage,path);prim=xform.GetPrim()
        translation=vector(asset.get('translation_m'),3,'translation_m');rotation=vector(asset.get('rotation_wxyz'),4,'rotation_wxyz');scale=vector(asset.get('scale'),3,'scale')
        if any(abs(v)>1e6 for v in translation) or any(not 0<v<=1e6 for v in scale) or abs(sum(v*v for v in rotation)-1)>1e-6:raise ValueError('USD asset transform is outside its declared domain')
        xform.AddTranslateOp().Set(Gf.Vec3d(*translation));xform.AddOrientOp().Set(Gf.Quatf(rotation[0],Gf.Vec3f(*rotation[1:])))
        xform.AddScaleOp().Set(Gf.Vec3f(*scale))
        for key in ('record_id','record_hash','kind','nature','geometry_id'):
            if asset.get(key) is not None:prim.SetCustomDataByKey('polyforge:'+key,str(asset[key]))
        if asset.get('mass_kg') is not None:
            mass=number(asset['mass_kg'],'mass_kg')
            if not 0<mass<=1e12 or not isinstance(asset.get('mass_source_id'),str) or not asset['mass_source_id']:raise ValueError('Declared mass must be bounded and source-backed')
            UsdPhysics.MassAPI.Apply(prim).CreateMassAttr(mass)
            prim.SetCustomDataByKey('polyforge:mass_source_id',str(asset.get('mass_source_id','')))
            prim.SetCustomDataByKey('polyforge:mass_status','source_declared_not_authenticated')
        points=asset.get('points_m',[]);triangles=asset.get('triangles',[])
        if not isinstance(points,list) or not isinstance(triangles,list):raise ValueError('USD geometry arrays must be lists')
        points=[vector(p,3,'USD point') for p in points];total_points+=len(points);total_triangles+=len(triangles)
        if any(abs(v)>1e6 for p in points for v in p):raise ValueError('USD local geometry exceeds the scene domain')
        if total_points>MAX_POINTS or total_triangles>MAX_TRIANGLES:raise ValueError('Aggregate USD geometry budget exceeded')
        for triangle in triangles:
            if not isinstance(triangle,list) or len(triangle)!=3 or any(isinstance(v,bool) or not isinstance(v,int) or not 0<=v<len(points) for v in triangle):raise ValueError('USD triangle refers to a missing vertex')
        if points:
            if triangles:
                mesh=UsdGeom.Mesh.Define(stage,path+'/Geometry');mesh.CreatePointsAttr(Vt.Vec3fArray([Gf.Vec3f(*p) for p in points]))
                mesh.CreateFaceVertexCountsAttr(Vt.IntArray([3]*len(triangles)));mesh.CreateFaceVertexIndicesAttr(Vt.IntArray([i for t in triangles for i in t]));mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
            else:
                cloud=UsdGeom.Points.Define(stage,path+'/Geometry');cloud.CreatePointsAttr(Vt.Vec3fArray([Gf.Vec3f(*p) for p in points]))
            geometry.append((path,points,triangles))
        asset_map[name]={'prim_path':path,'record_id':asset.get('record_id'),'geometry_id':asset.get('geometry_id'),'point_count':len(points),
            'mass_kg':asset.get('mass_kg'),'mass_source_id':asset.get('mass_source_id'),'thermal_parameters':None,'source_alignment_status':'caller_declared'}
    fields={};signal_paths={}
    for binding in bindings:
        if not isinstance(binding,dict) or set(binding)!={'signal_id','asset_id','attribute','unit','semantics','quantity_kind','calibration_status'}:raise ValueError('USD field binding differs from its resolved contract')
        signal=binding['signal_id'];attribute=binding['attribute'];asset=binding['asset_id']
        if signal in fields or asset not in asset_map or not isinstance(attribute,str) or not TOKEN.fullmatch(attribute):raise ValueError('USD signal binding is ambiguous or malformed')
        path=asset_map[asset]['prim_path'];name='polyforge:signals:'+attribute
        if (path,name) in signal_paths.values():raise ValueError('USD signals would overwrite the same attribute')
        prim=stage.GetPrimAtPath(path);value=prim.CreateAttribute(name,Sdf.ValueTypeNames.Double,custom=True);value.Set(Sdf.ValueBlock())
        value.SetCustomDataByKey('unit',str(binding['unit']));value.SetCustomDataByKey('signal_id',str(signal));value.SetCustomDataByKey('semantics',str(binding['semantics']))
        value.SetCustomDataByKey('quantity_kind',str(binding['quantity_kind']));value.SetCustomDataByKey('calibration_status',str(binding['calibration_status']))
        value.SetCustomDataByKey('projection_role','numeric_visualization_read_exact_samples_or_select_held')
        value.SetCustomDataByKey('source_value_attribute',name+':reported_value')
        fields[signal]=(value,{key:prim.CreateAttribute(name+':'+key,Sdf.ValueTypeNames.String,custom=True) for key in ('reported_value','source_timestamp','quality','freshness','calibration_status','threshold_status')})
        signal_paths[signal]=(path,name)
    previous=None;sample_count=0
    for frame in frames:
        if not isinstance(frame,dict) or set(frame)!={'time_s','timestamp','samples'}:raise ValueError('USD frames require explicit replay times and samples')
        stamp=number(frame['time_s'],'USD time_s')
        if stamp<0 or previous is not None and stamp<=previous:raise ValueError('USD replay times must be nonnegative and strictly increasing')
        previous=stamp;tc=Usd.TimeCode(stamp);samples=frame['samples']
        if not isinstance(samples,list):raise ValueError('USD samples must be a bounded list')
        sample_count+=len(samples)
        if sample_count>MAX_SAMPLES:raise ValueError('USD replay sample budget exceeded')
        indexed={}
        for sample in samples:
            if not isinstance(sample,dict) or set(sample)-{'signal_id','value','reported_value','source_timestamp','quality','freshness','calibration_status','threshold_status'}:raise ValueError('Unsupported USD sample fields')
            signal=sample.get('signal_id')
            if signal not in fields or signal in indexed:raise ValueError('USD sample signal is unknown or reused')
            indexed[signal]=sample
        for signal,(value,metadata) in fields.items():
            sample=indexed.get(signal,{})
            if sample.get('value') is None:value.Set(Sdf.ValueBlock(),tc)
            else:value.Set(number(sample['value'],'USD sample'),tc)
            for key,attribute in metadata.items():
                source_value=sample.get('reported_value',sample.get('value'))
                if key=='reported_value' and source_value is not None:source_value=number(source_value,'USD reported source value')
                stored=json.dumps(source_value,allow_nan=False) if key=='reported_value' else str(sample.get(key) if sample.get(key) is not None else 'unknown')
                attribute.Set(stored,tc)
    if frames:stage.SetStartTimeCode(frames[0]['time_s']);stage.SetEndTimeCode(frames[-1]['time_s']);stage.SetTimeCodesPerSecond(1.)
    points=[];triangles=[];segments=[];cache=UsdGeom.XformCache()
    for path,local,faces in geometry:
        matrix=cache.GetLocalToWorldTransform(stage.GetPrimAtPath(path));offset=len(points)
        points.extend([list(matrix.Transform(Gf.Vec3d(*p))) for p in local]);triangles.extend([[i+offset for i in tri] for tri in faces])
        segments.append({'prim_path':path,'point_offset':offset,'point_count':len(local)})
    preview=None
    if points:preview={'schema':'polyforge.scene_geometry/0.1','unit':'m','positions':points,'triangles':triangles,'asset_segments':segments,
        'bounds':{'min':[min(p[i] for p in points) for i in range(3)],'max':[max(p[i] for p in points) for i in range(3)]},'source_up_axis':data.get('up_axis','Z')}
    usd=stage.GetRootLayer().ExportToString()
    if len(usd.encode())>16*1024*1024:raise ValueError('USD text exceeds the bounded projection budget')
    return {'backend':'OpenUSD','usd_text':usd,'scene_preview':preview,
        'manifest':{'definition_id':data.get('definition_id'),'definition_hash':data.get('definition_hash'),'meters_per_unit':1.,'up_axis':data.get('up_axis','Z'),
            'kilograms_per_unit':1.,'assets':asset_map,'signal_attributes':{key:{'prim_path':v[0],'attribute':v[1]} for key,v in signal_paths.items()},
            'frame_count':len(frames),'sample_count':sample_count,
            'interpolation':'discrete_source_value_strings_numeric_projection_requires_held_reader',
            'external_reader_policy':'USD stage interpolation is runtime state; select held interpolation or read exact recorded samples. reported_value strings preserve discrete source values.',
            'physics_accuracy_established':False,'simready_certified':False,'simready_validated':False,'physical_twin_established':False}}
