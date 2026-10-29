"""Bounded, actual Warp/Newton numerical reference operations.

These are transparent numerical controls, not mould-filling CAE, calibrated
polymer models, or manufacturer controller/robot emulators. Inputs use the SI
units in their field names; requesting CUDA never silently selects CPU.
"""
from copy import deepcopy
from importlib.metadata import version
import math
import time

import numpy as np
import warp as wp


THERMAL_REVISION='polyforge.warp_heat_reference/0.1'
RIGID_REVISION='polyforge.newton_rigid_reference/0.1'


def _object(value,name):
    if not isinstance(value,dict):raise ValueError(name+' must be an object')
    return value


def _number(value,name,low=None,high=None,positive=False):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError(name+' must be finite numeric data')
    value=float(value)
    if positive and value<=0 or low is not None and value<low or high is not None and value>high:raise ValueError(name+' is outside the bounded numerical domain')
    return value


def _integer(value,name,low,high):
    if isinstance(value,bool) or not isinstance(value,int) or not low<=value<=high:raise ValueError(name+' must be a bounded integer')
    return value


def _vector(value,name,low,high,positive=False):
    if not isinstance(value,list) or len(value)!=3:raise ValueError(name+' requires three explicit SI values')
    return [_number(v,name,low,high,positive) for v in value]


def _device(value):
    if value not in {'cpu','cuda'}:raise ValueError('device must be explicitly cpu or cuda')
    if value=='cuda' and not wp.is_cuda_available():raise ValueError('CUDA was requested but no usable CUDA device is available; CPU fallback is not automatic')
    device=wp.get_device(value)
    return device


def _samples(steps,save_every):
    save_every=_integer(save_every,'save_every',1,steps)
    indices=list(range(0,steps+1,save_every))
    if indices[-1]!=steps:indices.append(steps)
    if len(indices)>257:raise ValueError('At most 257 saved frames are permitted; increase save_every')
    return indices


@wp.kernel
def _thermal_step(previous:wp.array(dtype=wp.float64),following:wp.array(dtype=wp.float64),
                  fourier:wp.float64,boundary:wp.float64,count:int):
    i=wp.tid()
    if i==0 or i==count-1:
        following[i]=boundary
    else:
        following[i]=previous[i]+fourier*(previous[i-1]-wp.float64(2.0)*previous[i]+previous[i+1])


def run_thermal(data):
    """Integrate dT/dt=alpha*d2T/dx2 with explicit constant Dirichlet ends."""
    data=deepcopy(_object(data,'Thermal reference input'))
    allowed={'device','grid_points','length_m','diffusivity_m2_s','dt_s','steps','base_temperature_K','amplitude_K','mode','save_every'}
    if set(data)-allowed:raise ValueError('Unsupported thermal reference input fields')
    n=_integer(data.get('grid_points',65),'grid_points',9,513)
    length=_number(data.get('length_m'),'length_m',1e-5,1.)
    alpha=_number(data.get('diffusivity_m2_s'),'diffusivity_m2_s',1e-10,1e-3)
    dt=_number(data.get('dt_s'),'dt_s',1e-12,10.)
    steps=_integer(data.get('steps'),'steps',1,8192)
    base=_number(data.get('base_temperature_K'),'base_temperature_K',0,2000)
    amplitude=_number(data.get('amplitude_K'),'amplitude_K',-1000,1000)
    mode=_integer(data.get('mode',1),'mode',1,4)
    if n<8*mode+1:raise ValueError('Each eigenmode needs at least eight spatial intervals per half-wave')
    if base<abs(amplitude):raise ValueError('The declared temperature profile may not extend below zero kelvin')
    saved=_samples(steps,data.get('save_every',steps))
    dx=length/(n-1);fourier=alpha*dt/(dx*dx)
    if fourier>.5+1e-15:raise ValueError('Explicit thermal integration requires Fourier number alpha*dt/dx^2 <= 0.5')
    requested=data.get('device','cpu');device=_device(requested)
    x=np.linspace(0.,length,n);initial=base+amplitude*np.sin(mode*np.pi*x/length);initial[[0,-1]]=base
    started=time.perf_counter()
    with wp.ScopedDevice(device):
        current=wp.array(initial,dtype=wp.float64,device=device)
        following=wp.empty(n,dtype=wp.float64,device=device)
        frames=[initial.copy()];save_set=set(saved[1:])
        for step in range(1,steps+1):
            wp.launch(_thermal_step,dim=n,inputs=[current,following,wp.float64(fourier),wp.float64(base),n],device=device)
            current,following=following,current
            if step in save_set:frames.append(current.numpy().copy())
        wp.synchronize_device(device)
    elapsed=time.perf_counter()-started;matrix=np.asarray(frames,dtype=np.float64)
    if not np.isfinite(matrix).all():raise ValueError('Warp thermal integration produced a nonfinite field')
    final=matrix[-1];duration=steps*dt
    analytic=base+amplitude*np.exp(-alpha*(mode*np.pi/length)**2*duration)*np.sin(mode*np.pi*x/length);analytic[[0,-1]]=base
    discrete_factor=(1.-4.*fourier*np.sin(mode*np.pi/(2.*(n-1)))**2)**steps
    discrete=base+amplitude*discrete_factor*np.sin(mode*np.pi*x/length);discrete[[0,-1]]=base
    tolerance=1e-10*max(1.,float(np.max(np.abs(initial))))
    maximum_principle=bool(np.min(matrix)>=np.min(initial)-tolerance and np.max(matrix)<=np.max(initial)+tolerance)
    if not maximum_principle:raise ValueError('Warp thermal integration violated its bounded maximum-principle check')
    return {'schema':'polyforge.warp_thermal_reference/0.1','revision':THERMAL_REVISION,'status':'completed',
        'backend':'NVIDIA Warp','backend_version':version('warp-lang'),'device':str(device),'requested_device':requested,
        'equation':'dT/dt = alpha * d2T/dx2','scheme':'explicit_centered_FTCS_float64',
        'boundary_condition':'T(0,t) = T(L,t) = base_temperature_K',
        'initial_condition':'T(x,0) = base_temperature_K + amplitude_K * sin(mode*pi*x/L)',
        'units':{'space':'m','time':'s','temperature':'K','thermal_diffusivity':'m2/s'},
        'grid_points':n,'steps':steps,'dt_s':dt,'length_m':length,'diffusivity_m2_s':alpha,'dx_m':dx,'fourier_number':fourier,
        'base_temperature_K':base,'amplitude_K':amplitude,'mode':mode,
        'spatial_coordinates_m':x.tolist(),'saved_steps':saved,'timestamps_s':[i*dt for i in saved],
        'temperature_K':matrix.tolist(),'final_temperature_K':final.tolist(),
        'analytical_eigenmode_final_K':analytic.tolist(),
        'validation':{'reference':'independent continuous heat-equation eigenmode and closed-form discrete eigenvalue',
            'rmse_K':float(np.sqrt(np.mean((final-analytic)**2))),'max_absolute_error_K':float(np.max(np.abs(final-analytic))),
            'discrete_eigenmode_max_absolute_error_K':float(np.max(np.abs(final-discrete))),
            'maximum_principle_satisfied':maximum_principle,'finite':True,
            'boundary_max_absolute_error_K':float(np.max(np.abs(matrix[:,[0,-1]]-base)))},
        'elapsed_s':elapsed,'timing_scope':'worker array setup, kernel compilation if uncached, execution and saved-frame transfer',
        'input_snapshot':data,'nature':'simulation','calibration_status':'unvalidated_numerical_reference',
        'physical_qualification_established':False,'machine_write_enabled':False,
        'limitations':['Homogeneous one-dimensional conduction with a caller-declared constant diffusivity and fixed end temperatures.',
            'No melt flow/front propagation, packing pressure, phase change, crystallization, shrinkage, warpage, fillers or curing reactions.',
            'Analytical numerical verification does not establish an actual grade, mould geometry, boundary coefficient or process window.',
            'Elapsed time is local workload evidence, not a comparison to an industrial CAE solver or a real-time guarantee.']}


def _box_vertices(pose,dimensions):
    half=np.asarray(dimensions,dtype=np.float64)/2.
    local=np.asarray([[sx*half[0],sy*half[1],sz*half[2]] for sz in (-1,1) for sy in (-1,1) for sx in (-1,1)])
    q=np.asarray(pose[3:7],dtype=np.float64);norm=np.linalg.norm(q)
    if not np.isfinite(norm) or norm<=0:raise ValueError('Newton produced an invalid rigid-body orientation')
    x,y,z,w=q/norm
    rotation=np.asarray([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
        [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
        [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
    return (local@rotation.T+np.asarray(pose[:3])).tolist()


def run_rigid_reference(data):
    """Actual Newton box free fall or ground-contact reference, not a press cell."""
    import newton
    data=deepcopy(_object(data,'Rigid reference input'))
    allowed={'scene','device','mass_kg','dimensions_m','initial_position_m','gravity_m_s2','dt_s','steps','save_every'}
    if set(data)-allowed:raise ValueError('Unsupported rigid reference input fields')
    scene=data.get('scene','freefall')
    if scene not in {'freefall','part_drop'}:raise ValueError('scene must be freefall or part_drop')
    mass=_number(data.get('mass_kg'),'mass_kg',1e-5,1000.)
    dimensions=_vector(data.get('dimensions_m'),'dimensions_m',1e-4,10.,True)
    position=_vector(data.get('initial_position_m'),'initial_position_m',-100.,100.)
    gravity=_number(data.get('gravity_m_s2'),'gravity_m_s2',0.,30.)
    dt=_number(data.get('dt_s'),'dt_s',1e-5,.01)
    steps=_integer(data.get('steps'),'steps',1,2000)
    if dt*steps>5.:raise ValueError('Rigid references are bounded to five seconds of simulated time')
    if scene=='part_drop' and position[2]<dimensions[2]/2.:raise ValueError('A part-drop box must start above the declared ground plane')
    saved=_samples(steps,data.get('save_every',steps));requested=data.get('device','cpu');device=_device(requested)
    started=time.perf_counter()
    with wp.ScopedDevice(device):
        builder=newton.ModelBuilder(gravity=wp.vec3(0.,0.,-gravity))
        dx,dy,dz=dimensions
        inertia=wp.mat33(mass*(dy*dy+dz*dz)/12.,0.,0.,0.,mass*(dx*dx+dz*dz)/12.,0.,0.,0.,mass*(dx*dx+dy*dy)/12.)
        body=builder.add_body(xform=wp.transform(p=wp.vec3(*position),q=wp.quat_identity()),mass=mass,inertia=inertia,
            lock_inertia=True,label='polyforge_reference_box')
        builder.add_shape_box(body,hx=dx/2.,hy=dy/2.,hz=dz/2.,label='declared_reference_box')
        if scene=='part_drop':builder.add_ground_plane()
        model=builder.finalize(device=device)
        effective_mass=float(model.body_mass.numpy()[body])
        effective_inertia=model.body_inertia.numpy()[body].astype(np.float64).tolist()
        if not math.isclose(effective_mass,mass,rel_tol=1e-6,abs_tol=1e-12):
            raise ValueError('Newton effective body mass differs from the declared locked mass')
        if scene=='part_drop':
            solver=newton.solvers.SolverXPBD(model,iterations=5)
            collision=newton.CollisionPipeline(model);contacts=collision.contacts();solver_name='Newton SolverXPBD'
        else:
            solver=newton.solvers.SolverSemiImplicit(model,angular_damping=0.)
            collision=None;contacts=None;solver_name='Newton SolverSemiImplicit'
        state0=model.state();state1=model.state();control=model.control()
        poses=[state0.body_q.numpy()[body].astype(np.float64).tolist()];contact_counts=[0];save_set=set(saved[1:])
        for step in range(1,steps+1):
            state0.clear_forces()
            if collision is not None:collision.collide(state0,contacts)
            solver.step(state0,state1,control,contacts,dt)
            state0,state1=state1,state0
            if step in save_set:
                poses.append(state0.body_q.numpy()[body].astype(np.float64).tolist())
                contact_counts.append(int(contacts.rigid_contact_count.numpy()[0]) if contacts is not None else 0)
        wp.synchronize_device(device)
    elapsed=time.perf_counter()-started;pose_array=np.asarray(poses,dtype=np.float64)
    if not np.isfinite(pose_array).all():raise ValueError('Newton rigid integration produced nonfinite poses')
    timestamps=np.asarray(saved,dtype=np.float64)*dt
    vertices=[_box_vertices(pose,dimensions) for pose in poses]
    triangles=[[0,2,1],[1,2,3],[4,5,6],[5,7,6],[0,1,4],[1,5,4],
               [2,6,3],[3,6,7],[0,4,2],[2,4,6],[1,3,5],[3,7,5]]
    validation={'finite':True,'reference':'constant-gravity analytic free fall before contact' if scene=='freefall' else 'observed contact and ground-penetration diagnostics only'}
    if scene=='freefall':
        analytic=np.repeat(np.asarray(position)[None,:],len(saved),axis=0);analytic[:,2]-=.5*gravity*timestamps*timestamps
        expected_discrete=analytic.copy();expected_discrete[:,2]-=.5*gravity*timestamps*dt
        error=np.linalg.norm(pose_array[:,:3]-analytic,axis=1)
        validation.update(max_absolute_position_error_m=float(np.max(error)),final_position_error_m=float(error[-1]),
            semi_implicit_discrete_max_error_m=float(np.max(np.linalg.norm(pose_array[:,:3]-expected_discrete,axis=1))),
            final_analytic_position_m=analytic[-1].tolist(),expected_first_order_position_error_m=.5*gravity*float(timestamps[-1])*dt)
    else:
        lowest=min(vertex[2] for frame in vertices for vertex in frame)
        validation.update(max_observed_ground_penetration_m=max(0.,-float(lowest)),
            final_lowest_vertex_m=min(v[2] for v in vertices[-1]),contact_seen_in_saved_frames=bool(max(contact_counts)>0))
    return {'schema':'polyforge.newton_rigid_reference/0.1','revision':RIGID_REVISION,'status':'completed',
        'backend':'Newton','backend_version':version('newton'),'warp_version':version('warp-lang'),
        'device':str(device),'requested_device':requested,'scene':scene,'solver':solver_name,
        'units':{'length':'m','time':'s','mass':'kg','gravity':'m/s2'},'up_axis':'Z',
        'mass_kg':mass,'effective_mass_kg':effective_mass,'effective_inertia_kg_m2':effective_inertia,
        'dimensions_m':dimensions,'initial_position_m':position,'initial_linear_velocity_m_s':[0.,0.,0.],
        'initial_angular_velocity_rad_s':[0.,0.,0.],'gravity_m_s2':gravity,'dt_s':dt,'steps':steps,
        'saved_steps':saved,'timestamps_s':timestamps.tolist(),'body_poses_xyzw':poses,
        'box_vertices_m':vertices,'triangles':triangles,'contact_counts_in_saved_frames':contact_counts,
        'validation':validation,'elapsed_s':elapsed,
        'timing_scope':'Newton model construction, first-use kernel compilation, stepping and saved-pose transfer',
        'input_snapshot':data,'nature':'simulation','calibration_status':'unvalidated_numerical_reference',
        'collision_safety_established':False,'physical_qualification_established':False,'machine_write_enabled':False,
        'limitations':['A single idealized rigid box with caller-declared mass/dimensions and zero initial velocity.',
            'Ground-contact mode uses the pinned solver defaults; friction, restitution and stiffness are not calibrated to an actual shop floor or material.',
            'No injection/blow-machine controller, guarding/interlocks, robot kinematics, gripper, demoulding, AGV or process-material response is emulated.',
            'Rigid trajectories and numerical checks do not establish collision safety, installed layout accuracy, part quality or maintenance predictions.']}
