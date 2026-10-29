"""Bounded client for optional NVIDIA libraries in a separate interpreter."""
import json
import os
from pathlib import Path
import signal
import subprocess

ROOT=Path(__file__).resolve().parents[1]
MAX_WIRE=64*1024*1024


class NvidiaWorkerError(ValueError):
    def __init__(self,message,diagnostics=''):
        super().__init__(message);self.diagnostics=diagnostics


class NvidiaWorker:
    def __init__(self,worker_python=None):
        self.worker_python=Path(worker_python or os.environ.get('POLYFORGE_NVIDIA_PYTHON') or ROOT/'.workers/nvidia/bin/python')

    def call(self,operation,data,timeout=180):
        if not isinstance(operation,str) or not isinstance(data,dict):raise ValueError('Named NVIDIA operation and object required')
        if not self.worker_python.is_file():raise ValueError('NVIDIA worker unavailable; run scripts/setup-nvidia.sh')
        if isinstance(timeout,bool) or not isinstance(timeout,(float,int)) or not 0<timeout<=600:raise ValueError('NVIDIA worker timeout must be positive and at most600s')
        raw=json.dumps({'operation':operation,'input':data},allow_nan=False,separators=(',',':')).encode()
        if len(raw)>MAX_WIRE:raise ValueError('NVIDIA worker request exceeds64MiB')
        env=os.environ.copy();env.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
        process=subprocess.Popen([str(self.worker_python),'-m','polyforge_nvidia_worker'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,start_new_session=True)
        try:stdout,stderr=process.communicate(raw,timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid,signal.SIGTERM)
            try:process.communicate(timeout=3)
            except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.communicate()
            raise NvidiaWorkerError('NVIDIA worker and owned processes exceeded the declared timeout')
        diagnostics=stderr.decode(errors='replace')[-24000:]
        if len(stdout)>MAX_WIRE:raise NvidiaWorkerError('NVIDIA worker output exceeds64MiB',diagnostics)
        try:response=json.loads(stdout,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite JSON')))
        except (ValueError,UnicodeError) as exc:raise NvidiaWorkerError('NVIDIA worker returned invalid JSON',diagnostics) from exc
        if not isinstance(response,dict) or process.returncode or response.get('ok') is not True:
            raise NvidiaWorkerError(response.get('error','NVIDIA worker failed') if isinstance(response,dict) else 'NVIDIA worker failed',diagnostics)
        result=response.get('result')
        if not isinstance(result,dict):raise NvidiaWorkerError('NVIDIA worker result must be an object',diagnostics)
        if diagnostics:result['worker_stderr']=diagnostics
        return result
