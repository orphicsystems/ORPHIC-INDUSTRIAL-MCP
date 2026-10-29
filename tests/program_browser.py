"""Real browser: unified program creation, execution, evidence and revision.

Uses an isolated temporary ledger and synthetic controls; no plant connection.
"""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import expect,sync_playwright
from polyforge.server import make_server


def run():
    with tempfile.TemporaryDirectory() as temp:
        server=make_server(Path(temp)/'program.sqlite3',port=0)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'),headless=True,args=['--no-sandbox'])
                page=browser.new_page(viewport={'width':1440,'height':1100});errors=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(f'http://127.0.0.1:{server.server_port}')
                page.locator('nav [data-view=programs]').click()
                expect(page.get_by_role('heading',name='Computational programs',exact=True)).to_be_visible()
                page.locator('[data-program-demo]').first.click()
                expect(page.locator('[data-compile-program]')).to_be_visible(timeout=30000)
                page.locator('[data-compile-program]').click()
                expect(page.locator('[data-run-program]')).to_be_visible(timeout=30000)
                page.locator('[data-run-program]').click()
                expect(page.locator('.program-stages tbody tr')).to_have_count(6)
                expect(page.locator('.program-stages .badge').filter(has_text='succeeded')).to_have_count(6,timeout=45000)
                program=server.service.programs.state()['programs'][0]
                assert program['status']=='succeeded'
                assert all(s['output_record_id'] and s['check_record_id'] for s in program['stages'])
                page.locator('[data-program-stage=discovery] [data-inspect]').first.click()
                expect(page.locator('#inspector')).to_be_visible()
                assert 'supply_policy' in page.locator('#inspect-body').inner_text()
                assert 'synthetic' in page.locator('#inspect-body').inner_text()
                page.locator('#inspector .close-inspector').click()
                page.locator('[data-export-program]').first.click()
                deadline=time.monotonic()+30
                while not server.service.ledger.list('package_export'):
                    assert time.monotonic()<deadline;page.wait_for_timeout(100)
                package=server.service.ledger.list('package_export')[-1]
                assert package['payload']['root']==program['latest_run']['latest_event_id']
                page.locator('[data-revise-program]').click()
                expect(page.locator('#editor')).to_be_visible()
                page.locator('#editor-fields [name=name]').fill('Reviewed development program <revision>')
                page.locator('#editor-fields [name=actor]').fill('Fixture researcher')
                page.locator('#editor-fields [name=reason]').fill('Keep earlier computation and review the next program revision.')
                before=page.locator('#editor-fields [name=stages]').input_value()
                page.wait_for_timeout(3000)
                assert page.locator('#editor-fields [name=stages]').input_value()==before
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible(timeout=30000)
                expect(page.get_by_role('heading',name='Reviewed development program <revision>',exact=True)).to_be_visible()
                programs=server.service.ledger.list('computational_program')
                assert len(programs)==2 and programs[-1]['payload']['supersedes']==programs[0]['id']
                assert len(server.service.programs.state()['programs'][0]['runs'])==1
                page.reload();page.locator('nav [data-view=programs]').click()
                expect(page.get_by_role('heading',name='Reviewed development program <revision>',exact=True)).to_be_visible()
                page.set_viewport_size({'width':390,'height':844})
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                assert server.service.ledger.verify_chain()['valid']
                assert server.service.state()['physical_observations']==0
                assert not errors,errors
                print('PASS: unified program fixture, compile/run, six stage outputs and checks, complete evidence export, immutable revision, form-preserving polling, persistence, mobile layout; no browser errors')
                browser.close()
        finally:server.shutdown();server.server_close();thread.join()


if __name__=='__main__':run()
