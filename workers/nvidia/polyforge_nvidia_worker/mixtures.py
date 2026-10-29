"""Actual bounded multicomponent FENE/WCA LAMMPS reference, in reduced units.

Species labels are declared coarse-grained components, not chemical identities.
No caller deck, force-field code, mixing rule or engineering-property inference.
"""
from copy import deepcopy
import ctypes
import hashlib
from importlib.metadata import version
import math
from pathlib import Path
import re
import sys
import time


SCHEMA = 'polyforge.mixture_md/0.1'
UNITS = {'position':'LJ_sigma','time':'LJ_tau','mass':'LJ_mass','energy':'LJ_epsilon',
         'temperature':'LJ_epsilon/kB','pressure':'LJ_epsilon/sigma3'}
FLAGS = {'nature':'simulation','equilibration_established':False,'engineering_property_inference':False,
         'physical_qualification_established':False,'machine_write_enabled':False}
LIMITATIONS = [
    'Declared coarse-grained species and a generated dilute initial configuration; no chemical atom, grade or force-field mapping.',
    'Filler means unbonded point beads, not a resolved fibre, rigid inclusion or calibrated composite.',
    'Reduced units have no inferred physical mapping; short trajectories do not establish equilibration.',
    'No viscosity, diffusion coefficient, strength, thermal material value, crystallization or moulding prediction.',
    'CPU reference only; no CUDA/Kokkos, real-time or performance multiplier claim.',
]


def _object(value, name, fields):
    if not isinstance(value,dict) or set(value)!=set(fields):
        raise ValueError(name+' requires its exact fixed fields')
    return value


def _number(value, name, low, high):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not low<=value<=high:
        raise ValueError(name+' is outside its finite reduced-unit bounds')
    return float(value)


def _integer(value, name, low, high):
    if type(value) is not int or not low<=value<=high:
        raise ValueError(name+' requires a bounded integer')
    return value


def _id(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,31}',value):
        raise ValueError('Species IDs require safe bounded identifiers')
    return value


def validate_input(data):
    fields={'species','interactions','steps','save_every','dt_tau','temperature_reduced','seed','device'}
    _object(data,'Mixture MD input',fields)
    if data['device']!='cpu':
        raise ValueError('The mixture reference supports CPU only; CUDA/Kokkos is not bound')
    original=data['species']
    if not isinstance(original,list) or not 1<=len(original)<=4:
        raise ValueError('Mixture needs 1..4 explicit species')
    species=[];seen=set();count=0
    for raw in original:
        if not isinstance(raw,dict) or raw.get('role') not in ('polymer','filler'):
            raise ValueError('Species role must be polymer or filler')
        fields={'id','role','mass_reduced'}|({'chains','beads_per_chain'} if raw['role']=='polymer' else {'count'})
        _object(raw,'Mixture species',fields)
        identity=_id(raw['id'])
        if identity in seen:
            raise ValueError('Mixture species IDs must be unique')
        seen.add(identity)
        item=deepcopy(raw)
        item['mass_reduced']=_number(raw['mass_reduced'],'mass_reduced',.1,100.)
        if raw['role']=='polymer':
            _integer(raw['chains'],'chains',1,4)
            _integer(raw['beads_per_chain'],'beads_per_chain',2,16)
            count+=raw['chains']*raw['beads_per_chain']
        else:
            count+=_integer(raw['count'],'filler count',1,32)
        species.append(item)
    if not any(item['role']=='polymer' for item in species) or count>128:
        raise ValueError('Mixture requires a polymer and at most128 total beads')
    interactions=data['interactions']
    if not isinstance(interactions,list) or len(interactions)!=len(species)*(len(species)+1)//2:
        raise ValueError('Declare every unordered pair interaction, including diagonals')
    order={item['id']:i for i,item in enumerate(species)}
    pairs={}
    for pair in interactions:
        _object(pair,'Pair interaction',{'species_a','species_b','epsilon_reduced','sigma_reduced'})
        a,b=_id(pair['species_a']),_id(pair['species_b'])
        if a not in order or b not in order:
            raise ValueError('Pair interaction names an undeclared species')
        a,b=sorted((a,b),key=order.__getitem__)
        if (a,b) in pairs:
            raise ValueError('Duplicate unordered pair interaction')
        pairs[a,b]={'species_a':a,'species_b':b,
            'epsilon_reduced':_number(pair['epsilon_reduced'],'epsilon_reduced',.1,10.),
            'sigma_reduced':_number(pair['sigma_reduced'],'sigma_reduced',.5,3.)}
    if set(pairs)!={(a['id'],b['id']) for i,a in enumerate(species) for b in species[i:]}:
        raise ValueError('Mixture pair table is incomplete')
    steps=_integer(data['steps'],'steps',1,2000)
    stride=_integer(data['save_every'],'save_every',1,steps)
    if math.ceil(steps/stride)+1>257:
        raise ValueError('Mixture exceeds257 saved frames')
    dt=_number(data['dt_tau'],'dt_tau',1e-5,.005)
    temperature=_number(data['temperature_reduced'],'temperature_reduced',.05,2.)
    seed=_integer(data['seed'],'seed',1,899999999)
    mass={item['id']:item['mass_reduced'] for item in species}
    ratio=max(dt*math.sqrt(pair['epsilon_reduced']/(min(mass[a],mass[b])*pair['sigma_reduced']**2))
              for (a,b),pair in pairs.items())
    if ratio>.005*(1.+1e-12):
        raise ValueError('Mixture timestep exceeds the conservative mass/interaction scaled reference bound')
    return {'species':species,'interactions':[pairs[key] for key in sorted(pairs,key=lambda key:(order[key[0]],order[key[1]]))],
            'steps':steps,'save_every':stride,'dt_tau':dt,'temperature_reduced':temperature,'seed':seed,'device':'cpu'},ratio


def _layout(config):
    species=config['species'];pairs={(p['species_a'],p['species_b']):p for p in config['interactions']}
    largest=max(p['sigma_reduced'] for p in pairs.values())
    objects=[]
    for index,item in enumerate(species):
        total=item['chains'] if item['role']=='polymer' else item['count']
        for local in range(total):
            objects.append((index,item,local))
    side=math.ceil(math.sqrt(len(objects)))
    gap=3.*largest
    extent=max((item.get('beads_per_chain',1)-1)*.97*pairs[item['id'],item['id']]['sigma_reduced'] for item in species)
    length=max(extent+6.*largest,(side+2)*gap,8.*largest)
    first=next(index for index,(_,item,_) in enumerate(objects) if item['role']=='polymer')
    first_item=objects[first][1]
    special=next((index for index,(_,item,_) in enumerate(objects) if item['id']!=first_item['id']),None)
    origin=[length-.4*pairs[first_item['id'],first_item['id']]['sigma_reduced'],gap*(first//side+1),gap*(first%side+1)]
    types=[];identities=[];masses=[];positions=[];groups=[];bonds=[];bond_types=[]
    polymer_types={item['id']:index+1 for index,item in enumerate(item for item in species if item['role']=='polymer')}
    for object_index,(type_index,item,local) in enumerate(objects):
        start=[2.*largest,gap*(object_index//side+1),gap*(object_index%side+1)]
        if object_index==first:
            start=origin[:]
        elif object_index==special:
            key=tuple(sorted((first_item['id'],item['id']),key=lambda v:next(i for i,s in enumerate(species) if s['id']==v)))
            start=[origin[0],origin[1]+.99*pairs[key]['sigma_reduced'],origin[2]]
        amount=item['beads_per_chain'] if item['role']=='polymer' else 1
        spacing=.97*pairs[item['id'],item['id']]['sigma_reduced']
        indices=[]
        for local_bead in range(amount):
            indices.append(len(positions))
            positions.append([start[0]+local_bead*spacing,start[1],start[2]])
            types.append(type_index+1);identities.append(item['id']);masses.append(item['mass_reduced'])
        if item['role']=='polymer':
            groups.append({'id':item['id']+':chain'+str(local+1),'species_id':item['id'],'atom_indices':indices})
            for a,b in zip(indices,indices[1:]):
                bonds.append([a,b]);bond_types.append(polymer_types[item['id']])
    return length,positions,types,identities,masses,groups,bonds,bond_types,polymer_types


def run_mixture(data):
    config,ratio=validate_input(data)
    mpi=Path(sys.prefix)/'lib/libmpi.so.12'
    if not mpi.is_file():
        raise ValueError('Pinned MPICH library missing; run scripts/setup-nvidia.sh')
    ctypes.CDLL(str(mpi),mode=ctypes.RTLD_GLOBAL)
    from lammps import lammps
    import numpy as np
    length,initial,types,identities,masses,groups,bonds,bond_types,polymer_types=_layout(config)
    count=len(initial);species=config['species'];by_id={item['id']:i+1 for i,item in enumerate(species)}
    commands=['units lj','atom_style bond','atom_modify map array','boundary p p p',
        f'region reference_box block 0 {length:.17g} 0 {length:.17g} 0 {length:.17g}',
        f'create_box {len(species)} reference_box bond/types {len(polymer_types)} extra/bond/per/atom 2 extra/special/per/atom 6']
    for index,(point,atom_type) in enumerate(zip(initial,types),1):
        images=[math.floor(value/length) for value in point]
        wrapped=[value-image*length for value,image in zip(point,images)]
        commands.append(f'create_atoms {atom_type} single '+' '.join(format(value,'.17g') for value in wrapped)+' units box')
        commands.append(f'set atom {index} image '+' '.join(str(image) for image in images))
    for index,item in enumerate(species,1):
        commands.append(f'mass {index} {item["mass_reduced"]:.17g}')
    cutoff=max(2.**(1./6.)*pair['sigma_reduced'] for pair in config['interactions'])
    commands+= [f'pair_style lj/cut {cutoff:.17g}','pair_modify shift yes','bond_style fene','special_bonds fene']
    for pair in config['interactions']:
        a,b=pair['species_a'],pair['species_b'];epsilon,sigma=pair['epsilon_reduced'],pair['sigma_reduced']
        commands.append(f'pair_coeff {by_id[a]} {by_id[b]} {epsilon:.17g} {sigma:.17g} {2.**(1./6.)*sigma:.17g}')
        if a==b and a in polymer_types:
            commands.append(f'bond_coeff {polymer_types[a]} {30.*epsilon/sigma**2:.17g} {1.5*sigma:.17g} {epsilon:.17g} {sigma:.17g}')
    for (a,b),bond_type in zip(bonds,bond_types):
        commands.append(f'create_bonds single/bond {bond_type} {a+1} {b+1}')
    temperature=config['temperature_reduced'];seed=config['seed']
    commands+=['neighbor 0.3 bin','neigh_modify every 1 delay 0 check yes',
        f'velocity all create {temperature:.17g} {seed} mom yes rot no dist gaussian',
        f'fix thermostat all langevin {temperature:.17g} {temperature:.17g} 1 {seed+1} zero yes','fix integration all nve',
        f'timestep {config["dt_tau"]:.17g}','thermo_style custom step temp pe ke etotal press pxy pxz pyz','thermo_modify norm yes','run 0']
    engine=lammps(cmdargs=['-log','none','-screen','none','-nocite'])
    frames=[];observables=[];started=time.perf_counter()
    try:
        engine.commands_list(commands)
        def capture(step):
            raw=np.ctypeslib.as_array(engine.gather_atoms('x',1,3),shape=(count*3,)).reshape(count,3).copy()
            raw_images=np.ctypeslib.as_array(engine.gather_atoms('image',0,3),shape=(count*3,)).reshape(count,3).copy()
            unwrapped=raw+raw_images*length
            images=np.floor(unwrapped/length).astype(np.int64)
            wrapped=unwrapped-images*length
            thermo={name:float(engine.get_thermo(name)) for name in ('temp','pe','ke','etotal','press','pxy','pxz','pyz')}
            if not np.isfinite(raw).all() or not np.isfinite(unwrapped).all() or not all(math.isfinite(value) for value in thermo.values()):
                raise ValueError('Mixture LAMMPS reference produced nonfinite output')
            frames.append({'step':step,'time_tau':step*config['dt_tau'],'positions_sigma':wrapped.tolist(),
                'unwrapped_positions_sigma':unwrapped.tolist(),'image_flags':images.tolist(),
                'lammps_positions_sigma':raw.tolist(),'lammps_image_flags':raw_images.tolist()})
            observables.append(dict(step=step,**thermo))
        capture(0)
        for step in range(config['save_every'],config['steps']+config['save_every'],config['save_every']):
            end=min(step,config['steps']);advance=end-frames[-1]['step']
            command=f'run {advance} post no'
            engine.command(command);commands.append(command);capture(end)
        backend_version=engine.version();kokkos=bool(engine.has_package('KOKKOS'))
    finally:
        engine.close()
    diagonals={pair['species_a']:pair for pair in config['interactions'] if pair['species_a']==pair['species_b']}
    maximum_ratio=0.;maximum_length=0.
    for frame in frames:
        xyz=frame['unwrapped_positions_sigma']
        for a,b in bonds:
            distance=math.dist(xyz[a],xyz[b]);limit=1.5*diagonals[identities[a]]['sigma_reduced']
            maximum_length=max(maximum_length,distance);maximum_ratio=max(maximum_ratio,distance/limit)
    if maximum_ratio>=1.:
        raise ValueError('Mixture saved bond exceeded its species FENE extension limit')
    return {'schema':SCHEMA,'status':'completed','backend':'LAMMPS','backend_version':backend_version,'device':'cpu',
        'input_snapshot':config,'atom_count':count,'atom_ids':list(range(1,count+1)),
        'species_ids':identities,'type_ids':types,'atom_masses_reduced':masses,'chain_groups':groups,'bonds':bonds,
        'cell_sigma':[[length,0.,0.],[0.,length,0.],[0.,0.,length]],'pbc':[True,True,True],
        'frames':frames,'observables':observables,'units':dict(UNITS),
        'observable_normalization':'pe/ke/etotal are per-bead epsilon; press/pxy/pxz/pyz are intensive reduced pressures.',
        'coordinate_basis':'True unwrapped = literal LAMMPS gathered x plus unpacked actual image flags times fixed box; canonical wrapped/image arrays derived algebraically.',
        'model':{'name':'Explicit multicomponent FENE/WCA reference','bond':'Per polymer diagonal: K=30*epsilon/sigma^2, R0=1.5*sigma plus bonded WCA',
            'nonbonded':'Every unordered WCA pair declared explicitly; no mixing-rule defaults','thermostat':'Langevin damping1tau, NVE integration, zero net thermostat force',
            'initialization':'Generated dilute straight chains; with multiple species one unlike object is in a WCA contact; a chain crosses the periodic x face.'},
        'lammps_commands':commands,'mpi_runtime':{'package':'mpich','version':version('mpich'),
            'library_sha256':hashlib.sha256(mpi.read_bytes()).hexdigest()},
        'kokkos_installed':kokkos,'kokkos_enabled':False,'elapsed_s':time.perf_counter()-started,
        'validation':{'finite':True,'max_saved_bond_length_sigma':maximum_length,
            'max_saved_fene_extension_ratio':maximum_ratio,'scaled_timestep_screen':ratio,
            'unwrapped_basis':'actual_lammps_image_flags','equilibration_test_performed':False},
        **FLAGS,'limitations':list(LIMITATIONS)}


def analyze_mixture(data):
    from .trajectory_metrics import analyze
    return analyze(data)
