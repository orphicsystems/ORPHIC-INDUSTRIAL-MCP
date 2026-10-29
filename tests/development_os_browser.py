"""Real-browser development OS run through the shared program workbench."""
import os
from pathlib import Path
import shutil
import tempfile
import threading

from playwright.sync_api import sync_playwright,expect

from polyforge.development_os_demo import seed_development_os
from polyforge.server import make_server


def run():
    with tempfile.TemporaryDirectory() as directory:
        server=make_server(Path(directory)/'development-browser.sqlite3',port=0)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            seed_development_os(server.service)
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'),
                    headless=True,args=['--no-sandbox'])
                page=browser.new_page(viewport={'width':1440,'height':1100});errors=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(f'http://127.0.0.1:{server.server_port}')
                page.locator('nav [data-view=programs]').click()
                page.locator('[data-compile-program]').click()
                expect(page.locator('[data-run-program]')).to_be_visible(timeout=30000)
                page.locator('[data-run-program]').click()
                expect(page.locator('.program-stages tbody tr')).to_have_count(12)
                expect(page.locator('.program-stages .badge').filter(has_text='succeeded')).to_have_count(12,timeout=60000)
                for stage,required in (
                        ('procurement_gate',('hold_for_evidence','procurement_authorized','no_synthetic_ancestry')),
                        ('lab_assessment',('censored_or_missing_point_value','eligible_research_labels')),
                        ('capacity',('proposed_no_commitment','no_feasible_contiguous_window')),
                        ('edge_retry',('source_captured_at','capture_is_current'))):
                    page.locator(f'[data-program-stage={stage}] [data-inspect]').first.click()
                    expect(page.locator('#inspector')).to_be_visible()
                    expect(page.locator('#inspect-body')).to_contain_text(required[0],timeout=30000)
                    content=page.locator('#inspect-body').inner_text()
                    assert all(value in content for value in required),(stage,content)
                    page.locator('#inspector .close-inspector').click()
                if os.environ.get('POLYFORGE_SCREENSHOT'):
                    page.screenshot(path=os.environ['POLYFORGE_SCREENSHOT'],full_page=True)
                page.set_viewport_size({'width':390,'height':844})
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                for route in ('development-gate','external-services','cell-planning','edge-buffer'):
                    response=page.request.get(f'http://127.0.0.1:{server.server_port}/api/{route}')
                    assert response.status==200,(route,response.status)
                assert server.service.state()['physical_observations']==0
                assert server.service.ledger.verify_chain()['valid']
                assert len(server.service.ledger.list('edge_packet_ack'))==1
                assert not errors,errors
                browser.close()
                print('PASS: twelve shared development stages, held procurement, exact-batch lab/non-detect, protected paid capacity, original-clock idempotent edge replay, four API collections, mobile layout; no browser errors')
        finally:
            server.shutdown();server.server_close();thread.join(3)


if __name__=='__main__':run()
