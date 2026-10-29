"""Fixed JSON operation boundary. No caller code, shell or checkpoint execution."""
from contextlib import redirect_stdout
import json
import os
import sys

from . import identity

MAX_WIRE=64*1024*1024


def probe(data):
    if data:raise ValueError('Probe takes no input fields')
    import torch
    import warp as wp
    from pxr import Usd
    wp.init()
    devices=[{'name':str(d),'is_cuda':d.is_cuda} for d in wp.get_devices()]
    return {'operations':['probe','warp_thermal','newton_reference','export_usd','train_thermal','predict_thermal',
        'run_polymer_md','analyze_atomistic_neighbors','run_mixture_md','analyze_mixture_md','train_rheology','predict_rheology','inspect_materialx','check_rheology_channel'],
        'extension_operations':['run_continuum_reference'],
        'warp_devices':devices,'warp_cuda_available':any(d['is_cuda'] for d in devices),
        'torch_cuda_available':torch.cuda.is_available(),'torch_cuda_runtime':torch.version.cuda,
        'usd_version':list(Usd.GetVersion()),'machine_write_enabled':False}


def dispatch(operation,data):
    if operation=='probe':return probe(data)
    if operation=='warp_thermal':
        from .physics import run_thermal
        return run_thermal(data)
    if operation=='newton_reference':
        from .physics import run_rigid_reference
        return run_rigid_reference(data)
    if operation=='export_usd':
        from .usd import export_usd
        return export_usd(data)
    if operation=='train_thermal':
        from .surrogate import train_thermal
        return train_thermal(data)
    if operation=='predict_thermal':
        from .surrogate import predict_thermal
        return predict_thermal(data)
    if operation=='run_polymer_md':
        from .atomistic import run_polymer
        return run_polymer(data)
    if operation=='run_mixture_md':
        from .mixtures import run_mixture
        return run_mixture(data)
    if operation=='analyze_mixture_md':
        from .mixtures import analyze_mixture
        return analyze_mixture(data)
    if operation=='analyze_atomistic_neighbors':
        from .atomistic import analyze_neighbors
        return analyze_neighbors(data)
    if operation=='train_rheology':
        from .rheology import train_rheology
        return train_rheology(data)
    if operation=='predict_rheology':
        from .rheology import predict_rheology
        return predict_rheology(data)
    if operation=='inspect_materialx':
        from .materialx_asset import inspect_materialx
        return inspect_materialx(data)
    if operation=='check_rheology_channel':
        from .symbolic_rheology import check_channel
        return check_channel(data)
    if operation=='run_continuum_reference':
        from .continuum import run_continuum_reference
        return run_continuum_reference(data)
    raise ValueError('Unregistered NVIDIA worker operation')


def main():
    try:
        raw=sys.stdin.buffer.read(MAX_WIRE+1)
        if len(raw)>MAX_WIRE:raise ValueError('NVIDIA worker request exceeds64MiB')
        data=json.loads(raw,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite JSON')))
        if not isinstance(data,dict) or set(data)!={'operation','input'} or not isinstance(data['operation'],str) or not isinstance(data['input'],dict):raise ValueError('Named operation and input object required')
        cache=os.environ.get('POLYFORGE_NVIDIA_CACHE')
        if cache:
            import warp as wp
            wp.config.kernel_cache_dir=cache
        with redirect_stdout(sys.stderr):
            result=dispatch(data['operation'],data['input'])
        if not isinstance(result,dict):raise ValueError('NVIDIA result must be an object')
        result.update(identity())
        output=json.dumps({'ok':True,'result':result},allow_nan=False,separators=(',',':')).encode()
        if len(output)>MAX_WIRE:raise ValueError('NVIDIA worker result exceeds64MiB')
        sys.stdout.buffer.write(output)
    except Exception as exc:
        sys.stdout.write(json.dumps({'ok':False,'error':str(exc),'error_type':type(exc).__name__},allow_nan=False))
        raise SystemExit(1)


if __name__=='__main__':main()
