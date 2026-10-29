"""Bounded JSON worker for installed scientific backends.

This process is isolated from the service environment. It accepts only the
registered operations below, never Python snippets or arbitrary commands.
"""
import base64
import contextlib
import hashlib
import importlib.metadata
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
GMX_ROOT = Path(os.environ.get('POLYFORGE_GROMACS_ROOT', '/workspace/.cache/polyforge-gromacs'))
GMX = GMX_ROOT/'usr/bin/gmx'
GMXLIB = GMX_ROOT/'usr/share/gromacs/top'
MAX_INPUT = 16 * 1024 * 1024
MAX_FILE = 16 * 1024 * 1024
FAILURE_FILES = []


def version(name):
    return importlib.metadata.version(name)


def number(value, name, minimum=None, maximum=None):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
        raise ValueError(f'{name} must be finite numeric')
    if minimum is not None and value<minimum or maximum is not None and value>maximum:
        raise ValueError(f'{name} outside supported bounds')
    return float(value)


def integer(value,name,minimum,maximum):
    if isinstance(value,bool) or not isinstance(value,int) or not minimum<=value<=maximum:
        raise ValueError(f'{name} must be integer in {minimum}..{maximum}')
    return value


def text(data,name,limit=4096):
    value=data.get(name)
    if not isinstance(value,str) or not value.strip() or len(value)>limit:
        raise ValueError(f'{name} must be nonempty text up to {limit} characters')
    return value


def file_output(name, content, media_type='application/octet-stream'):
    if isinstance(content,str):content=content.encode()
    if len(content)>MAX_FILE:raise ValueError('Worker output artifact exceeds16MiB')
    return {'filename':name,'media_type':media_type,'content_base64':base64.b64encode(content).decode()}


def decode_file(data,key):
    value=data.get(key)
    if not isinstance(value,str):raise ValueError(f'{key} retained artifact required')
    try:raw=base64.b64decode(value,validate=True)
    except Exception as exc:raise ValueError(f'{key} invalid binary payload') from exc
    if len(raw)>MAX_FILE:raise ValueError('Worker input artifact exceeds16MiB')
    return raw


def probe(data):
    result=[]
    for name,dist,module,operations in [
        ('PolyMetriX','polymetrix','polymetrix',['describe_polymer']),
        ('PolyConstruct','polyconf','polyconf',['build_polymer']),
        ('COSMolKit','cosmolkit','cosmolkit',['analyze_structure']),
        ('molrs','molcrafts-molrs','molrs',['analyze_trajectory']),
    ]:
        try:
            __import__(module)
            entry={'name':name,'version':version(dist),'installed':True,'registered':True,'operations':list(operations)}
            if name=='PolyConstruct':
                try:
                    import polytop
                    entry['component_versions']={'PolyConf':version('polyconf'),'PolyTop':version('polytop')}
                    entry['operations'].append('build_polymer_topology')
                except ImportError:pass
            result.append(entry)
        except Exception as exc:
            result.append({'name':name,'installed':False,'registered':False,'operations':[], 'reason':str(exc)})
    try:
        r=run_gmx(['--version'],GMX_ROOT,timeout=10)
        revision=next(line.split(':',1)[1].strip() for line in r['stdout'].splitlines() if line.startswith('GROMACS version:'))
        result.append({'name':'GROMACS','version':revision,'installed':True,'registered':True,'operations':['prepare_md','run_md','verify_thermal_npt']})
    except Exception as exc:
        result.append({'name':'GROMACS','installed':False,'registered':False,'operations':[],'reason':str(exc)})
    return {'backends':result}


def describe_polymer(data):
    from polymetrix.featurizers.polymer import Polymer
    from polymetrix.featurizers.chemical_featurizer import MolecularWeight,TopologicalSurfaceArea,NumHBondDonors,NumHBondAcceptors,NumRotatableBonds
    from polymetrix.featurizers.sidechain_backbone_featurizer import FullPolymerFeaturizer
    psmiles=text(data,'psmiles')
    polymer=Polymer.from_psmiles(psmiles)
    if len(polymer.connection_points)!=2:raise ValueError('This adapter requires exactly two pSMILES connection points')
    if polymer.mol.GetNumAtoms()>512:raise ValueError('Polymer fragment exceeds512atoms')
    descriptors=[]
    for name,calculator,unit in [('repeat_fragment_exact_mass',MolecularWeight(),'Da'),('topological_polar_surface_area',TopologicalSurfaceArea(),'angstrom^2'),('h_bond_donors',NumHBondDonors(),'count'),('h_bond_acceptors',NumHBondAcceptors(),'count'),('rotatable_bonds',NumRotatableBonds(),'count')]:
        f=FullPolymerFeaturizer(calculator)
        value=float(f.featurize(polymer)[0])
        if not math.isfinite(value):raise ValueError('Backend returned nonfinite descriptor')
        descriptors.append({'name':name,'value':value,'unit':unit,'backend_label':f.feature_labels()[0]})
    return {'backend':'PolyMetriX','backend_revision':version('polymetrix'),'chemistry_revision':version('rdkit'),
            'psmiles':psmiles,'connection_points':len(polymer.connection_points),'descriptors':descriptors,
            'nature':'prediction','calculation_kind':'structural_descriptors',
            'limitations':['Descriptors characterize the explicit repeat fragment, not a commercial grade or molecular-weight distribution.',
                           'Descriptor differences are not measured mixture compatibility or qualified property predictions.']}


def analyze_structure(data):
    import cosmolkit as ck
    mol=ck.mol_from_smiles(text(data,'smiles'))
    if mol.num_atoms()>256:raise ValueError('Structure exceeds256heavy/explicit atoms')
    seed=integer(data.get('seed',42),'seed',0,2**31-1)
    if not isinstance(data.get('generate_conformer',True),bool):raise ValueError('generate_conformer must be a boolean')
    result={'backend':'COSMolKit','backend_revision':version('cosmolkit'),'canonical_smiles':mol.to_smiles(),
            'atom_count':mol.num_atoms(),'molecular_weight':{'value':mol.molecular_weight(),'unit':'g/mol'},
            'tpsa':{'value':mol.tpsa(),'unit':'angstrom^2'},
            'morgan_on_bits':[int(x) for x in mol.fingerprint_morgan().on_bits()],
            'nature':'prediction','calculation_kind':'molecular_structure','seed':seed,
            'limitations':['Molecular graph and conformer calculations do not establish bulk-polymer or formulation performance.']}
    outputs=[file_output('molecule.svg',mol.with_2d_coordinates().to_svg(width=600,height=400),'image/svg+xml')]
    if data.get('generate_conformer',True):
        params=ck.EmbedParams.etkdg_v3();params.random_seed=seed;params.num_threads=1
        embedded=mol.with_hydrogens().with_3d_conformer(params)
        coords=embedded.coordinates_3d().tolist()
        elements=[str(atom.element()) for atom in embedded.atoms()]
        scene={'schema':'polyforge.molecule_scene/0.1','kind':'molecule','positions':coords,'elements':elements,
               'bonds':[[int(b.begin()),int(b.end())] for b in embedded.bonds()], 'length_unit':'angstrom','unit':'angstrom',
               'nature':'prediction','model_revision':f'COSMolKit/{version("cosmolkit")}', 'seed':seed}
        outputs.append(file_output('molecule-scene.json',json.dumps(scene,allow_nan=False),'application/json'))
        xyz=str(len(coords))+'\nCOSMolKit predicted conformer; coordinates angstrom\n'+'\n'.join(f'{element} {x:.9g} {y:.9g} {z:.9g}' for element,(x,y,z) in zip(elements,coords))+'\n'
        outputs.append(file_output('molecule.xyz',xyz,'chemical/x-xyz'))
        result['conformer_atom_count']=len(coords)
    result['files']=outputs
    return result


def build_polymer(data):
    import numpy as np
    from polyconf.Monomer import Monomer
    from polyconf.Polymer import Polymer
    count=integer(data.get('repeat_count'),'repeat_count',1,64)
    names=data.get('connection_map')
    if not isinstance(names,dict) or set(names)!={'P','Q','R','S'}:raise ValueError('connection_map must declare P,Q,R,S atom names')
    def atom_name(n):
        if not isinstance(n,str) or not re.fullmatch(r'[A-Za-z0-9]{1,4}',n):raise ValueError('Atom names must be1–4alphanumeric characters')
        return n
    names={k:atom_name(v) for k,v in names.items()}
    joins=data.get('joins')
    if not isinstance(joins,list) or not 1<=len(joins)<=4:raise ValueError('joins requires1–4atom-name pairs')
    for pair in joins:
        if not isinstance(pair,list) or len(pair)!=2:raise ValueError('Invalid join pair')
        for n in pair:atom_name(n)
    dummy=data.get('dummy_names',{})
    if not isinstance(dummy,dict) or set(dummy)-{'previous','incoming'}:raise ValueError('Invalid dummy_names')
    for n in dummy.values():atom_name(n)
    with tempfile.TemporaryDirectory(prefix='polyforge-polyconf-') as temp:
        temp=Path(temp)
        start=temp/'start.pdb';start.write_bytes(decode_file(data,'start_content'))
        monomer=temp/'monomer.pdb';monomer.write_bytes(decode_file(data,'monomer_content'))
        end=None
        if data.get('end_content') is not None:
            if count<2:raise ValueError('A chain with an end monomer needs repeat_count>=2')
            end=temp/'end.pdb';end.write_bytes(decode_file(data,'end_content'))
        p=Polymer(Monomer(str(start)))
        additions=[monomer]*(count-1-(1 if end else 0))+([end] if end else [])
        for file in additions:
            incoming=Monomer(str(file));n=p.maxresid();nn=p.newresid()
            if len(p.polymer.atoms)+len(incoming.atoms)>10000:raise ValueError('Constructed geometry exceeds10000atoms')
            p.extend(incoming,n=n,nn=nn,names=names,joins=joins)
            if 'previous' in dummy:p.renamer(n,dummy['previous'])
            if 'incoming' in dummy:p.renamer(nn,dummy['incoming'])
        atoms=p.select_atoms('not name X*')
        positions=atoms.positions
        if not np.all(np.isfinite(positions)):raise ValueError('PolyConf generated nonfinite coordinates; select nondegenerate junction geometry')
        output=temp/'polymer.pdb';atoms.write(str(output))
        try:elements=list(atoms.elements)
        except Exception:elements=['C' for _ in atoms]
        mapping={int(old):new for new,old in enumerate(atoms.indices)}
        try:bonds=[[mapping[int(a)],mapping[int(b)]] for a,b in atoms.bonds.indices if int(a) in mapping and int(b) in mapping]
        except Exception:bonds=[]
        scene={'schema':'polyforge.molecule_scene/0.1','kind':'molecule','positions':positions.tolist(),
               'elements':elements,'bonds':bonds,'length_unit':'angstrom','unit':'angstrom','nature':'prediction',
               'model_revision':'PolyConf/'+version('polyconf')}
        return {'backend':'PolyConstruct/PolyConf','backend_revision':version('polyconf'), 'repeat_count':count,
                'atom_count':len(atoms),'residue_count':len(atoms.residues),'nature':'prediction',
                'coordinate_unit':'angstrom','parameterized':False,
                'limitations':['Constructed coordinate hypothesis only; no force-field topology, relaxation, chemistry validation or physical qualification.',
                               'Dummy atoms named X* are omitted after construction; junction semantics remain explicitly user supplied.',
                               'Supplied PolyConstruct licensing contains GPL/MIT inconsistencies; retain upstream notices.'],
                'files':[file_output('polymer.pdb',output.read_bytes(),'chemical/x-pdb'),
                         file_output('polymer-scene.json',json.dumps(scene,allow_nan=False),'application/json'),
                         file_output('polymer.xyz',str(len(atoms))+'\nPolyConf coordinate hypothesis; angstrom\n'+'\n'.join(f'{e} {x:.9g} {y:.9g} {z:.9g}' for e,(x,y,z) in zip(elements,positions))+'\n','chemical/x-xyz')]}



def build_polymer_topology(data):
    import random
    from polytop.Topology import Topology
    from polytop.Junction import Junction
    from polytop.Monomer import Monomer
    from polytop.Polymer import Polymer
    count=integer(data.get('repeat_count'),'repeat_count',1,64)
    revision=text(data,'force_field_revision',256)
    seed=integer(data.get('seed',42),'seed',0,2**31-1);random.seed(seed)
    fmt=data.get('topology_format','gromos')
    if fmt not in ('gromos','amber','charmm','opls'):raise ValueError('Unsupported topology parameter format')
    junctions=data.get('junctions')
    if not isinstance(junctions,dict) or set(junctions)!={'from','to'}:raise ValueError('Declare from/to junction objects')
    for pair in junctions.values():
        if not isinstance(pair,dict) or set(pair)!={'bonding_atom','leaving_atom'}:raise ValueError('Junction requires bonding_atom and leaving_atom names')
        if any(not isinstance(v,str) or not re.fullmatch(r'[A-Za-z0-9]{1,8}',v) for v in pair.values()):raise ValueError('Unsupported topology atom name')
    raw=decode_file(data,'monomer_content').decode()
    if any(line.lstrip().startswith('#') for line in raw.splitlines()):raise ValueError('Supply expanded monomer parameters; topology preprocessor directives are not expanded')
    with tempfile.TemporaryDirectory(prefix='polyforge-polytop-') as temp:
        temp=Path(temp);source=temp/'monomer.itp';source.write_text(raw)
        top=Topology.from_ITP(str(source),format=fmt)
        if not 1<=len(top.atoms)<=256:raise ValueError('Monomer topology requires1–256atoms')
        original_charge=sum(float(atom.partial_charge) for atom in top.atoms)
        links=[Junction(top.get_atom(pair['bonding_atom']),top.get_atom(pair['leaving_atom']),name=name) for name,pair in junctions.items()]
        monomer=Monomer(top,links);polymer=Polymer(monomer)
        for _ in range(count-1):
            polymer.extend(monomer,from_junction_name='from',to_junction_name='to',keep_charge=True)
            if len(polymer.topology.atoms)>10000:raise ValueError('Polymer topology exceeds10000atoms')
        output=temp/'polymer.itp';polymer.topology.to_ITP(str(output))
        charge=sum(float(atom.partial_charge) for atom in polymer.topology.atoms)
        if not math.isfinite(charge):raise ValueError('Topology returned nonfinite charge')
        return {'backend':'PolyConstruct/PolyTop','backend_revision':version('polytop'),'nature':'prediction',
                'repeat_count':count,'atom_count':len(polymer.topology.atoms),'bond_count':len(polymer.topology.bonds),
                'force_field_revision':revision,'topology_format':fmt,'seed':seed,
                'monomer_charge_e':original_charge,'output_charge_e':charge,'charge_policy':'PolyTop keep_charge=True',
                'limitations':['Topology assembly transfers supplied monomer parameters and explicit junction semantics; it does not establish force-field applicability.',
                               'PolyTop preserves/rebalances charge according to its keep_charge policy; inspect the retained ITP before a scientific simulation.',
                               'Coordinates and atom mapping must be reconciled separately before dynamics.'],
                'files':[file_output('polymer.itp',output.read_bytes(),'text/plain')]}


def analyze_trajectory(data):
    import numpy as np
    from molrs.compute import Msd
    unit=text(data,'length_unit',32);time_unit=text(data,'time_unit',32)
    if unit not in ('nm','angstrom','m') or time_unit not in ('ps','fs','s'):raise ValueError('Explicit supported length/time units required')
    dt=number(data.get('time_step'),'time_step',1e-12,1e12)
    if data.get('unwrapped') is not True:raise ValueError('MSD requires explicitly unwrapped positions; wrapped trajectories are not silently converted')
    raw=decode_file(data,'trajectory_content')
    fmt=data.get('format','json')
    if fmt=='json':
        payload=json.loads(raw)
        positions=np.asarray(payload.get('positions'),dtype=float)
    elif fmt=='trr':
        import molrs
        reader=molrs.io.trr.TrrReader(raw)
        frames=[]
        for i,frame in enumerate(reader):
            if i>=200:raise ValueError('Trajectory exceeds200frames')
            atoms=frame['atoms']
            coords=np.column_stack([np.asarray(atoms[key],dtype=float) for key in ('x','y','z')])
            frames.append(coords)
        positions=np.asarray(frames,dtype=float)
        if unit!='nm':raise ValueError('GROMACS TRR adapter reports native positions in nm')
    else:raise ValueError('Trajectory format must be json or trr')
    if positions.ndim!=3 or positions.shape[2]!=3 or not 2<=len(positions)<=200 or positions.shape[1]<1 or positions.shape[1]>5000 or positions.shape[0]*positions.shape[1]>100000 or not np.all(np.isfinite(positions)):
        raise ValueError('Trajectory requires2–200finite(N,3) frames and at most100000atom-frames')
    max_lag=integer(data.get('max_lag',min(50,len(positions)-1)),'max_lag',1,len(positions)-1)
    acc=Msd(max_lag).accumulator()
    for frame in positions:acc.push(frame,dt=dt)
    result=acc.finish()
    curve={'lag_times':result.lag_times.tolist(),'mean_squared_displacement':result.values[:,0].tolist(),
           'time_unit':time_unit,'value_unit':unit+'^2'}
    return {'backend':'molrs','backend_revision':version('molcrafts-molrs'),'nature':'prediction',
            'frame_count':int(positions.shape[0]),'atom_count':int(positions.shape[1]),'time_step':dt,
            'curve':curve,'max_lag':max_lag,
            'limitations':['MSD uses supplied unwrapped coordinates and caller-declared sample interval; no diffusion coefficient or bulk-property qualification is inferred.'],
            'files':[file_output('msd.json',json.dumps(curve,allow_nan=False),'application/json')]}


def gmx_env():
    env=os.environ.copy();env['LD_LIBRARY_PATH']=str(GMX_ROOT/'usr/lib/x86_64-linux-gnu')
    env['GMXLIB']=str(GMXLIB);env['OMP_NUM_THREADS']='1'
    return env


def run_gmx(args, cwd, timeout=60, stdin=None):
    if not GMX.is_file():raise ValueError('GROMACS executable unavailable; run scripts/setup-scientific.sh')
    run=subprocess.run([str(GMX),*args],cwd=str(cwd),env=gmx_env(),capture_output=True,text=True,timeout=timeout,input=stdin)
    if run.returncode:
        FAILURE_FILES.append(file_output('solver-failure.json',json.dumps({'arguments':args,'exit_code':run.returncode,'stdout':run.stdout,'stderr':run.stderr}),'application/json'))
        raise RuntimeError('GROMACS command failed: '+run.stderr[-5000:])
    return {'stdout':run.stdout,'stderr':run.stderr,'exit_code':run.returncode,'arguments':args}


def gmx_revision():
    run=run_gmx(['--version'],GMX_ROOT,10)
    return next(line.split(':',1)[1].strip() for line in run['stdout'].splitlines() if line.startswith('GROMACS version:'))


def prepare_md(data):
    steps=integer(data.get('steps',10),'steps',1,1000)
    dt=number(data.get('dt_ps',.002),'dt_ps',.0001,.002)
    seed=integer(data.get('seed',42),'seed',0,2**31-1)
    preset=data.get('preset','spc_water_smoke')
    with tempfile.TemporaryDirectory(prefix='polyforge-grompp-') as temp:
        temp=Path(temp)
        if preset=='spc_water_smoke':
            coordinates=(GMXLIB/'spc216.gro').read_bytes()
            topology=b'#include "amber99sb-ildn.ff/forcefield.itp"\n#include "amber99sb-ildn.ff/spc.itp"\n[ system ]\nSPC water numerical integration reference\n[ molecules ]\nSOL 216\n'
            scope='SPC water runtime/reference calculation only, not a polymer model'
        elif preset=='provided_topology':
            coordinates=decode_file(data,'coordinates_content');topology=decode_file(data,'topology_content')
            lines=coordinates.decode().splitlines();count=int(lines[1])
            if not 1<=count<=5000:raise ValueError('MD coordinates must contain1–5000atoms')
            top=topology.decode()
            for line in top.splitlines():
                if not line.lstrip().startswith('#'):continue
                directive=re.fullmatch(r'\s*#include\s+"([A-Za-z0-9_.+-]+\.ff/[A-Za-z0-9_.+-]+\.itp)"\s*(?:;[^\r\n]*)?',line)
                if not directive:raise ValueError('Topology directives must be single-line includes of installed force-field .itp files')
                path=directive.group(1)
                if not (GMXLIB/path).is_file():raise ValueError('Referenced installed force-field include is unavailable')
            scope=text(data,'force_field_revision',256)
        else:raise ValueError('Unknown preparation preset')
        (temp/'input.gro').write_bytes(coordinates);(temp/'topol.top').write_bytes(topology)
        mdp=f'''integrator = md
nsteps = {steps}
dt = {dt}
nstxout = 1
nstvout = 0
nstfout = 0
nstenergy = 1
nstlog = 1
cutoff-scheme = Verlet
nstlist = 1
rlist = 0.8
coulombtype = Cut-off
rcoulomb = 0.8
vdwtype = Cut-off
rvdw = 0.8
pbc = xyz
constraints = h-bonds
gen-vel = yes
gen-temp = 300
gen-seed = {seed}
tcoupl = no
pcoupl = no
'''
        (temp/'run.mdp').write_text(mdp)
        log=run_gmx(['grompp','-f','run.mdp','-c','input.gro','-p','topol.top','-o','run.tpr','-po','processed.mdp'],temp)
        return {'backend':'GROMACS','backend_revision':gmx_revision(),'nature':'simulation','status':'prepared',
                'preset':preset,'scope':scope,'steps':steps,'dt_ps':dt,'seed':seed,
                'limitations':['Short bounded fixed-connectivity MD calculation; no reactive cure, polymer force-field validation or production prediction.',
                               'No thermostat or barostat in this bounded NVE integration template.'],
                'files':[file_output('run.tpr',(temp/'run.tpr').read_bytes()),file_output('coordinates.gro',coordinates),
                         file_output('topology.top',topology,'text/plain'),file_output('run.mdp',mdp,'text/plain'),
                         file_output('grompp.log',json.dumps(log),'application/json')]}



def thermal_npt_deck(temp,pressure,compressibility,steps,dt,seed,continuation):
    return f'''integrator = md
nsteps = {steps}
dt = {dt:.12g}
nstxout = 1
nstvout = 0
nstfout = 0
nstenergy = 1
nstlog = 1
cutoff-scheme = Verlet
nstlist = 1
rlist = 0.8
coulombtype = Cut-off
rcoulomb = 0.8
vdwtype = Cut-off
rvdw = 0.8
pbc = xyz
constraints = h-bonds
continuation = {'yes' if continuation else 'no'}
gen-vel = {'no' if continuation else 'yes'}
gen-temp = {temp:.12g}
gen-seed = {seed}
ld-seed = {seed}
tcoupl = v-rescale
tc-grps = System
tau-t = 0.1
ref-t = {temp:.12g}
pcoupl = c-rescale
pcoupltype = isotropic
tau-p = 5
ref-p = {pressure:.12g}
compressibility = {compressibility:.12g}
'''


def verify_thermal_npt(data):
    """Small explicit NPT runtime check, never an equilibrated property campaign."""
    allowed={'coordinates_content','topology_content','schedule','pressure_bar','compressibility_per_bar','dt_ps','seed','deck_sha256s'}
    if set(data)-allowed:raise ValueError('Unsupported thermal verification fields')
    schedule=data.get('schedule')
    if not isinstance(schedule,list) or not 1<=len(schedule)<=3:raise ValueError('Thermal verification supports1–3phases')
    phases=[]
    for phase in schedule:
        if not isinstance(phase,dict) or set(phase)!={'temperature_K','steps'}:raise ValueError('Thermal phase requires temperature_K and steps')
        phases.append({'temperature_K':number(phase['temperature_K'],'Temperature',1,1500),'steps':integer(phase['steps'],'steps',1,250)})
    if sum(p['steps'] for p in phases)>500:raise ValueError('Thermal verification exceeds500totalsteps')
    pressure=number(data.get('pressure_bar'),'Pressure',1e-6,10000)
    compressibility=number(data.get('compressibility_per_bar'),'Compressibility',1e-12,.1)
    dt=number(data.get('dt_ps'),'Timestep',.0001,.002);seed=integer(data.get('seed'),'Seed',0,2**31-1)
    digests=data.get('deck_sha256s')
    if not isinstance(digests,list) or len(digests)!=len(phases):raise ValueError('Every thermal deck needs its frozen SHA-256')
    coordinates=decode_file(data,'coordinates_content');topology=decode_file(data,'topology_content')
    lines=coordinates.decode().splitlines()
    if len(lines)<3:raise ValueError('Thermal verification requires GRO coordinates')
    count=int(lines[1])
    if not 1<=count<=5000 or len(lines)!=count+3:raise ValueError('Thermal verification requires1–5000consistent GRO atoms')
    top=topology.decode()
    for line in top.splitlines():
        if not line.lstrip().startswith('#'):continue
        include=re.fullmatch(r'\s*#include\s+"([A-Za-z0-9_.+-]+\.ff/[A-Za-z0-9_.+-]+\.itp)"\s*(?:;[^\r\n]*)?',line)
        if not include or not (GMXLIB/include.group(1)).is_file():raise ValueError('Thermal topology directives require available installed force-field includes')
    decks=[]
    for index,phase in enumerate(phases):
        deck=thermal_npt_deck(phase['temperature_K'],pressure,compressibility,phase['steps'],dt,seed,index>0)
        if hashlib.sha256(deck.encode()).hexdigest()!=digests[index]:raise ValueError('Thermal deck differs from its frozen protocol digest')
        decks.append(deck)
    with tempfile.TemporaryDirectory(prefix='polyforge-thermal-npt-') as temp:
        temp=Path(temp);(temp/'input.gro').write_bytes(coordinates);(temp/'topol.top').write_bytes(topology)
        outputs=[file_output('thermal-input.gro',coordinates),file_output('thermal-topology.top',topology,'text/plain')]
        density_rows=['phase,time_ps,target_temperature_K,density_kg_m3'];summary=[]
        previous='input.gro'
        for index,(phase,deck) in enumerate(zip(phases,decks)):
            stem=f'phase-{index:02}';(temp/(stem+'.mdp')).write_text(deck)
            command=['grompp','-f',stem+'.mdp','-c',previous,'-p','topol.top','-o',stem+'.tpr','-po',stem+'-processed.mdp']
            if index and (temp/(f'phase-{index-1:02}.cpt')).is_file():command.extend(['-t',f'phase-{index-1:02}.cpt'])
            prep=run_gmx(command,temp,20)
            run=run_gmx(['mdrun','-s',stem+'.tpr','-deffnm',stem,'-nt','1','-nb','cpu','-pin','off'],temp,25)
            for suffix in ('.gro','.trr','.edr','.log'):
                if not (temp/(stem+suffix)).is_file():raise RuntimeError('NPT verification ended without required output '+stem+suffix)
            energy=run_gmx(['energy','-f',stem+'.edr','-o',stem+'-density.xvg'],temp,10,stdin='Density\n0\n')
            density_file=temp/(stem+'-density.xvg');values=[]
            if not density_file.is_file():raise RuntimeError('Density extraction did not produce its retained output')
            for line in density_file.read_text().splitlines():
                if not line.strip() or line.startswith(('#','@')):continue
                fields=line.split()
                if len(fields)<2:raise RuntimeError('Malformed density output')
                time_ps=number(float(fields[0]),'Density source time');rho=number(float(fields[1]),'Density',1e-12)
                values.append((time_ps,rho));density_rows.append(f'{index},{time_ps:.12g},{phase["temperature_K"]:.12g},{rho:.12g}')
            if not values:raise RuntimeError('Density output contains no actual samples')
            summary.append({'phase':index,**phase,'sample_count':len(values),'source_time_range_ps':[values[0][0],values[-1][0]],
                            'density_range_kg_m3':[min(rho for _,rho in values),max(rho for _,rho in values)]})
            outputs.append(file_output(stem+'-commands.json',json.dumps({'grompp':prep,'mdrun':run,'energy':energy}),'application/json'))
            for suffix in ('.mdp','-processed.mdp','.tpr','.gro','.trr','.edr','.log','-density.xvg'):
                outputs.append(file_output(stem+suffix,(temp/(stem+suffix)).read_bytes(),'text/plain' if suffix in ('.mdp','-processed.mdp','.log','-density.xvg') else 'application/octet-stream'))
            previous=stem+'.gro'
        outputs.append(file_output('thermal-density.csv','\n'.join(density_rows)+'\n','text/csv'))
        unwrap=run_gmx(['trjconv','-s',stem+'.tpr','-f',stem+'.trr','-o','thermal-unwrapped.trr','-pbc','nojump'],temp,15,stdin='0\n')
        outputs.append(file_output('thermal-unwrapping.json',json.dumps(unwrap),'application/json'))
        outputs.append(file_output('thermal-unwrapped.trr',(temp/'thermal-unwrapped.trr').read_bytes()))
        preview_status='unavailable';preview_reason=None
        try:
            preview=trajectory_preview(temp/'thermal-unwrapped.trr',None)
            file=file_output('thermal-trajectory-preview.json',json.dumps(preview,allow_nan=False),'application/json')
            file['source_filename']='thermal-unwrapped.trr';outputs.append(file);preview_status='retained'
        except Exception as exc:preview_reason=str(exc)
        return {'backend':'GROMACS','backend_revision':gmx_revision(),'operation':'verify_thermal_npt','status':'completed','nature':'simulation',
            'phase_results':summary,'atom_count':count,'total_steps':sum(p['steps'] for p in phases),'dt_ps':dt,'seed':seed,
            'ensemble':'NPT','thermostat':'v-rescale','barostat':'c-rescale','equilibration_established':False,
            'trajectory_unwrapped':True,'unwrapping_method':'GROMACS trjconv -pbc nojump','preview_status':preview_status,'preview_reason':preview_reason,
            'limitations':['Bounded numerical NPT verification only; no equilibrated density, Tg, diffusivity or polymer qualification is established.',
                           'Coordinates/topology/force-field applicability remain explicitly scoped by the retained protocol.'],
            'files':outputs}


def trajectory_preview(path,preset):
    import molrs
    import numpy as np
    reader=molrs.io.trr.TrrReader(path)
    if len(reader)<2:raise ValueError('Trajectory does not contain two time-resolved frames')
    atom_count=reader[0]['atoms'].n_rows
    preview_atoms=min(atom_count,2000)
    limit=min(len(reader),120,max(2,100000//max(preview_atoms,1)))
    indices=sorted(set(int(round(x)) for x in np.linspace(0,len(reader)-1,limit)))
    frames=[]
    for index in indices:
        frame=reader[index];atoms=frame['atoms']
        if atoms.n_rows!=atom_count:raise ValueError('Trajectory atom count changes between frames')
        positions=np.column_stack([np.asarray(atoms[key],dtype=float)[:preview_atoms] for key in ('x','y','z')])
        if not np.all(np.isfinite(positions)):raise ValueError('Nonfinite coordinates in preview frame')
        time_ps=number(frame.meta.get('time'),'TRR source time')
        frames.append({'positions':positions.tolist(),'time_s':time_ps*1e-12,
                       'source_time_ps':time_ps,'source_step':frame.meta.get('step')})
    if any(b['time_s']<=a['time_s'] for a,b in zip(frames,frames[1:])):raise ValueError('TRR times are not strictly increasing')
    preview={'schema':'polyforge.trajectory_preview/0.1','kind':'trajectory','frames':frames,
             'unit':'nm','nature':'simulation','source_format':'GROMACS TRR','time_source':'TRR frame.meta.time in ps, converted to seconds',
             'source_frame_count':len(reader),'source_atom_count':atom_count,'selected_frame_indices':indices,
             'atom_indices':list(range(preview_atoms)),'downsampled':len(indices)<len(reader) or preview_atoms<atom_count,
             'unwrapped':True,'unwrapping_method':'GROMACS trjconv -pbc nojump',
             'parser_revision':'molrs/'+version('molcrafts-molrs')}
    if preset=='spc_water_smoke' and atom_count==648:
        preview['elements']=(['O','H','H']*216)[:preview_atoms]
        preview['bonds']=[[i,i+j] for i in range(0,preview_atoms,3) for j in (1,2) if i+j<preview_atoms]
    return preview


def run_md(data):
    with tempfile.TemporaryDirectory(prefix='polyforge-mdrun-') as temp:
        temp=Path(temp);(temp/'input.tpr').write_bytes(decode_file(data,'tpr_content'))
        log=run_gmx(['mdrun','-s','input.tpr','-deffnm','result','-nt','1','-nb','cpu','-pin','off'],temp,90)
        unwrap=run_gmx(['trjconv','-s','input.tpr','-f','result.trr','-o','unwrapped.trr','-pbc','nojump'],temp,30,stdin='0\n')
        files=[file_output('mdrun-output.json',json.dumps(log),'application/json'),
               file_output('trjconv-output.json',json.dumps(unwrap),'application/json')]
        for name in ['result.gro','result.trr','result.edr','result.log','unwrapped.trr']:
            path=temp/name
            if path.is_file():files.append(file_output(name,path.read_bytes()))
        if not (temp/'result.gro').is_file() or not (temp/'result.trr').is_file():raise RuntimeError('GROMACS completed without expected coordinate/trajectory outputs')
        preview_status='unavailable';preview_reason=None
        try:
            preview=trajectory_preview(temp/'unwrapped.trr',data.get('preset'))
            file=file_output('trajectory-preview.json',json.dumps(preview,allow_nan=False),'application/json')
            file['source_filename']='unwrapped.trr';files.append(file);preview_status='retained'
        except Exception as exc:preview_reason=str(exc)
        return {'backend':'GROMACS','backend_revision':gmx_revision(),'nature':'simulation','status':'completed',
                'files':files,'preview_status':preview_status,'preview_reason':preview_reason,'trajectory_unwrapped':True,'unwrapping_method':'GROMACS trjconv -pbc nojump',
                'limitations':['A completed numerical integration is not material-model validation or product qualification.']}


OPERATIONS={'probe':probe,'describe_polymer':describe_polymer,'analyze_structure':analyze_structure,
            'build_polymer':build_polymer,'build_polymer_topology':build_polymer_topology,'analyze_trajectory':analyze_trajectory,'prepare_md':prepare_md,'run_md':run_md,
            'verify_thermal_npt':verify_thermal_npt}


def main():
    try:
        raw=sys.stdin.buffer.read(MAX_INPUT+1)
        if len(raw)>MAX_INPUT:raise ValueError('Worker request exceeds16MiB')
        request=json.loads(raw)
        if not isinstance(request,dict) or request.get('operation') not in OPERATIONS:raise ValueError('Unregistered scientific worker operation')
        data=request.get('input',{})
        if not isinstance(data,dict):raise ValueError('Scientific worker input must be an object')
        with contextlib.redirect_stdout(sys.stderr):result=OPERATIONS[request['operation']](data)
        result['worker_revision']=version('polyforge-scientific-worker')
        result['worker_code_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        print(json.dumps({'ok':True,'result':result},allow_nan=False,separators=(',',':')))
    except Exception as exc:
        print(json.dumps({'ok':False,'error':str(exc),'error_type':type(exc).__name__,'files':FAILURE_FILES},allow_nan=False))
        raise SystemExit(1)


if __name__=='__main__':main()
