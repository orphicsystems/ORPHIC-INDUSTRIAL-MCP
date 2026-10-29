"""Pure reduced-unit trajectory diagnostics with independent shape/topology checks."""
from collections import Counter
import hashlib
import json
import math

from .mixtures import FLAGS, LIMITATIONS, SCHEMA, UNITS, _integer, _number, _object, validate_input


THERMO = {'step','temp','pe','ke','etotal','press','pxy','pxz','pyz'}


def _vectors(value, count, name, integer=False):
    if not isinstance(value,list) or len(value)!=count:
        raise ValueError(name+' requires one vector per atom')
    for vector in value:
        if not isinstance(vector,list) or len(vector)!=3:
            raise ValueError(name+' requires three components')
        for item in vector:
            if integer:
                _integer(item,name,-1000000,1000000)
            else:
                _number(item,name,-1e6,1e6)
    return value


def validate_simulation(sim):
    fields={'schema','status','backend','backend_version','device','input_snapshot','atom_count','atom_ids',
        'species_ids','type_ids','atom_masses_reduced','chain_groups','bonds','cell_sigma','pbc','frames',
        'observables','units','observable_normalization','coordinate_basis','model','lammps_commands','mpi_runtime',
        'kokkos_installed','kokkos_enabled','elapsed_s','validation','limitations',*FLAGS,
        'versions','worker_revision','worker_code_sha256','worker_stderr'}
    if not isinstance(sim,dict) or set(sim)-fields:
        raise ValueError('Unsupported mixture simulation object or fields')
    required={'schema','status','backend','device','input_snapshot','atom_count','atom_ids','species_ids','type_ids',
        'atom_masses_reduced','chain_groups','bonds','cell_sigma','pbc','frames','observables','units',*FLAGS}
    if not required<=set(sim) or sim['schema']!=SCHEMA or sim['status']!='completed' or sim['backend']!='LAMMPS' or sim['device']!='cpu':
        raise ValueError('Complete fixed mixture_md/0.1 reference output is required')
    if sim['units']!=UNITS or any(sim[key]!=value for key,value in FLAGS.items()):
        raise ValueError('Mixture analysis requires declared reduced units and unqualified simulation status')
    config,_=validate_input(sim['input_snapshot'])
    count=_integer(sim['atom_count'],'atom_count',2,128)
    if sim['atom_ids']!=list(range(1,count+1)) or any(type(value) is not int for value in sim['atom_ids']):
        raise ValueError('Mixture atoms require exact consecutive ID order')
    expected_species=[];expected_types=[];expected_masses=[];expected_groups=[]
    for atom_type,item in enumerate(config['species'],1):
        quantity=item['chains']*item['beads_per_chain'] if item['role']=='polymer' else item['count']
        offset=len(expected_species)
        expected_species.extend([item['id']]*quantity)
        expected_types.extend([atom_type]*quantity)
        expected_masses.extend([item['mass_reduced']]*quantity)
        if item['role']=='polymer':
            for chain in range(item['chains']):
                expected_groups.append({'id':item['id']+':chain'+str(chain+1),'species_id':item['id'],
                    'atom_indices':list(range(offset+chain*item['beads_per_chain'],offset+(chain+1)*item['beads_per_chain']))})
    if count!=len(expected_species) or sim['species_ids']!=expected_species or sim['type_ids']!=expected_types or any(type(t) is not int for t in sim['type_ids']):
        raise ValueError('Species counts/types differ from the declared composition')
    masses=sim['atom_masses_reduced']
    if not isinstance(masses,list) or len(masses)!=count or any(
            not math.isclose(_number(value,'atom mass',.1,100.),expected,rel_tol=1e-12,abs_tol=0.)
            for value,expected in zip(masses,expected_masses)):
        raise ValueError('Atom masses differ from their species declaration')
    if sim['chain_groups']!=expected_groups or any(type(index) is not int for group in sim['chain_groups'] for index in group['atom_indices']):
        raise ValueError('Chain membership/order differs from the explicit polymer topology')
    expected_bonds=[[a,b] for group in expected_groups for a,b in zip(group['atom_indices'],group['atom_indices'][1:])]
    if sim['bonds']!=expected_bonds or any(type(index) is not int for pair in sim['bonds'] for index in pair):
        raise ValueError('Bonds must match the nonbranching declared chains exactly')
    cell=sim['cell_sigma']
    if not isinstance(cell,list) or len(cell)!=3 or any(not isinstance(row,list) or len(row)!=3 for row in cell):
        raise ValueError('Mixture needs a fixed orthorhombic cell')
    for i,row in enumerate(cell):
        for j,value in enumerate(row):
            _number(value,'cell',0.,1e6)
            if i==j and value<=0. or i!=j and value!=0.:
                raise ValueError('Mixture cell must be positive orthorhombic')
    if sim['pbc']!=[True,True,True] or any(type(value) is not bool for value in sim['pbc']):
        raise ValueError('Mixture reference requires three explicit periodic axes')
    lengths=[cell[i][i] for i in range(3)]
    expected_steps=[0]+list(range(config['save_every'],config['steps']+1,config['save_every']))
    if expected_steps[-1]!=config['steps']:
        expected_steps.append(config['steps'])
    frames=sim['frames'];observables=sim['observables']
    if not isinstance(frames,list) or len(frames)!=len(expected_steps) or not 2<=len(frames)<=257 or not isinstance(observables,list) or len(observables)!=len(frames):
        raise ValueError('Mixture frames/thermodynamic rows must match the retained integration timeline')
    diagonals={pair['species_a']:pair for pair in config['interactions'] if pair['species_a']==pair['species_b']}
    for frame,thermo,step in zip(frames,observables,expected_steps):
        _object(frame,'Mixture frame',{'step','time_tau','positions_sigma','unwrapped_positions_sigma','image_flags',
            'lammps_positions_sigma','lammps_image_flags'})
        _integer(frame['step'],'frame step',0,config['steps'])
        if frame['step']!=step or not math.isclose(_number(frame['time_tau'],'frame time',0.,10.),step*config['dt_tau'],rel_tol=1e-10,abs_tol=1e-12):
            raise ValueError('Mixture saved time does not match its actual step')
        wrapped=_vectors(frame['positions_sigma'],count,'wrapped coordinates')
        unwrapped=_vectors(frame['unwrapped_positions_sigma'],count,'unwrapped coordinates')
        images=_vectors(frame['image_flags'],count,'canonical image flags',True)
        raw=_vectors(frame['lammps_positions_sigma'],count,'LAMMPS coordinates')
        raw_images=_vectors(frame['lammps_image_flags'],count,'actual LAMMPS image flags',True)
        for i in range(count):
            for axis,length in enumerate(lengths):
                if not -1e-10<=wrapped[i][axis]<length+1e-10:
                    raise ValueError('Canonical coordinates must be inside the primary cell')
                if not math.isclose(unwrapped[i][axis],wrapped[i][axis]+images[i][axis]*length,rel_tol=1e-10,abs_tol=1e-9) or not math.isclose(
                        unwrapped[i][axis],raw[i][axis]+raw_images[i][axis]*length,rel_tol=1e-10,abs_tol=1e-9):
                    raise ValueError('True unwrapped coordinates differ from actual image flags')
        for a,b in expected_bonds:
            distance=math.dist(unwrapped[a],unwrapped[b])
            if not 0.<distance<1.5*diagonals[expected_species[a]]['sigma_reduced']:
                raise ValueError('Saved chain violates its finite positive FENE bond domain')
        _object(thermo,'Mixture thermodynamic row',THERMO)
        if type(thermo['step']) is not int or thermo['step']!=step:
            raise ValueError('Thermodynamic step does not match the frame')
        for name in THERMO-{'step'}:
            _number(thermo[name],'thermodynamic '+name,-1e12,1e12)
        if thermo['temp']<0. or thermo['ke']<0. or not math.isclose(thermo['etotal'],thermo['pe']+thermo['ke'],rel_tol=1e-10,abs_tol=1e-8):
            raise ValueError('Thermodynamic energy/temperature declarations are inconsistent')
    return config,lengths


def _chain_metrics(frames, groups, species):
    result={}
    for item in species:
        selected=[group for group in groups if group['species_id']==item['id']]
        chains=[]
        for group in selected:
            radii=[];ends=[]
            for frame in frames:
                points=[frame['unwrapped_positions_sigma'][i] for i in group['atom_indices']]
                centre=[sum(point[axis] for point in points)/len(points) for axis in range(3)]
                radii.append(math.sqrt(sum(sum((p[axis]-centre[axis])**2 for axis in range(3)) for p in points)/len(points)))
                ends.append(math.dist(points[0],points[-1]))
            chains.append({'chain_id':group['id'],'atom_indices':group['atom_indices'],
                'radius_of_gyration_sigma':radii,'end_to_end_sigma':ends})
        result[item['id']]={'chain_count':len(chains),'chains':chains,
            'mean_radius_of_gyration_sigma':[sum(chain['radius_of_gyration_sigma'][i] for chain in chains)/len(chains) for i in range(len(frames))] if chains else None,
            'mean_end_to_end_sigma':[sum(chain['end_to_end_sigma'][i] for chain in chains)/len(chains) for i in range(len(frames))] if chains else None}
    return result


def _msd(frames, species_ids, species, lag_limit):
    result={}
    for item in species:
        atoms=[i for i,value in enumerate(species_ids) if value==item['id']]
        rows=[]
        for lag in range(lag_limit+1):
            origins=len(frames)-lag
            lag_times=[frames[origin+lag]['time_tau']-frames[origin]['time_tau'] for origin in range(origins)]
            squared=[]
            for origin in range(origins):
                a,b=frames[origin]['unwrapped_positions_sigma'],frames[origin+lag]['unwrapped_positions_sigma']
                squared.extend(sum((b[index][axis]-a[index][axis])**2 for axis in range(3)) for index in atoms)
            rows.append({'lag_frames':lag,'mean_lag_tau':sum(lag_times)/len(lag_times),'min_lag_tau':min(lag_times),
                'max_lag_tau':max(lag_times),'msd_sigma2':sum(squared)/len(squared),
                'time_origin_count':origins,'atom_displacement_count':len(squared)})
        result[item['id']]={'atom_count':len(atoms),'rows':rows,'coordinate_basis':'true_unwrapped',
            'centre_of_mass_drift_removed':False,'diffusion_coefficient_inferred':False}
    return result


def _contacts(frames, identities, species, bonds, lengths, cutoff):
    ordering={item['id']:i for i,item in enumerate(species)}
    combinations=[(a['id'],b['id']) for index,a in enumerate(species) for b in species[index:]]
    bonded={tuple(pair) for pair in bonds}
    possible=Counter();pairs=[]
    for first in range(len(identities)):
        for second in range(first+1,len(identities)):
            if (first,second) in bonded:
                continue
            key=tuple(sorted((identities[first],identities[second]),key=ordering.__getitem__))
            possible[key]+=1;pairs.append((first,second,key))
    counts={key:[] for key in combinations}
    for frame in frames:
        current=Counter();coords=frame['positions_sigma']
        for first,second,key in pairs:
            delta=[coords[second][axis]-coords[first][axis] for axis in range(3)]
            delta=[value-length*round(value/length) for value,length in zip(delta,lengths)]
            if sum(value*value for value in delta)<cutoff**2:
                current[key]+=1
        for key in combinations:
            counts[key].append(current[key])
    return {'cutoff_sigma':cutoff,'includes_directly_bonded_pairs':False,'self_pairs_included':False,
        'denominator':'All possible unordered non-self pairs for the species pair, excluding directly bonded pairs.',
        'pairs':[{'species_a':key[0],'species_b':key[1],'possible_pair_count':possible[key],
            'contact_counts':counts[key],
            'contact_fractions':[value/possible[key] for value in counts[key]] if possible[key] else None}
            for key in combinations]}


def _stress(frames, observables, lag_limit):
    result={'status':'insufficient_retained_frames','demeaned':True,'frame_count':len(frames),
        'acf_unit':'(LJ_epsilon/sigma3)^2','integral_unit':'(LJ_epsilon/sigma3)^2*LJ_tau',
        'volume_or_temperature_prefactor_applied':False,'viscosity_inferred':False,
        'lag_tau':[],'components':{},'mean_shear_acf':[],'running_reduced_stress_integral':[]}
    if len(frames)<3:
        return result
    differences=[b['time_tau']-a['time_tau'] for a,b in zip(frames,frames[1:])]
    dt=differences[0]
    if any(not math.isclose(value,dt,rel_tol=1e-9,abs_tol=1e-12) for value in differences):
        result['status']='unavailable_nonuniform_saved_times'
        return result
    acfs=[]
    for name in ('pxy','pxz','pyz'):
        values=[row[name] for row in observables]
        mean=sum(values)/len(values)
        centred=[value-mean for value in values]
        acf=[sum(centred[i]*centred[i+lag] for i in range(len(values)-lag))/(len(values)-lag) for lag in range(lag_limit+1)]
        result['components'][name]={'mean_pressure':mean,'acf':acf,
            'normalized_acf':[value/acf[0] for value in acf] if acf[0]>0. else None}
        acfs.append(acf)
    average=[sum(component[index] for component in acfs)/3. for index in range(lag_limit+1)]
    integral=[0.]
    for a,b in zip(average,average[1:]):
        integral.append(integral[-1]+.5*(a+b)*dt)
    result.update(status='provisional_numerical_diagnostic',lag_tau=[lag*dt for lag in range(lag_limit+1)],
        mean_shear_acf=average,running_reduced_stress_integral=integral,
        time_origin_counts=[len(frames)-lag for lag in range(lag_limit+1)])
    return result


def analyze(data):
    _object(data,'Mixture analysis',{'simulation','equilibration_steps','contact_cutoff_sigma','max_lag_frames'})
    sim=data['simulation']
    config,lengths=validate_simulation(sim)
    cut=_integer(data['equilibration_steps'],'equilibration_steps',0,config['steps'])
    cutoff=_number(data['contact_cutoff_sigma'],'contact_cutoff_sigma',1e-9,64.)
    if 2.*cutoff>=min(lengths):
        raise ValueError('Contact cutoff must be below half every periodic cell length')
    requested=_integer(data['max_lag_frames'],'max_lag_frames',1,128)
    selected=[index for index,frame in enumerate(sim['frames']) if frame['step']>=cut]
    frames=[sim['frames'][index] for index in selected]
    observables=[sim['observables'][index] for index in selected]
    maximum=min(requested,len(frames)-1)
    digest=hashlib.sha256(json.dumps(sim,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    return {'schema':'polyforge.mixture_analysis/0.1','status':'analyzed','interpretation_status':'provisional_numerical_diagnostics',
        'simulation_sha256':digest,'atom_count':sim['atom_count'],'units':dict(UNITS),
        'requested_equilibration_steps':cut,'discard_rule':'Retain recorded frames with actual step >= requested cut; no invented frame.',
        'retained_steps':[frame['step'] for frame in frames],'timestamps_tau':[frame['time_tau'] for frame in frames],
        'retained_frame_count':len(frames),'requested_max_lag_frames':requested,'effective_max_lag_frames':maximum,
        'chains_by_species':_chain_metrics(frames,sim['chain_groups'],config['species']),
        'msd_by_species':_msd(frames,sim['species_ids'],config['species'],maximum),
        'contacts':_contacts(frames,sim['species_ids'],config['species'],sim['bonds'],lengths,cutoff),
        'shear_stress':_stress(frames,observables,maximum),
        **FLAGS,'diffusion_coefficient_inferred':False,'viscosity_inferred':False,
        'trajectory_authenticity_established':False,'limitations':list(LIMITATIONS)+[
            'The caller-selected discard cut is not an equilibration test. Source simulation JSON is shape-checked, not authenticated.',
            'MSD uses index lags and reports actual time-lag ranges; no slope fitting or diffusion inference.',
            'Demeaned shear ACF uses finite time-origin averages; its trapezoidal integral has no viscosity prefactor or convergence claim.']}
