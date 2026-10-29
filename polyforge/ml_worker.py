"""Portable client for the optional, isolated materials-learning worker.

Numeric representation artifacts use bounded NPY arrays, never pickle. The core
service keeps ownership of their provenance and application qualification.
"""
import base64
import io
import json
import os
from pathlib import Path
import signal
import subprocess

MAX_BYTES=64*1024*1024
MAX_ROWS=4096
MAX_FEATURES=4096
MAX_WIRE=128*1024*1024
ROOT=Path(__file__).resolve().parents[1]


def decode_matrix(content):
    import numpy as np
    if not isinstance(content,bytes) or len(content)>MAX_BYTES:raise ValueError('Numeric matrix must be bytes within 64 MiB')
    handle=io.BytesIO(content)
    try:
        version=np.lib.format.read_magic(handle)
        if version==(1,0):shape,fortran,dtype=np.lib.format.read_array_header_1_0(handle,max_header_size=4096)
        elif version==(2,0):shape,fortran,dtype=np.lib.format.read_array_header_2_0(handle,max_header_size=4096)
        else:raise ValueError('Only NPY version 1 or 2 is supported')
    except (ValueError,EOFError,TypeError) as exc:raise ValueError('A valid bounded numeric NPY matrix is required') from exc
    if len(shape)!=2 or any(isinstance(v,bool) or not isinstance(v,int) for v in shape) or not 1<=shape[0]<=MAX_ROWS or not 1<=shape[1]<=MAX_FEATURES or dtype.kind not in 'biuf' or dtype.itemsize>8:
        raise ValueError('Matrix needs 1–4096 rows/features and a numeric nonobject dtype')
    offset=handle.tell();expected=int(shape[0])*int(shape[1])*dtype.itemsize
    if expected!=len(content)-offset:raise ValueError('NPY body length does not match its bounded header')
    result=np.frombuffer(content,dtype=dtype,offset=offset).reshape(shape,order='F' if fortran else 'C')
    if np.isinf(result).any():raise ValueError('Representation matrices cannot contain infinity')
    return result


def encode_matrix(values):
    import numpy as np
    array=np.asarray(values)
    output=io.BytesIO();np.save(output,array,allow_pickle=False)
    content=output.getvalue();decode_matrix(content)
    return content


class MaterialsWorkerError(ValueError):
    def __init__(self,message,diagnostics=''):
        super().__init__(message);self.diagnostics=diagnostics


class MaterialsWorker:
    def __init__(self,worker_python=None):
        self.worker_python=Path(worker_python or os.environ.get('POLYFORGE_MATERIALS_PYTHON') or ROOT/'.workers/materials/bin/python')

    def call(self,operation,data,timeout=120):
        if not isinstance(operation,str) or not isinstance(data,dict):raise ValueError('Materials worker operation and input object are required')
        if not self.worker_python.is_file():raise ValueError('Materials worker unavailable; run scripts/setup-materials.sh')
        if isinstance(timeout,bool) or not isinstance(timeout,(int,float)) or not 0<timeout<=600:raise ValueError('Materials worker timeout must be positive and at most 600 seconds')
        raw=json.dumps({'operation':operation,'input':data},allow_nan=False,separators=(',',':')).encode()
        if len(raw)>MAX_WIRE:raise ValueError('Materials worker request exceeds 128 MiB')
        env=os.environ.copy();env.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
        process=subprocess.Popen([str(self.worker_python),'-m','polyforge_materials_worker'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,start_new_session=True)
        try:stdout,stderr=process.communicate(raw,timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid,signal.SIGTERM)
            try:process.communicate(timeout=3)
            except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.communicate()
            raise MaterialsWorkerError('Materials worker exceeded its declared timeout')
        diagnostics=stderr.decode(errors='replace')[-16000:]
        if len(stdout)>MAX_WIRE:raise MaterialsWorkerError('Materials worker output exceeds 128 MiB',diagnostics)
        try:response=json.loads(stdout,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite JSON')))
        except (ValueError,UnicodeError) as exc:raise MaterialsWorkerError('Materials worker returned invalid JSON',diagnostics) from exc
        if not isinstance(response,dict) or process.returncode or response.get('ok') is not True:
            raise MaterialsWorkerError(response.get('error','Materials worker failed') if isinstance(response,dict) else 'Materials worker failed',diagnostics)
        result=response.get('result')
        if not isinstance(result,dict):raise MaterialsWorkerError('Materials worker result must be an object',diagnostics)
        if diagnostics:result['diagnostics']=diagnostics
        return result
