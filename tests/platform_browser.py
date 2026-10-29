"""Isolated real-browser exercise of POLYFORGE v0.3 scientific/lifecycle views.

Requires Playwright and Chromium. Uses temporary storage and explicitly synthetic
inputs; never installs dependencies or contacts arbitrary external equipment.
"""
import json
import math
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import expect, sync_playwright
from polyforge.engine_demo import seed_engine
from polyforge.server import make_server


def run():
    with tempfile.TemporaryDirectory() as temp:
        server = make_server(Path(temp) / 'platform.sqlite3', port=0)
        seed_engine(server.service)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'),
                                            headless=True, args=['--no-sandbox'])
                page = browser.new_page(viewport={'width': 1440, 'height': 1100})
                errors = []
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.goto(f'http://127.0.0.1:{server.server_port}')
                expect(page).to_have_title('POLYFORGE · Materials discovery')
                page.locator('nav [data-view=artifacts]').click()
                expect(page.get_by_role('heading', name='Sources, signals, and original files.')).to_be_visible()

                def upload(name, raw, mime):
                    page.locator('[data-upload-artifact]').first.click()
                    page.locator('[name=file]').set_input_files({'name': name, 'mimeType': mime, 'buffer': raw})
                    page.locator('[name=nature]').select_option('synthetic')
                    page.locator('#editor-form [type=submit]').click()
                    expect(page.locator('#editor')).not_to_be_visible(timeout=30000)
                    return server.service.ledger.list('evidence_artifact')[-1]

                curve = b'time,signal\n0,2\n1,4\n2,6\n'
                source = upload('curve.csv', curve, 'text/csv')
                with page.expect_download() as event:
                    page.get_by_role('link', name='↓ curve.csv', exact=True).click()
                assert Path(event.value.path()).read_bytes() == curve
                page.locator('[data-platform-operation=derive_curve_features]').click()
                page.locator('[name=artifact_id]').select_option(source['id'])
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                expect(page.locator('#platform-transform-results [data-inspect]')).to_have_count(1, timeout=30000)
                transform = server.service.ledger.list('transform_run')[-1]
                assert transform['payload']['features']['trapezoidal_area'] == 8
                assert transform['payload']['nature'] == 'synthetic'
                assert server.service.artifacts.read(source['id']) == curve

                page.locator('nav [data-view=processes]').click()
                page.locator('[data-create-material-profile]').click()
                page.locator('[name=grade_id]').select_option(index=1)
                page.locator('[name=polymer_family]').fill('ASA')
                page.locator('[name=supported_routes][value=injection_moulding]').check()
                page.locator('[name=source_ids]').first.check()
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                expect(page.locator('#platform-material-profiles .dataset-card')).to_have_count(1)
                page.locator('[data-create-process-route]').click()
                page.locator('[name=material_profile_id]').select_option(index=1)
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                page.locator('[data-platform-operation=compile_manufacturing_plan]').click()
                page.locator('[name=route_id]').select_option(index=1)
                page.locator('[name=machine_id]').select_option(index=1)
                page.locator('[name=tool_id]').select_option(index=1)
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                for _ in range(200):
                    plans = server.service.ledger.list('manufacturing_plan')
                    if plans:
                        break
                    time.sleep(0.05)
                assert plans[-1]['payload']['plan']['machine_write_enabled'] is False
                page.locator('[data-platform-operation=assess_material_efficiency]').click()
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                for _ in range(200):
                    accounts = server.service.ledger.list('material_efficiency_assessment')
                    if accounts:
                        break
                    time.sleep(0.05)
                assert accounts[-1]['payload']['accepted_yield'] == 0.8
                assert accounts[-1]['payload']['discarded_loss_g'] == 12
                page.locator('nav [data-view=artifacts]').click()

                values = upload('measurements.csv', b'value,uncertainty\n<0.1,0.01\n1.2,0.03\n', 'text/csv')
                page.locator('[data-platform-operation=ingest_measurement_csv]').click()
                page.locator('[name=artifact_id]').select_option(values['id'])
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                expect(page.locator('#platform-transform-results [data-inspect]')).to_have_count(2, timeout=30000)
                observations = server.service.ledger.list('observation')
                assert any(o['payload']['qualifier'] == '<' and o['payload']['value'] == 0.1 for o in observations)

                coords = upload('water.xyz', b'3\nSynthetic coordinate fixture\nO 0 0 0\nH 1 0 0\nH 0 1 0\n', 'chemical/x-xyz')
                page.locator('[data-platform-operation=import_geometry]').click()
                page.locator('[name=artifact_id]').select_option(coords['id'])
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                # Scene parsing is a real backend operation; native rendering belongs to Bevy.
                for _ in range(200):
                    scenes = server.service.ledger.list('scene_geometry')
                    if scenes:
                        break
                    time.sleep(0.05)
                assert len(scenes[-1]['payload']['positions']) == 3
                assert scenes[-1]['payload']['bounds'] == {'min': [0, 0, 0], 'max': [1, 1, 0]}

                page.locator('nav [data-view=research]').click()
                page.locator('[data-platform-operation=fit_bayesian_process_model]').first.click()
                page.locator('[name=dataset_id]').select_option(index=1)
                page.locator('[name=noise_mode]').select_option('noise_std')
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                expect(page.locator('#platform-bayes-models .model-card')).to_have_count(1, timeout=30000)
                bayes = server.service.ledger.list('bayesian_model')[-1]
                assert bayes['payload']['holdout']['count'] == 7
                assert bayes['payload']['nature'] == 'synthetic'
                page.locator('[data-platform-operation=propose_model_experiments]').click()
                page.locator('[name=model_id]').select_option(bayes['id'])
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                expect(page.locator('#platform-acquisition-results [data-inspect]')).to_have_count(1, timeout=30000)
                proposal = server.service.ledger.list('model_experiment_proposal')[-1]
                assert len(proposal['payload']['selected']) <= 2

                page.locator('[data-create-question]').click()
                page.locator('[name=name]').fill('Outdoor mass variation')
                page.locator('[name=question]').fill('Which retained observations distinguish lot effects from pressure response?')
                page.locator('[name=requirement_refs]').first.check()
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                assert server.service.ledger.list('research_question')

                page.locator('nav [data-view=lifecycle]').click()
                page.locator('[data-create-qualification]').first.click()
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                page.locator('[data-evaluate-qualification]').click()
                page.locator('[name=qualification_plan_id]').select_option(index=1)
                for checkbox in page.locator('[name=inspection_ids]').all():
                    checkbox.check()
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                expect(page.locator('.qualification-checks')).to_be_visible(timeout=30000)
                evaluation = server.service.ledger.list('qualification_evaluation')[-1]
                assert evaluation['payload']['status'] == 'inconclusive'
                assert evaluation['payload']['release_granted'] is False

                page.locator('[data-create-quote]').click()
                page.locator('[name=assembly_id]').select_option(index=1)
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                expect(page.locator('#platform-quote-results .model-card')).to_be_visible(timeout=30000)
                quote = server.service.ledger.list('quote_assessment')[-1]
                assert math.isclose(quote['payload']['allocated_unit_cost'], (100 / .95 * 5 + 100 + 200 + 100) / 100)
                assert server.service.ledger.list('offer_revision')[-1]['payload']['publication_status'] == 'not_published'
                page.evaluate('window.scrollTo(0,0)')
                page.screenshot(path='/tmp/polyforge-platform-lifecycle.png', full_page=True)

                page.locator('nav [data-view=tools]').click()
                expect(page.locator('.capability-card')).to_have_count(5, timeout=30000)
                response = page.request.get(f'http://127.0.0.1:{server.server_port}/api/capabilities').json()
                registered = {c['name']: bool(c.get('adapter_registered') or c.get('registered')) for c in response['external_tools']}
                if registered.get('COSMolKit'):
                    page.locator('[data-platform-operation=analyze_structure]').click()
                    page.locator('#editor-form [type=submit]').click()
                    expect(page.locator('#editor')).not_to_be_visible()
                    expect(page.locator('#platform-tool-results [data-inspect]')).to_have_count(2, timeout=60000)
                    assert server.service.ledger.list('molecular_analysis')[-1]['payload'].get('status') != 'failed'
                if registered.get('PolyMetriX'):
                    page.locator('[data-platform-operation=describe_polymer]').click()
                    page.locator('#editor-form [type=submit]').click()
                    expect(page.locator('#editor')).not_to_be_visible()
                    for _ in range(600):
                        described = server.service.ledger.list('descriptor_result')
                        if described:
                            break
                        time.sleep(0.05)
                    assert described, 'Registered PolyMetriX operation did not retain a result'

                page.locator('nav [data-view=workflows]').click()
                page.locator('[data-create-workflow]').click()
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                expect(page.locator('#platform-workflow-plans .dataset-card')).to_have_count(1)
                if registered.get('GROMACS'):
                    page.locator('[data-run-workflow]').click()
                    for _ in range(1200):
                        simulations = server.service.ledger.list('md_simulation')
                        if simulations:
                            break
                        time.sleep(0.05)
                    assert simulations, 'Registered GROMACS workflow did not retain an MD result'
                    assert simulations[-1]['payload'].get('status') != 'failed'
                page.locator('nav [data-view=implementation]').click()
                page.locator('[data-reload-platform]').click()
                expect(page.locator('.implementation-card').first).to_be_visible(timeout=30000)
                assert page.locator('.implementation-card').count() > 20
                page.locator('[data-platform-operation=audit_work_orders]').click()
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                expect(page.locator('[data-revise-order]').first).to_be_visible(timeout=30000)
                old_order = server.service.ledger.list('work_order')[0]
                page.locator('[data-revise-order]').first.click()
                page.locator('[name=actor]').fill('Platform browser operator')
                page.locator('[name=reason]').fill('Retain a planned revision without reassigning historical cycles.')
                page.locator('#editor-form [type=submit]').click()
                expect(page.locator('#editor')).not_to_be_visible()
                for _ in range(200):
                    orders = server.service.ledger.list('work_order')
                    if len(orders) == 4:
                        break
                    time.sleep(0.05)
                assert len(orders) == 4
                assert orders[-1]['payload']['supersedes'] == old_order['id']
                assert sum(c['payload']['work_order_id'] == old_order['id'] for c in server.service.ledger.list('cycle')) == 8

                page.locator('nav [data-view=jobs]').click()
                page.locator('[data-submit-job]').click()
                operations = page.locator('[name=operation] option').all_text_contents()
                assert 'fit bayesian process model' in operations and 'derive curve features' in operations
                page.locator('#editor .close-dialog').first.click()
                for name in ['processes', 'implementation', 'gateway', 'artifacts', 'research', 'lifecycle', 'workflows', 'tools']:
                    page.locator(f'nav [data-view={name}]').click()
                page.set_viewport_size({'width': 390, 'height': 844})
                page.screenshot(path='/tmp/polyforge-platform-mobile-diagnostic.png', full_page=True)
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                page.screenshot(path='/tmp/polyforge-platform-mobile.png', full_page=True)
                assert not errors, errors
                print('PASS: retained upload/download, curve integration/censoring imports, geometry parsing, '
                      'Bayesian model/acquisition, research question, synthetic qualification boundary, '
                      'material forms/routes/efficiency, draft quote arithmetic, registered scientific adapters, workflow compilation/execution, '
                      'operating-order audit/immutable revision, dynamic operation discovery, platform navigation, mobile layout')
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == '__main__':
    run()
