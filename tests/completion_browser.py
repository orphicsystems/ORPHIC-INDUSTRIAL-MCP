"""Actual browser research/manufacturing programs and source-bound inspection."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright
from polyforge.completion_demo import seed_research_completion, seed_manufacturing_completion
from polyforge.server import make_server


def run():
    profile = os.environ.get('POLYFORGE_COMPLETION_PROFILE', 'research')
    if profile not in {'research', 'manufacturing'}:
        raise ValueError('Select research or manufacturing control')
    prepare = seed_research_completion if profile == 'research' else seed_manufacturing_completion
    inspections = (
        ('inverse', ('computational_proposals', 'procurement_authorized')),
        ('pilot', ('blocked_missing_inputs', 'NOT_QUALIFIED')),
        ('filling', ('checkpointed', 'volume_balance_error_m3')),
        ('filling_resume', ('filled', 'physical_qualification_established')),
        ('temporal_unknown', ('unresolved', 'covariance')),
    ) if profile == 'research' else (
        ('mould', ('generated_for_engineering_review', 'tool_cutting_authorized', 'files')),
        ('plate_cam', ('prepared_for_simulation_review', 'plate.nc', 'tool_cutting_authorized')),
        ('commercial_invoice', ('draft_prepared', '22.71', 'invoice_issued')),
        ('commercial_stock', ('available_quantity', 'reserved_quantity')),
        ('exchange_import', ('reported_unverified', 'physical_qualification_established')),
        ('exchange_verify', ('verified_computation', 'network_contacted')),
    )
    with tempfile.TemporaryDirectory() as directory:
        server = make_server(Path(directory) / 'ledger.sqlite3', port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            ids = prepare(server.service)
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'),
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
                expect(page.locator('.program-stages tbody tr')).to_have_count(14)
                expect(page.locator('.program-stages .badge').filter(has_text='succeeded')).to_have_count(14, timeout=180000)
                for stage, values in inspections:
                    button = page.locator(f'[data-program-stage={stage}] [data-inspect]').first
                    identity = button.get_attribute('data-inspect')
                    assert identity
                    button.click()
                    expect(page.locator('#inspect-body')).to_contain_text(identity)
                    for value in values:
                        expect(page.locator('#inspect-body')).to_contain_text(value)
                    page.locator('#inspector .close-inspector').click()
                program = next(p for p in server.service.state()['platform']['programs'] if p['id'] == ids['program_id'])
                original = program['latest_run']
                response = page.request.post(origin + '/api/workflows/' + original['id'] + '/checkpoint', data={})
                assert response.status == 201, response.text()
                checkpoint = response.json()
                response = page.request.post(origin + '/api/workflows/' + checkpoint['id'] + '/resume',
                                             data={'request_key': profile + '-browser-continuation'})
                assert response.status == 202, response.text()
                expect(page.locator('#program-detail')).to_contain_text(response.json()['id'], timeout=30000)
                expect(page.locator('.program-stages .badge').filter(has_text='succeeded')).to_have_count(14, timeout=30000)
                for artifact in server.service.ledger.list('evidence_artifact')[:3]:
                    response = page.request.get(origin + '/api/artifacts/' + artifact['id'] + '/content')
                    assert response.status == 200
                    assert hashlib.sha256(response.body()).hexdigest() == artifact['payload']['sha256']
                if os.environ.get('POLYFORGE_SCREENSHOT'):
                    page.screenshot(path=os.environ['POLYFORGE_SCREENSHOT'], full_page=True)
                page.set_viewport_size({'width': 390, 'height': 844})
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                assert not errors, errors
                assert server.service.ledger.verify_chain()['valid']
                assert server.service.state()['physical_observations'] == 0
                browser.close()
                print(f'PASS: {profile} 14-stage program, held/unknown/draft outcomes, source downloads, '
                      'checkpoint/resume, mobile layout and no browser errors')
        finally:
            server.shutdown(); server.server_close(); thread.join(3)


if __name__ == '__main__':
    run()
