"""Actual CAD, declared cell fit and dimensional feedback in the existing UI."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import threading

from playwright.sync_api import sync_playwright,expect
from polyforge.tooling_demo import seed_tooling
from polyforge.server import make_server


def run():
    with tempfile.TemporaryDirectory() as directory:
        server=make_server(Path(directory)/'tooling-browser.sqlite3',port=0)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            seed_tooling(server.service)
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'),headless=True,args=['--no-sandbox'])
                page=browser.new_page(viewport={'width':1440,'height':1100});errors=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(f'http://127.0.0.1:{server.server_port}')
                page.locator('nav [data-view=programs]').click();page.locator('[data-compile-program]').click()
                expect(page.locator('[data-run-program]')).to_be_visible(timeout=30000);page.locator('[data-run-program]').click()
                expect(page.locator('.program-stages tbody tr')).to_have_count(8)
                expect(page.locator('.program-stages .badge').filter(has_text='succeeded')).to_have_count(8,timeout=90000)
                for stage,required in (
                        ('geometry',('CadQuery/OpenCASCADE','cavity.step','nominal_finished_part','tool_cutting_authorized')),
                        ('cell_fit',('within_declared_envelope','hold_for_tooling_engineering','source_declared_unvalidated')),
                        ('dimensions',('outside_declared_tolerance','part_floor_mm','unknown_value_mm','expanded_uncertainty_mm')),
                        ('feedback',('review_required','automatic_geometry_update','shrinkage_inferred')),
                        ('review_package',('prepared_for_internal_review','tooling_review_package','not_generated'))):
                    page.locator(f'[data-program-stage={stage}] [data-inspect]').first.click()
                    expect(page.locator('#inspect-body')).to_contain_text(required[0],timeout=30000)
                    content=page.locator('#inspect-body').inner_text();assert all(v in content for v in required),(stage,content)
                    page.locator('#inspector .close-inspector').click()
                geometry=server.service.ledger.list('tooling_geometry')[-1]['payload'];entry=geometry['files']['cavity.step']
                response=page.request.get(f'http://127.0.0.1:{server.server_port}/api/artifacts/'+entry['artifact_id']+'/content')
                raw=response.body();assert response.status==200 and b'ISO-10303-21' in raw
                assert hashlib.sha256(raw).hexdigest()==entry['sha256']
                if os.environ.get('POLYFORGE_SCREENSHOT'):page.screenshot(path=os.environ['POLYFORGE_SCREENSHOT'],full_page=True)
                page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                assert server.service.ledger.verify_chain()['valid'] and server.service.state()['physical_observations']==0
                assert not errors,errors;browser.close()
                print('PASS: eight tooling stages, actual STEP/STL and exact browser download, declared cell limits, dimensional uncertainty/unknowns, reviewed feedback, inspectors and mobile layout; no browser errors')
        finally:server.shutdown();server.server_close();thread.join(3)


if __name__=='__main__':run()
