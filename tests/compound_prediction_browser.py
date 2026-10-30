"""Five-response controls and explicit confirmation holds in the existing UI."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading

from playwright.sync_api import sync_playwright, expect
from polyforge.server import make_server


def run():
    with tempfile.TemporaryDirectory() as directory:
        server = make_server(Path(directory) / 'compound-browser.sqlite3', port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'),
                    headless=True, args=['--no-sandbox'])
                page = browser.new_page(viewport={'width': 1440, 'height': 1100})
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                response = page.request.post(base + '/api/compound-prediction/demo', data={})
                assert response.status == 201, response.text()
                ids = response.json()
                assert ids['compilation_status'] == 'ready', ids
                again = page.request.post(base + '/api/compound-prediction/demo', data={}).json()
                assert again['program_id'] == ids['program_id'] and not again['created']
                page.goto(base)
                page.locator('nav [data-view=programs]').click()
                page.locator('[data-run-program]').click()
                expect(page.locator('.program-stages tbody tr')).to_have_count(8)
                expect(page.locator('.program-stages .badge').filter(has_text='succeeded')).to_have_count(8, timeout=240000)
                for stage, required in (
                    ('audit_evidence', ('research_data_ready', 'actual_measurement_rows', 'synthetic_control')),
                    ('fit_five_properties', ('all_retrospective_criteria_passed', 'viscosity', 'strength', 'uv_retention', 'uptake', 'leak')),
                    ('predict_properties', ('exact_rational_convex_witness', 'interval_radius', 'actual_compound_validation_established')),
                    ('hold_confirmation', ('blocked_missing_bindings', 'missing_planned_batch', 'procurement_authorized')),
                ):
                    page.locator(f'[data-program-stage={stage}] [data-inspect]').first.click()
                    expect(page.locator('#inspect-body')).to_contain_text(required[0], timeout=30000)
                    content = page.locator('#inspect-body').inner_text()
                    assert all(value in content for value in required), (stage, content)
                    page.locator('#inspector .close-inspector').click()
                collection = server.service.ledger.list('compound_collection_template')[-1]['payload']
                key = collection['artifact_ids'][0]
                original = server.service.ledger.get(key)['payload']
                downloaded = page.request.get(base + '/api/artifacts/' + key + '/content')
                assert downloaded.status == 200
                raw = downloaded.body()
                assert hashlib.sha256(raw).hexdigest() == original['sha256']
                template = json.loads(raw)
                assert len(template['rows']) == 34
                assert all(v['value'] is None and v['uncertainty'] is None for row in template['rows'] for v in row['responses'].values())
                for path in ('compound-evidence', 'compound-models', 'compound-confirmation'):
                    assert page.request.get(base + '/api/' + path).status == 200
                if os.environ.get('POLYFORGE_SCREENSHOT'):
                    page.screenshot(path=os.environ['POLYFORGE_SCREENSHOT'], full_page=True)
                page.set_viewport_size({'width': 390, 'height': 844})
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                state = server.service.state()
                assert state['physical_observations'] == 0 and state['integrity']['valid']
                assert not errors, errors
                browser.close()
                print('PASS: eight compound stages, five property heads, exact interpolation certificates, source/uncertainty inspectors, held confirmation, blank source-hashed collection download and mobile layout; no browser errors')
        finally:
            server.shutdown()
            server.server_close()
            thread.join(3)


if __name__ == '__main__':
    run()
