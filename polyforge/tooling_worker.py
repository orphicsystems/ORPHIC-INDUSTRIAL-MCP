"""Fixed CAD and offline prismatic CAM operations in an isolated interpreter; no caller scripts or machine transport."""
import json
import os
from pathlib import Path
import signal
import subprocess

ROOT=Path(__file__).resolve().parents[1]
MAX_WIRE=16*1024*1024


class ToolingWorkerError(ValueError):
    def __init__(self,message,diagnostics=''):
        super().__init__(message);self.diagnostics=diagnostics


class ToolingWorker:
    def __init__(self,worker_python=None):
        self.worker_python=Path(worker_python or os.environ.get('POLYFORGE_TOOLING_PYTHON') or ROOT/'.workers/tooling/bin/python')

    def call(self,operation,data,timeout=120):
        if operation not in {'probe','generate_insert_pair','generate_mould_assembly','plan_prismatic_cam'} or not isinstance(data,dict):raise ValueError('Fixed named tooling operation and object required')
        if not self.worker_python.is_file():raise ValueError('Tooling worker unavailable; run scripts/setup-tooling.sh')
        if isinstance(timeout,bool) or not isinstance(timeout,(int,float)) or not 0<timeout<=180:raise ValueError('Tooling timeout must be positive and at most180s')
        raw=json.dumps({'operation':operation,'input':data},allow_nan=False,separators=(',',':')).encode()
        if len(raw)>65536:raise ValueError('Tooling worker request exceeds64KiB')
        env=os.environ.copy();env.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
        process=subprocess.Popen([str(self.worker_python),'-m','polyforge_tooling_worker'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,env=env,start_new_session=True)
        try:stdout,stderr=process.communicate(raw,timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid,signal.SIGTERM)
            try:process.communicate(timeout=3)
            except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.communicate()
            raise ToolingWorkerError('Tooling worker and owned processes exceeded the declared timeout')
        diagnostics=stderr.decode(errors='replace')[-16000:]
        if len(stdout)>MAX_WIRE:raise ToolingWorkerError('Tooling worker response exceeds16MiB',diagnostics)
        try:response=json.loads(stdout,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite JSON')))
        except (ValueError,UnicodeError) as exc:raise ToolingWorkerError('Tooling worker returned invalid JSON',diagnostics) from exc
        if not isinstance(response,dict) or process.returncode or response.get('ok') is not True:
            raise ToolingWorkerError(response.get('error','Tooling worker failed') if isinstance(response,dict) else 'Tooling worker failed',diagnostics)
        result=response.get('result')
        if not isinstance(result,dict):raise ToolingWorkerError('Tooling result must be an object',diagnostics)
        if diagnostics:result['worker_stderr']=diagnostics
        return result
