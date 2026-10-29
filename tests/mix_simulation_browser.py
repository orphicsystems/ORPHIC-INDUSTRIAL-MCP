"""Actual installed mixture worker through the existing program UI."""
import os
from pathlib import Path
import shutil
import tempfile
import threading

from playwright.sync_api import sync_playwright,expect
from polyforge.mix_simulation_demo import seed_mix_simulation
from polyforge.server import make_server


def run():
    with tempfile.TemporaryDirectory() as directory:
        server=make_server(Path(directory)/'mix-browser.sqlite3',port=0)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            seed_mix_simulation(server.service)
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'),headless=True,args=['--no-sandbox'])
                page=browser.new_page(viewport={'width':1440,'height':1100});errors=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(f'http://127.0.0.1:{server.server_port}')
                page.locator('nav [data-view=programs]').click();page.locator('[data-compile-program]').click()
                expect(page.locator('[data-run-program]')).to_be_visible(timeout=30000);page.locator('[data-run-program]').click()
                expect(page.locator('.program-stages tbody tr')).to_have_count(10)
                expect(page.locator('.program-stages .badge').filter(has_text='succeeded')).to_have_count(10,timeout=90000)
                for stage,required in (
                        ('mixture',('LAMMPS','engineering_property_inference','visualization_only')),
                        ('process_screen',('within_declared_screen','molecular_to_SI_mapping_established')),
                        ('mix_screen',('hold_for_engineering_evidence','reference_screen_passed')),
                        ('procurement_gate',('molecular_and_process_simulation','hold_for_evidence','required'))):
                    page.locator(f'[data-program-stage={stage}] [data-inspect]').first.click()
                    expect(page.locator('#inspect-body')).to_contain_text(required[0],timeout=30000)
                    content=page.locator('#inspect-body').inner_text()
                    assert all(value in content for value in required),(stage,content)
                    page.locator('#inspector .close-inspector').click()
                if os.environ.get('POLYFORGE_SCREENSHOT'):page.screenshot(path=os.environ['POLYFORGE_SCREENSHOT'],full_page=True)
                page.set_viewport_size({'width':390,'height':844})
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                assert server.service.ledger.verify_chain()['valid']
                assert server.service.state()['physical_observations']==0
                assert not errors,errors
                browser.close()
                print('PASS: ten mixture/process stages, actual LAMMPS, source-scoped SI screen, held simulation-required procurement, inspectors and mobile layout; no browser errors')
        finally:server.shutdown();server.server_close();thread.join(3)


if __name__=='__main__':run()
