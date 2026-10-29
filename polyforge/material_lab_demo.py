"""Versioned material-learning and thermal workflow controls.

All outdoor-grade/formulation/process/ageing responses here are invented software
controls. A separate short water NPT run verifies a numerical interface. Neither
represents manufactured candidates, field durability or physical qualification.
"""
import csv
import io
import json
import threading

import numpy as np

KEY='polyforge.material_lab.demo/0.1'
_LOCK=threading.Lock()


def csv_bytes(rows):
    stream=io.StringIO(newline='');writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    return stream.getvalue().encode()


def seed_material_lab(service,with_thermal_verification=True):
    with _LOCK:
        markers=[r for r in service.ledger.list('material_lab_demo') if r['payload'].get('demo_key')==KEY and r['payload'].get('thermal_verification')==with_thermal_verification]
        if markers:return dict(markers[-1]['payload']['ids'],created=False)
        source=service.record('source',{'title':'Synthetic outdoor material-learning pilot',
            'content':'Every chemical-series label, grade, formulation, process, exposure and response is an invented software control. Matched high/reference and simulation columns test residual learning only. Random-walk trajectories and piecewise densities are numerical fixtures, not observed material data. The independent short water NPT reference verifies software without establishing equilibration.',
            'origin':'local','nature':'synthetic','permitted_uses':['research']})
        material=service.record('material',{'name':'Synthetic outdoor resin development controls','family':'thermoplastic','nature':'synthetic'},[source['id']])
        rows=[]
        for identity in range(48):
            length=1+identity%24;side='C'*length+('O' if identity>=24 else '')
            smiles='*CC('+side+')C*'
            for exposure in (0,500):
                composition=(identity%7)/40;temperature=296.15+(identity%3)*2
                high=40+.3*length+6*composition-.012*exposure-.04*(temperature-296.15)
                low=high-(2+3*composition+.005*exposure)
                rows.append({'name':f'Synthetic series {identity:02} / exposure {exposure}', 'psmiles':smiles,
                    'grade':f'fictional-series-{identity:02}','formulation':f'fictional-formulation-{identity:02}',
                    'process':'fictional-injection-reference/1','conditioning':'fictional-conditioned/1',
                    'temperature_K':temperature,'composition':composition,'ageing_h':exposure,
                    'reference_strength_MPa':'' if identity==11 and exposure==0 else round(high,8),'simulation_strength_MPa':round(low,8)})
        original=service.artifacts.put(csv_bytes(rows),'synthetic-outdoor-grade-process-ageing.csv','text/csv',[source['id']],{'nature':'synthetic','permitted_uses':['research']})
        density_rows=[]
        for replica,offset in enumerate((-.15,0,.15)):
            for t in range(250,351,5):
                density=(1060-.2*t if t<=300 else 1180-.6*t)+offset
                density_rows.append({'temperature_K':t,'density_kg_m3':density,'replica':f'independent-control-{replica}'})
        density=service.artifacts.put(csv_bytes(density_rows),'synthetic-density-temperature.csv','text/csv',[source['id']],{'nature':'synthetic','permitted_uses':['research']})
        replicas=[]
        for replica in range(3):
            rng=np.random.default_rng(42+replica);steps=rng.normal(0,np.sqrt(.002),size=(127,64,3))
            positions=np.concatenate([np.zeros((1,64,3)),np.cumsum(steps,axis=0)],axis=0)
            replicas.append({'id':f'independent-walk-{replica}','positions':positions.tolist(),'timestamps':list(range(128))})
        trajectory=service.artifacts.put(json.dumps({'length_unit':'nm','time_unit':'ps','unwrapped':True,'replicas':replicas}).encode(),
            'synthetic-unwrapped-walks.json','application/json',[source['id']],{'nature':'synthetic','permitted_uses':['research']})
        import_input={'name':'Synthetic outdoor resin / process / ageing pilot','artifact_id':original['id'],'source_ids':[source['id']],
            'smiles_column':'psmiles','name_column':'name','properties':[
                {'name':'reference_strength','column':'reference_strength_MPa','unit':'MPa','origin':'reported','method':'fictional-retained-tensile/1'},
                {'name':'simulation_strength','column':'simulation_strength_MPa','unit':'MPa','origin':'simulation','method':'fictional-simulation-reference/1'}],
            'condition_columns':{'temperature':{'column':'temperature_K','unit':'K'},'composition':{'column':'composition','unit':'fraction'},'ageing':{'column':'ageing_h','unit':'h'}},
            'context_columns':{'grade':'grade','formulation':'formulation','process':'process','conditioning':'conditioning'}}
        context_features=[{'key':'temperature','unit':'K','semantic_basis':'prescribed_test_temperature','availability':'before_experiment'},
            {'key':'composition','unit':'fraction','semantic_basis':'declared_supplied_fraction','availability':'before_experiment'},
            {'key':'ageing','unit':'h','semantic_basis':'prescribed_exposure_duration','availability':'before_experiment'}]
        bind=lambda stage:{'stage':stage,'path':['record','id']}
        common={'property':'reference_strength','alpha':.2}
        stages=[
            {'id':'audit','name':'Audit grade/process/ageing controls','kind':'operation','operation':'import_benchmark_dataset','input':import_input,
                'criteria':[{'path':['summary','rows'],'equals':96}]},
            {'id':'represent','name':'Versioned Morgan and process-context features','kind':'operation','operation':'build_material_representation',
                'depends_on':['audit'],'input':{'representation':{'kind':'morgan','radius':2,'n_bits':2048},'context_features':context_features},'bindings':{'dataset_id':bind('audit')}},
            {'id':'split','name':'Freeze independent identity groups','kind':'operation','operation':'create_benchmark_split','depends_on':['audit'],
                'input':{'group_by':['identity'],'seed':42,'roles':{'train':.6,'validation':.15,'calibration':.1,'test':.15}},'bindings':{'dataset_id':bind('audit')}}]
        for key,model in [('mean',{'kind':'mean','seed':42}),('ridge',{'kind':'ridge','seed':42,'alpha':.01}),('forest',{'kind':'random_forest','seed':42,'n_estimators':32,'max_depth':8})]:
            stages.append({'id':key,'name':key.capitalize()+' on the same frozen benchmark','kind':'operation','operation':'benchmark_material_model',
                'depends_on':['audit','represent','split'],'input':dict(common,model=model),
                'bindings':{'dataset_id':bind('audit'),'representation_id':bind('represent'),'split_id':bind('split')},'criteria':[{'path':['status'],'equals':'fitted'}]})
        stages.append({'id':'residual','name':'Matched simulation/reference residual calibration','kind':'operation','operation':'fit_material_residual_model',
            'depends_on':['audit','represent','split'],'input':{'high_property':'reference_strength','baseline_property':'simulation_strength','model':{'kind':'ridge','seed':42,'alpha':.01},'alpha':.2,
                'pairing_context':{'required_keys':['temperature','composition','ageing','formulation','process'],'evidence_ids':[source['id']],
                    'rationale':'Synthetic paired columns share the explicitly declared chemistry, formulation, process, temperature and exposure; no real experimental accuracy is claimed.'}},
            'bindings':{'dataset_id':bind('audit'),'representation_id':bind('represent'),'split_id':bind('split')},'criteria':[{'path':['status'],'equals':'fitted'}]})
        stages.append({'id':'density','name':'Provisional density/temperature transition','kind':'operation','operation':'analyze_density_temperature',
            'input':{'artifact_id':density['id'],'material_id':material['id'],'columns':{'temperature':'temperature_K','density':'density_kg_m3','replica':'replica'},
                'units':{'temperature':'K','density':'kg/m3'},'direction':'cooling','windows':{'low':[{'value':250,'unit':'K'},{'value':290,'unit':'K'}],
                    'high':[{'value':310,'unit':'K'},{'value':350,'unit':'K'}]},'min_r2':.99,'bootstrap_samples':100,'seed':42,'origin':'synthetic'},
            'criteria':[{'path':['status'],'equals':'estimated'}]})
        stages.append({'id':'diffusion','name':'Explicit unwrapped diffusion-window analysis','kind':'operation','operation':'analyze_diffusion_window',
            'input':{'artifact_id':trajectory['id'],'material_id':material['id'],'unwrapped':True,'dimensions':[0,1,2],
                'fit_window':{'min':{'value':1,'unit':'ps'},'max':{'value':16,'unit':'ps'}},'max_lag':20,'min_r2':.98,'alpha_bounds':[.8,1.2],'origin':'synthetic'},
            'criteria':[{'path':['status'],'equals':'estimated'}]})
        materials=[material['id']];preparation=None
        if with_thermal_verification:
            reference=service.record('source',{'title':'GROMACS SPC water numerical verification','content':'A short local numerical reference using the installed SPC preset and an explicit water compressibility. It does not represent an outdoor polymer or equilibration.',
                'origin':'local','nature':'reported','permitted_uses':['research']})
            water=service.record('material',{'name':'SPC water numerical reference','family':'fluid','nature':'reported'},[reference['id']]);materials.append(water['id'])
            preparation=service.operate('prepare_md',{'preset':'spc_water_smoke','steps':5,'material_id':water['id']})['record']
            files={a['filename']:a['id'] for a in preparation['payload']['artifacts']}
            stages.append({'id':'thermal_protocol','name':'Compile short NPT runtime-verification protocol','kind':'operation','operation':'compile_thermal_md_protocol',
                'input':{'name':'Two-phase SPC NPT numerical reference','material_id':water['id'],'coordinates_artifact_id':files['coordinates.gro'],'topology_artifact_id':files['topology.top'],
                    'force_field_revision':'GROMACS installed amber99sb-ildn/SPC reference','source_ids':[reference['id']],'schedule':[{'temperature':{'value':300,'unit':'K'},'steps':20},{'temperature':{'value':305,'unit':'K'},'steps':20}],
                    'pressure':{'value':1,'unit':'bar'},'compressibility':{'value':4.5e-5,'unit':'1/bar'},'dt':{'value':.001,'unit':'ps'},'seed':42,'profile':'local_verification'},
                'criteria':[{'path':['status'],'equals':'ready'}]})
            stages.append({'id':'thermal_run','name':'Execute bounded NPT interface verification','kind':'operation','operation':'run_thermal_verification','depends_on':['thermal_protocol'],
                'input':{},'bindings':{'protocol_id':bind('thermal_protocol')},'criteria':[{'path':['status'],'equals':'completed'},{'path':['equilibration_established'],'equals':False}]})
        program=service.record('computational_program',{'name':'POLYFORGE · audited material-learning and thermal program',
            'objective':'Audit external-style grade/formulation/process/ageing controls, compare fixed grouped baselines, calibrate matched residuals and inspect selected thermal/trajectory computations.',
            'material_ids':materials,'source_ids':[source['id']],'stages':stages})
        ids={'program_id':program['id'],'source_id':source['id'],'material_id':material['id'],'raw_dataset_artifact_id':original['id'],
            'density_artifact_id':density['id'],'trajectory_artifact_id':trajectory['id'],'preparation_id':preparation['id'] if preparation else None}
        service.ledger.append('material_lab_demo',{'demo_key':KEY,'thermal_verification':with_thermal_verification,'ids':ids,'nature':'synthetic',
            'qualification':'NOT_QUALIFIED','production_authorized':False},[program['id']])
        return dict(ids,created=True)
