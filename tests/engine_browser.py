"""Optional isolated POLYFORGE manufacturing/learning browser workflow.

Run: python tests/engine_browser.py. Requires Playwright and Chromium.
"""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import expect, sync_playwright
from polyforge.server import make_server


def run():
    executable = os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
    with tempfile.TemporaryDirectory() as temp:
        server = make_server(Path(temp) / 'engine.sqlite3', port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=executable, headless=True,
                                            args=['--no-sandbox'])
                page = browser.new_page(viewport={'width': 1440, 'height': 1100})
                errors = []
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.goto(f'http://127.0.0.1:{server.server_port}')
                expect(page).to_have_title('POLYFORGE · Materials discovery')
                page.locator('nav [data-view=manufacturing]').click()
                page.get_by_role('button', name='Load manufacturing example', exact=True).click()
                expect(page.locator('#work-order-select option')).to_have_count(4)
                expect(page.locator('.assembly-tree .tree-node')).to_have_count(2)
                assert len(server.service.ledger.list('cycle')) == 24
                assert len(server.service.ledger.list('inspection')) == 24
                page.get_by_role('button', name='Analyze cycles', exact=True).click()
                expect(page.locator('#cycle-analysis .analysis-metrics')).to_be_visible(timeout=30000)
                page.evaluate('window.scrollTo(0,0)')
                page.screenshot(path='/tmp/polyforge-manufacturing.png', full_page=True)

                page.locator('nav [data-view=learning]').click()
                page.locator('[data-create-dataset]').first.click()
                expect(page.locator('#editor[open]')).to_be_visible()
                assert page.locator('input[name=inspection_ids]:checked').count() == 21
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                expect(page.locator('.dataset-card')).to_have_count(1)
                page.locator('[data-fit-model]').first.click()
                expect(page.locator('.model-equation')).to_be_visible(timeout=30000)
                model = server.service.ledger.list('process_model')[-1]
                assert model['payload']['nature'] == 'synthetic'
                assert model['payload']['holdout']['count'] == 7

                page.locator('[data-create-envelope]').click()
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                page.locator('[data-request-proposal]').click()
                page.locator('[name=envelope_id]').select_option(index=1)
                page.locator('[name=target_value]').fill('12')
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                expect(page.locator('[data-decision=accepted]')).to_be_visible(timeout=30000)
                page.locator('[data-decision=accepted]').click()
                page.locator('[name=actor]').fill('Browser workflow researcher')
                page.locator('[name=reason]').fill('Retain this as an advisory engineering decision.')
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                expect(page.locator('.proposal-card .badge')).to_have_text('accepted')
                disposition = server.service.ledger.list('change_disposition')[-1]
                assert disposition['payload']['decision'] == 'accepted'
                assert not server.service.ledger.list('command_attempt')
                page.evaluate('window.scrollTo(0,0)')
                page.screenshot(path='/tmp/polyforge-learning.png', full_page=True)

                # A pending poll must not replace a partially completed form.
                page.locator('[data-create-envelope]').click()
                page.locator('[name=name]').fill('Unsaved form survives polling')
                page.evaluate('pollEngine()')
                expect(page.locator('[name=name]')).to_have_value('Unsaved form survives polling')
                page.locator('#editor .close-dialog').first.click()

                page.locator('nav [data-view=jobs]').click()
                expect(page.locator('.job-card')).to_have_count(3)
                expect(page.get_by_role('button', name='Inspect result →').first).to_be_visible()
                page.locator('[data-inspect-job]').first.click()
                expect(page.locator('#inspector[open]')).to_be_visible()
                page.locator('#inspector .close-inspector').click()

                # Typed registration creates persisted domain records.
                page.locator('nav [data-view=manufacturing]').click()
                page.locator('[data-new-part]').first.click()
                page.locator('[name=name]').fill('Additional outdoor cover')
                page.locator('[name=grade_id]').select_option(index=1)
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                assert any(r['payload']['name'] == 'Additional outdoor cover'
                           for r in server.service.ledger.list('part'))
                page.reload()
                page.locator('nav [data-view=learning]').click()
                expect(page.locator('.proposal-card .badge')).to_have_text('accepted')
                page.set_viewport_size({'width': 390, 'height': 844})
                page.screenshot(path='/tmp/polyforge-engine-mobile.png', full_page=True)
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                assert not errors, errors
                print('PASS: POLYFORGE branding, manufacturing seed, assemblies, cycle analysis, '
                      'lot-held-out dataset, model job, advisory envelope/proposal/disposition, '
                      'form-preserving polling, worker inspection, part registration, persistence, mobile layout')
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == '__main__':
    run()
