"""Existing program workbench executing polymer-informatics numerical controls."""
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import expect,sync_playwright
from polyforge.polymer_informatics_demo import seed_polymer_informatics
from polyforge.server import make_server


def run():
    with tempfile.TemporaryDirectory() as temp:
        server=make_server(Path(temp)/'polymer-browser.sqlite3',port=0)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            seed_polymer_informatics(server.service)
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'),headless=True,args=['--no-sandbox'])
                page=browser.new_page(viewport={'width':1440,'height':1100});errors=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(f'http://127.0.0.1:{server.server_port}')
                page.locator('nav [data-view=programs]').click();page.locator('[data-compile-program]').click()
                expect(page.locator('[data-run-program]')).to_be_visible(timeout=30000);page.locator('[data-run-program]').click()
                expect(page.locator('.program-stages tbody tr')).to_have_count(9)
                expect(page.locator('.program-stages .badge').filter(has_text='succeeded')).to_have_count(9,timeout=180000)
                for stage,required in (('rheology_model',('rmse_log10_Pa_s','not_established')),
                        ('compound_screen',('unresolved_rheology_assignment','caller_declared_unvalidated')),
                        ('appearance',('appearance_document_valid','engineering_properties_bound'))):
                    page.locator(f'[data-program-stage={stage}] [data-inspect]').first.click()
                    expect(page.locator('#inspector')).to_be_visible();content=page.locator('#inspect-body').inner_text()
                    assert all(s in content for s in required),(stage,content)
                    page.locator('#inspector .close-inspector').click()
                if os.environ.get('POLYFORGE_SCREENSHOT'):page.screenshot(path=os.environ['POLYFORGE_SCREENSHOT'],full_page=True)
                page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                assert server.service.ledger.verify_chain()['valid'];assert server.service.state()['physical_observations']==0
                assert not errors,errors;browser.close()
                print('PASS: nine polymer-informatics stages, actual CPU libraries, rheology/candidate/appearance inspectors, explicit unknowns, mobile layout; no browser errors')
        finally:server.shutdown();server.server_close();thread.join(3)


if __name__=='__main__':run()
