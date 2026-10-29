"""Actual browser login, HttpOnly session, role visibility and sign-out."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright
from polyforge.access import AccessControl
from polyforge.server import make_server


def run():
    with tempfile.TemporaryDirectory() as directory:
        token = 'synthetic_researcher_credential_' + 'x' * 32
        access = AccessControl({'schema': 'polyforge.access_config/0.1', 'session_ttl_seconds': 600,
            'users': [{'user_id': 'researcher', 'role': 'researcher',
                       'token_sha256': hashlib.sha256(token.encode()).hexdigest()}]})
        server = make_server(Path(directory) / 'ledger.sqlite3', port=0, access=access)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'),
                    headless=True, args=['--no-sandbox'])
                page = browser.new_page(viewport={'width': 1280, 'height': 900})
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                origin = f'http://127.0.0.1:{server.server_port}'
                page.goto(origin)
                expect(page).to_have_url(origin + '/login')
                expect(page.locator('h1')).to_have_text('Open your workspace')
                page.locator('#access-token').fill(token)
                page.get_by_role('button', name='Sign in').click()
                expect(page).to_have_url(origin + '/')
                expect(page.locator('.top-actions')).to_contain_text('researcher · researcher')
                expect(page.locator('#integrity')).to_contain_text('verified', timeout=15000)
                self_cookie = next(c for c in page.context.cookies() if c['name'] == 'polyforge_session')
                assert self_cookie['httpOnly'] and self_cookie['sameSite'] == 'Strict'
                assert token not in page.content()
                assert page.evaluate('Object.keys(localStorage).length') == 0
                if os.environ.get('POLYFORGE_SCREENSHOT'):
                    page.screenshot(path=os.environ['POLYFORGE_SCREENSHOT'], full_page=True)
                page.get_by_role('button', name='Sign out').click()
                expect(page).to_have_url(origin + '/login')
                assert page.request.get(origin + '/api/state').status == 401
                assert not errors, errors
                assert server.service.ledger.list() == []
                browser.close()
                print('PASS: protected workspace, actual browser login/session, visible role, no token persistence, logout and unchanged ledger')
        finally:
            server.shutdown(); server.server_close(); thread.join(3)


if __name__ == '__main__':
    run()
