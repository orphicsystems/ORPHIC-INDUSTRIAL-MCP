"""Exercise the built Bevy runner against a real isolated POLYFORGE backend."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from polyforge.engine_demo import seed_engine
from polyforge.server import make_server


def run():
    binary=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/'runner/target/debug/polyforge-runner'
    with tempfile.TemporaryDirectory() as temp:
        server=make_server(Path(temp)/'ledger.sqlite3',port=0)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        seed_engine(server.service)
        thread.start()
        try:
            endpoint=f'http://127.0.0.1:{server.server_port}'
            base=[str(binary),'--headless','--once','--endpoint',endpoint]
            result=subprocess.run(base,capture_output=True,text=True,timeout=30,check=True)
            snapshot=json.loads(result.stdout)
            assert snapshot['product']=='POLYFORGE'
            assert snapshot['runner']=='bevy/0.16.1'
            assert snapshot['records_by_kind']['cycle']==24
            assert snapshot['records_by_kind']['process_model']==1
            assert snapshot['integrity']['valid']
            assert snapshot['operator_view']['integrity_confirmed'] is True
            assert snapshot['operator_view']['data_mode']=='retained_evidence'
            assert snapshot['operator_view']['machine_count']==snapshot['records_by_kind']['machine']
            assert snapshot['operator_view']['window_count']==snapshot['records_by_kind']['adjustment_envelope']
            assert snapshot['operator_view']['machine_write_enabled'] is False
            input_path=Path(temp)/'cure.json'
            input_path.write_text(json.dumps({'temperature_c':180,'duration_s':600}))
            result=subprocess.run(base+['--submit','simulate_cure','--input',str(input_path),'--wait'],
                                  capture_output=True,text=True,timeout=30,check=True)
            completed=json.loads(result.stdout)
            job=completed['submitted_job']
            assert job['status']=='succeeded',job
            record=server.service.ledger.get(job['result_record_id'])
            assert record['payload']['inputs']['temperature_c']==180
            assert record['payload']['nature']=='synthetic'
            input_path.write_text(json.dumps({'temperature_c':-500}))
            result=subprocess.run(base+['--submit','simulate_cure','--input',str(input_path),'--wait'],
                                  capture_output=True,text=True,timeout=30)
            assert result.returncode!=0
            failed=json.loads(result.stdout)['submitted_job']
            assert failed['status']=='failed'
            print('PASS: Bevy ECS projection, backend job dispatch, retained success/result, failure propagation')
        finally:
            server.shutdown();server.server_close();thread.join(timeout=2)


if __name__=='__main__':
    run()
