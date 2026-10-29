"""Recorded retrofit checks, source audits and role assignments in the shared UI."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading

from playwright.sync_api import sync_playwright,expect
from polyforge.retrofit_demo import seed_retrofit
from polyforge.server import make_server
from test_retrofit import archive_fixtures


def run():
    with tempfile.TemporaryDirectory() as directory:
        server=make_server(Path(directory)/'retrofit-browser.sqlite3',port=0)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            ids=seed_retrofit(server.service,archive_artifact_ids=archive_fixtures(server.service))
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'),headless=True,args=['--no-sandbox'])
                page=browser.new_page(viewport={'width':1440,'height':1100});errors=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(f'http://127.0.0.1:{server.server_port}')
                page.locator('nav [data-view=programs]').click();page.locator('[data-compile-program]').click()
                expect(page.locator('[data-run-program]')).to_be_visible(timeout=30000);page.locator('[data-run-program]').click()
                expect(page.locator('.program-stages tbody tr')).to_have_count(8)
                expect(page.locator('.program-stages .badge').filter(has_text='succeeded')).to_have_count(8,timeout=60000)
                for stage,required in (
                    ('plan',('hold_for_equipment_binding','primary_controller_rewritten','runtime_installation_claimed')),
                    ('fixture_health',('threshold_breach','upper_limit_breach','unknown_quality')),
                    ('ros_health',('unresolved','source_clock_not_wall_time','ros_time')),
                    ('exceptions',('review_required','unassigned_role','automation_maintainer','external_message_sent')),
                    ('packet',('prepared_for_internal_review','archive_audit_ids','controller_runtime_bound'))):
                    button=page.locator(f'[data-program-stage={stage}] [data-inspect]').first
                    record_id=button.get_attribute('data-inspect');assert record_id
                    button.click()
                    expect(page.locator('#inspect-body')).to_contain_text(record_id,timeout=30000)
                    for value in required:expect(page.locator('#inspect-body')).to_contain_text(value,timeout=30000)
                    page.locator('#inspector .close-inspector').click()
                audit=server.service.ledger.get(ids['archive_audit_ids'][0])['payload']
                response=page.request.get(f'http://127.0.0.1:{server.server_port}/api/artifacts/'+audit['index_artifact_id']+'/content')
                raw=response.body();assert response.status==200 and hashlib.sha256(raw).hexdigest()==audit['index_sha256']
                index=json.loads(raw);assert not index['runtime_instruction_authority'] and not index['code_executed']
                assert any(row['category']=='instruction_reference' for row in index['files'])
                if os.environ.get('POLYFORGE_SCREENSHOT'):page.screenshot(path=os.environ['POLYFORGE_SCREENSHOT'],full_page=True)
                page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                assert server.service.ledger.verify_chain()['valid'] and server.service.state()['physical_observations']==0
                assert server.service.ledger.list('gateway_import')==[] and not errors,errors
                browser.close()
                print('PASS: eight recorded retrofit stages, ordered stream-health inputs, original clocks/quality, declared internal roles and unassigned cases, nonexecuting source-index download, inspectors and mobile layout; no browser errors')
        finally:server.shutdown();server.server_close();thread.join(3)


if __name__=='__main__':run()
