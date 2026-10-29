"""Original industrial sources, Rust chart results and retained review in the UI."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading

from playwright.sync_api import sync_playwright,expect
from polyforge.industrial_demo import seed_industrial
from polyforge.server import make_server
from test_industrial_program import industrial_archives


def run():
    with tempfile.TemporaryDirectory() as directory:
        server=make_server(Path(directory)/'industrial-browser.db',port=0)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            ids=seed_industrial(server.service,industrial_archives(server.service))
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'),headless=True,args=['--no-sandbox'])
                page=browser.new_page(viewport={'width':1440,'height':1100});errors=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                origin=f'http://127.0.0.1:{server.server_port}';page.goto(origin)
                page.locator('nav [data-view=programs]').click();page.locator('#active-program').select_option(ids['program_id'])
                page.locator('[data-compile-program]').click()
                expect(page.locator('[data-run-program]')).to_be_visible(timeout=30000);page.locator('[data-run-program]').click()
                expect(page.locator('.program-stages tbody tr')).to_have_count(10)
                expect(page.locator('.program-stages .badge').filter(has_text='succeeded')).to_have_count(10,timeout=60000)
                records={}
                for stage,required in (
                    ('fixture_drift',('threshold_breach','sample_gap_exceeded','missing_value','baseline_fitted_to_assessed_data','kernel_binary_artifact_id')),
                    ('ros_drift',('unresolved','source_clock_not_wall_time','no_evaluated_signal_samples')),
                    ('exceptions',('statistical_signal_drift','signal_drift_unresolved_samples','unassigned_role','external_message_sent')),
                    ('packet',('prepared_for_internal_review','archive_audit_ids','controller_runtime_bound'))):
                    button=page.locator(f'[data-program-stage={stage}] [data-inspect]').first
                    record_id=button.get_attribute('data-inspect');assert record_id;records[stage]=record_id;button.click()
                    expect(page.locator('#inspect-body')).to_contain_text(record_id,timeout=30000)
                    for value in required:expect(page.locator('#inspect-body')).to_contain_text(value,timeout=30000)
                    page.locator('#inspector .close-inspector').click()
                audit=server.service.ledger.get(ids['archive_audit_ids'][-1])['payload']
                response=page.request.get(origin+'/api/artifacts/'+audit['index_artifact_id']+'/content')
                raw=response.body();assert response.status==200 and hashlib.sha256(raw).hexdigest()==audit['index_sha256']
                index=json.loads(raw);assert index['inventory_profile']=='workspace_reference'
                assert any(row['entry_type']=='symlink_reference' and not row['link_followed'] for row in index['files'])
                drift=server.service.ledger.get(records['fixture_drift'])['payload']
                for key in ('result','kernel_binary'):
                    response=page.request.get(origin+'/api/artifacts/'+drift[key+'_artifact_id']+'/content')
                    assert response.status==200 and hashlib.sha256(response.body()).hexdigest()==drift[key+'_artifact_sha256']
                if os.environ.get('POLYFORGE_SCREENSHOT'):page.screenshot(path=os.environ['POLYFORGE_SCREENSHOT'],full_page=True)
                page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                assert server.service.ledger.verify_chain()['valid'] and server.service.state()['physical_observations']==0
                assert not server.service.ledger.list('gateway_import') and not errors,errors
                browser.close()
                print('PASS: ten industrial stages, actual Rust drift, missing/gap/ROS clock review, inspectors, original index and kernel downloads, mobile layout; no browser errors')
        finally:server.shutdown();server.server_close();thread.join(3)


if __name__=='__main__':run()
