"""Bounded coarse-grained MD and actual ALCHEMI neighbour references.

The Kremer–Grest beads use reduced LJ units. They are not chemical atoms or a
calibrated polymer grade; neither geometry nor neighbour lists imply rheology.
"""
import ctypes
import hashlib
from importlib.metadata import version
import math
from pathlib import Path
import sys
import time


def number(value,name,lo,hi):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not lo<=value<=hi:
        raise ValueError(name+' is outside its finite reference domain')
    return float(value)


def integer(value,name,lo,hi):
    if isinstance(value,bool) or not isinstance(value,int) or not lo<=value<=hi:raise ValueError(name+' must be a bounded integer')
    return value


def run_polymer(data):
    if not isinstance(data,dict) or set(data)-{'chains','beads_per_chain','steps','save_every','dt_tau','temperature_reduced','seed','device'}:
        raise ValueError('Unsupported coarse-grained MD fields')
    if data.get('device','cpu')!='cpu':raise ValueError('The pinned LAMMPS reference profile supports CPU only; CUDA/Kokkos is not bound')
    chains=integer(data.get('chains',2),'chains',1,4);beads=integer(data.get('beads_per_chain',8),'beads_per_chain',2,16)
    steps=integer(data.get('steps',100),'steps',1,2000);stride=integer(data.get('save_every',10),'save_every',1,steps)
    if math.ceil(steps/stride)+1>257:raise ValueError('MD reference exceeds257 saved frames')
    dt=number(data.get('dt_tau',.002),'dt_tau',1e-5,.005)
    temperature=number(data.get('temperature_reduced',.5),'temperature_reduced',.05,2.)
    seed=integer(data.get('seed',42),'seed',1,899999999)
    # Exact selected MPI runtime, rather than another machine-wide MPI ABI.
    mpi=Path(sys.prefix)/'lib/libmpi.so.12'
    if not mpi.is_file():raise ValueError('Pinned MPICH library missing; rerun scripts/setup-nvidia.sh')
    ctypes.CDLL(str(mpi),mode=ctypes.RTLD_GLOBAL)
    from lammps import lammps
    import numpy as np
    count=chains*beads;length=max(6.,(beads-1)*.97+4.,2.*chains+2.)
    positions=[[2.+.97*i,2.+2.*c,length/2.] for c in range(chains) for i in range(beads)]
    bonds=[[c*beads+i,c*beads+i+1] for c in range(chains) for i in range(beads-1)]
    commands=['units lj','atom_style bond','boundary p p p',f'region box block 0 {length:.17g} 0 {length:.17g} 0 {length:.17g}',
        'create_box 1 box bond/types 1 extra/bond/per/atom 2 extra/special/per/atom 6']
    commands+=['create_atoms 1 single '+' '.join(format(x,'.17g') for x in point)+' units box' for point in positions]
    commands+=['mass 1 1','pair_style lj/cut 1.122462048309373','pair_coeff 1 1 1 1 1.122462048309373','pair_modify shift yes',
        'bond_style fene','bond_coeff 1 30 1.5 1 1','special_bonds fene']
    commands += [f'create_bonds single/bond 1 {i+1} {j+1}' for i,j in bonds]
    commands += ['neighbor 0.3 bin','neigh_modify every 1 delay 0 check yes',
        f'velocity all create {temperature:.17g} {seed} mom yes rot no dist gaussian',
        f'fix thermostat all langevin {temperature:.17g} {temperature:.17g} 1 {seed+1} zero yes','fix integration all nve',
        f'timestep {dt:.17g}','thermo_style custom step temp pe ke etotal press','run 0']
    lmp=lammps(cmdargs=['-log','none','-screen','none','-nocite']);frames=[];observables=[];started=time.perf_counter()
    try:
        lmp.commands_list(commands)
        def capture(step):
            coords=np.ctypeslib.as_array(lmp.gather_atoms('x',1,3),shape=(count*3,)).reshape(count,3).copy()
            energies={name:float(lmp.get_thermo(name)) for name in ('temp','pe','ke','etotal','press')}
            if not np.isfinite(coords).all() or not all(math.isfinite(v) for v in energies.values()):raise ValueError('MD reference generated nonfinite output')
            frames.append({'step':step,'time_tau':step*dt,'positions_sigma':coords.tolist()});observables.append(dict(step=step,**energies))
        capture(0)
        for step in range(stride,steps+stride,stride):
            end=min(step,steps);advance=end-frames[-1]['step'];command=f'run {advance} post no'
            lmp.command(command);commands.append(command);capture(end)
        backend_version=lmp.version();kokkos=bool(lmp.has_package('KOKKOS'))
    finally:lmp.close()
    radii=[];end_to_end=[];max_bond=0.
    for frame in frames:
        wrapped=np.array(frame['positions_sigma']);unwrapped=wrapped.copy()
        for chain in range(chains):
            for i in range(1,beads):
                index=chain*beads+i;delta=wrapped[index]-wrapped[index-1];delta-=length*np.rint(delta/length)
                unwrapped[index]=unwrapped[index-1]+delta;max_bond=max(max_bond,float(np.linalg.norm(delta)))
        rg=[];ends=[]
        for chain in range(chains):
            coords=unwrapped[chain*beads:(chain+1)*beads];center=coords.mean(axis=0)
            rg.append(float(np.sqrt(np.mean(np.sum((coords-center)**2,axis=1)))))
            ends.append(float(np.linalg.norm(coords[-1]-coords[0])))
        radii.append(rg);end_to_end.append(ends)
    if max_bond>=1.5:raise ValueError('FENE reference bond exceeded its finite-extension limit')
    return {'schema':'polyforge.coarse_grained_md/0.1','status':'completed','backend':'LAMMPS','backend_version':backend_version,
        'device':'cpu','kokkos_installed':kokkos,'kokkos_enabled':False,'atom_count':count,'chains':chains,'beads_per_chain':beads,
        'cell_sigma':[[length,0.,0.],[0.,length,0.],[0.,0.,length]],'pbc':[True,True,True],'bonds':bonds,'frames':frames,
        'observables':observables,'radius_of_gyration_sigma':radii,'end_to_end_sigma':end_to_end,
        'units':{'position':'LJ_sigma','time':'LJ_tau','energy':'LJ_epsilon','temperature':'LJ_epsilon/kB','pressure':'LJ_epsilon/sigma3'},
        'observable_normalization':'LAMMPS units lj: pe/ke/etotal are per-bead energies; temperature uses translational DOF after momentum removal.',
        'model':{'name':'Kremer–Grest bead spring reference','bond':'FENE K=30 epsilon/sigma2,R0=1.5 sigma plus bonded WCA',
            'nonbonded':'WCA epsilon=1,sigma=1,cutoff=2^(1/6),shifted; special_bonds fene',
            'masses':'1 reduced mass per bead','thermostat':'Langevin damping=1 tau; NVE integration','seed':seed,'dt_tau':dt},
        'lammps_commands':commands,'elapsed_s':time.perf_counter()-started,'validation':{'finite':True,'max_bond_length_sigma':max_bond,'fene_extension_limit_sigma':1.5},
        'mpi_runtime':{'package':'mpich','version':version('mpich'),'library_sha256':hashlib.sha256(mpi.read_bytes()).hexdigest()},
        'nature':'simulation','physical_qualification_established':False,'equilibration_established':False,
        'engineering_property_inference':False,'machine_write_enabled':False,
        'limitations':['Short unentangled coarse-grained chains in reduced units; no chemical atom/grade/force-field assignment.',
            'No viscosity, crystallization kinetics, strength, fibre orientation or warpage prediction.',
            'No real-time or GPU/Kokkos performance claim; no external deck or caller commands.']}


def analyze_neighbors(data):
    allowed={'positions','cell','pbc','cutoff','length_unit','device'}
    if not isinstance(data,dict) or set(data)!=allowed:raise ValueError('Neighbor analysis requires exact coordinates, orthorhombic cell, PBC, cutoff, unit and device')
    device=data['device']
    if device not in {'cpu','cuda'}:raise ValueError('Neighbor device must be cpu or cuda')
    import numpy as np
    import torch
    from nvalchemiops.torch.neighbors import neighbor_list
    if device=='cuda' and not torch.cuda.is_available():raise ValueError('CUDA was requested but is unavailable; CPU fallback is disabled')
    raw=data['positions']
    if not isinstance(raw,list) or not 2<=len(raw)<=128:raise ValueError('Neighbor reference requires2–128 beads')
    for point in raw:
        if not isinstance(point,list) or len(point)!=3:raise ValueError('Positions need three finite coordinates')
        for v in point:number(v,'position',-1e6,1e6)
    cell=data['cell']
    if not isinstance(cell,list) or len(cell)!=3 or any(not isinstance(row,list) or len(row)!=3 for row in cell):raise ValueError('Explicit3x3 orthorhombic cell required')
    for i,row in enumerate(cell):
        for j,v in enumerate(row):
            number(v,'cell',0.,1e6)
            if i==j and v<1e-12 or i!=j and v!=0:raise ValueError('Neighbor reference supports bounded positive orthorhombic cells only')
    pbc=data['pbc']
    if not isinstance(pbc,list) or len(pbc)!=3 or any(type(v) is not bool for v in pbc):raise ValueError('PBC needs three explicit booleans')
    if data['length_unit'] not in {'LJ_sigma','m','nm','angstrom'}:raise ValueError('Explicit supported source length unit required')
    cutoff=number(data['cutoff'],'cutoff',1e-12,1e6);lengths=np.diag(np.array(cell))
    if any(periodic and 2*cutoff>=length for periodic,length in zip(pbc,lengths)):raise ValueError('Periodic neighbor cutoff must be below half the cell length')
    # Bound source coordinates even for nonperiodic axes; do not normalize them.
    coords=np.array(raw,dtype=np.float64)
    for axis in range(3):
        if pbc[axis] and np.max(np.abs(coords[:,axis]/lengths[axis]))>1e6:raise ValueError('Periodic coordinates span too many image cells')
    x=torch.tensor(coords,dtype=torch.float64,device=device);box=torch.tensor([cell],dtype=torch.float64,device=device)
    periodic=torch.tensor([pbc],dtype=torch.bool,device=device);started=time.perf_counter()
    pairs,ptr,shifts=neighbor_list(x,cutoff,cell=box,pbc=periodic,method='naive',return_neighbor_list=True,max_neighbors=len(raw))
    pairs=pairs.detach().cpu().numpy();shifts=shifts.detach().cpu().numpy();ptr=ptr.detach().cpu().numpy()
    actual=sorted((int(i),int(j)) for i,j in pairs.T);expected=[];distances=[];shift_map={}
    for (i,j),shift in zip(pairs.T,shifts):
        delta=coords[j]-coords[i]+np.asarray(shift)@np.array(cell)
        distances.append(float(np.linalg.norm(delta)));shift_map[(int(i),int(j))]=shift.tolist()
    for i in range(len(raw)):
        for j in range(len(raw)):
            if i==j:continue
            delta=coords[j]-coords[i]
            for axis in range(3):
                if pbc[axis]:delta[axis]-=lengths[axis]*np.rint(delta[axis]/lengths[axis])
            if float(delta@delta)<cutoff*cutoff:expected.append((i,j))
    if actual!=expected or len(actual)!=len(set(actual)):raise ValueError('ALCHEMI neighbor graph differs from the independent minimum-image reference')
    if any(not math.isfinite(v) or v>=cutoff+1e-10 for v in distances):raise ValueError('ALCHEMI periodic shifts do not reproduce neighbor distances')
    return {'schema':'polyforge.atomistic_neighbors/0.1','status':'completed','backend':'NVIDIA ALCHEMI Toolkit-Ops',
        'device':device,'method':'naive','length_unit':data['length_unit'],'cutoff':cutoff,'atom_count':len(raw),
        'directed_pairs':[[i,j] for i,j in actual],'periodic_shifts':[shift_map[pair] for pair in actual],
        'neighbor_ptr':ptr.tolist(),'directed_pair_count':len(actual),'undirected_pair_count':len(actual)//2,
        'validation':{'independent_minimum_image_match':True,'finite':True},'elapsed_s':time.perf_counter()-started,
        'nature':'simulation','physical_qualification_established':False,'engineering_property_inference':False,
        'limitations':['Geometric neighbors only; includes bonded neighbors and does not encode force-field exclusions or chemical bonds.',
            'Neighbor topology supplies no energy, learned interatomic potential, viscosity, stiffness or manufacturing property.']}
