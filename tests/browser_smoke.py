"""Optional real-browser workflow check: python tests/browser_smoke.py.

Requires playwright and a Chromium executable (CHROMIUM_PATH overrides discovery).
Runs its own temporary ledger; never modifies the user's workspace data.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright
from polyforge.server import make_server


def run():
    executable = os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
    with tempfile.TemporaryDirectory() as temp:
        server = make_server(Path(temp)/'ledger.sqlite3',port=0)
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        errors = []
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=executable,headless=True,args=['--no-sandbox'])
                page = browser.new_page(viewport={'width':1440,'height':1000})
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(f'http://127.0.0.1:{server.server_port}')
                page.get_by_role('heading',name='From possibility to evidence.').wait_for()
                page.get_by_role('button',name='Load example').click()
                page.get_by_role('heading',name='Silicone cure · reference study',exact=True).wait_for()
                page.get_by_role('button',name='Open formulation →').click()
                page.get_by_role('button',name='Validate formulation').click()
                page.locator('#validation-result').get_by_text('"status": "valid"',exact=False).wait_for()
                page.get_by_role('button',name='Compile campaign').click()
                page.locator('#inspector[open]').wait_for()
                assert 'ready' in page.locator('#inspect-body').inner_text()
                page.get_by_role('button',name='Close',exact=True).last.click()
                page.locator('nav').get_by_role('button',name='Experiments').click()
                page.locator('[name=temperature_c]').fill('180')
                page.get_by_role('button',name='Run synthetic simulation').click()
                page.get_by_text('Synthetic simulation retained',exact=True).wait_for()
                assert server.service.ledger.list('simulation')[-1]['payload']['inputs']['temperature_c']==180
                page.locator('[name=temperatures_c]').fill('160,180')
                page.locator('[name=durations_s]').fill('600,900')
                page.get_by_role('button',name='Propose candidate points').click()
                page.get_by_role('button',name='Inspect rationale & inputs').wait_for()
                assert server.service.ledger.list('proposal')[-1]['payload']['feasible_count']>0
                page.locator('nav').get_by_role('button',name='Evidence library').click()
                page.get_by_role('button',name='Add source').click()
                malicious='<img src=x onerror="window.PWNED=true">'
                page.locator('[name=title]').fill(malicious)
                page.locator('[name=content]').fill('Retained original source text')
                page.get_by_role('button',name='Save record',exact=True).click()
                page.locator('#editor').wait_for(state='hidden')
                page.get_by_role('searchbox').fill('Retained original')
                page.get_by_role('cell',name=malicious,exact=True).click()
                page.locator('#inspector[open]').wait_for()
                assert page.evaluate('window.PWNED') is None
                assert page.locator('#inspect-body img').count()==0
                package_link = page.get_by_role('link',name='Export evidence package')
                with page.expect_download() as event:
                    package_link.click()
                package = json.loads(Path(event.value.path()).read_text())
                assert package['records'][0]['payload']['content']=='Retained original source text'
                page.get_by_role('button',name='Close',exact=True).last.click()
                page.locator('nav').get_by_role('button',name='Campaigns',exact=False).click()
                page.get_by_role('button',name='New campaign').click()
                page.locator('[name=name]').fill('Manual thermoplastic study')
                page.locator('[name=family]').select_option('thermoplastic')
                page.locator('[name=adapter]').select_option('manual_protocol')
                page.get_by_role('button',name='Save record',exact=True).click()
                page.locator('#editor').wait_for(state='hidden')
                page.get_by_role('heading',name='Manual thermoplastic study',exact=True).wait_for()
                page.reload()
                page.get_by_role('heading',name='From possibility to evidence.').wait_for()
                assert len(server.service.ledger.list('campaign'))==2
                for name in ['Campaigns','Formulation lab','Experiments','Evidence library','Traceability','Overview']:
                    page.locator('nav').get_by_role('button',name=name,exact=False).click()
                page.set_viewport_size({'width':390,'height':844})
                page.screenshot(path='/tmp/polyforge-mobile.png',full_page=True)
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'Mobile overflow'
                assert not errors, errors
                print('PASS: empty state, demo, formulation, compilation, simulation, proposals, source/XSS, export, campaign creation, persistence, navigation, mobile layout; no browser errors')
                browser.close()
        finally:
            server.shutdown(); server.server_close(); thread.join(timeout=2)


if __name__=='__main__':
    run()
