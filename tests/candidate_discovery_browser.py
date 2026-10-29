"""Molecular screening and directed research review in the existing workbench."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import threading

from playwright.sync_api import sync_playwright, expect
from polyforge.candidate_discovery_demo import seed_candidate_discovery
from polyforge.server import make_server


def run():
    with tempfile.TemporaryDirectory() as directory:
        server = make_server(Path(directory) / 'candidate-browser.db', port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            ids = seed_candidate_discovery(server.service)
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    executable_path=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'),
                    headless=True, args=['--no-sandbox'])
                page = browser.new_page(viewport={'width': 1440, 'height': 1100})
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                origin = f'http://127.0.0.1:{server.server_port}'
                page.goto(origin)
                page.locator('nav [data-view=programs]').click()
                page.locator('#active-program').select_option(ids['program_id'])
                page.locator('[data-compile-program]').click()
                expect(page.locator('[data-run-program]')).to_be_visible(timeout=30000)
                page.locator('[data-run-program]').click()
                expect(page.locator('.program-stages tbody tr')).to_have_count(8)
                expect(page.locator('.program-stages .badge').filter(has_text='succeeded')).to_have_count(8, timeout=120000)
                for stage, values in (
                    ('screen', ('phenol_alias', 'invalid', 'missing', 'selected_ids')),
                    ('unknown_reference', ('novel_fraction', 'null', 'reference_rows')),
                    ('screen_verify', ('verified_computation', 'worker_identity')),
                    ('brief_review', ('incomplete', 'missing_falsifier', 'challenges')),
                    ('complete_brief_review', ('ready_for_scientific_review',
                                             'scientific_truth_assessed', 'NOT_QUALIFIED')),
                ):
                    button = page.locator(f'[data-program-stage={stage}] [data-inspect]').first
                    identity = button.get_attribute('data-inspect')
                    assert identity
                    button.click()
                    expect(page.locator('#inspect-body')).to_contain_text(identity)
                    for value in values:
                        expect(page.locator('#inspect-body')).to_contain_text(value)
                    page.locator('#inspector .close-inspector').click()
                for key in ('candidate_artifact_id', 'reference_artifact_id'):
                    response = page.request.get(origin + '/api/artifacts/' + ids[key] + '/content')
                    assert response.status == 200
                    expected = server.service.ledger.get(ids[key])['payload']['sha256']
                    assert hashlib.sha256(response.body()).hexdigest() == expected
                if os.environ.get('POLYFORGE_SCREENSHOT'):
                    page.screenshot(path=os.environ['POLYFORGE_SCREENSHOT'], full_page=True)
                page.set_viewport_size({'width': 390, 'height': 844})
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                assert not errors, errors
                assert server.service.ledger.verify_chain()['valid']
                assert server.service.state()['physical_observations'] == 0
                browser.close()
                print('PASS: eight candidate discovery stages, rejected rows and unknown references, '
                      'directed review gaps, source downloads, mobile layout and no browser errors')
        finally:
            server.shutdown()
            server.server_close()
            thread.join(3)


if __name__ == '__main__':
    run()
