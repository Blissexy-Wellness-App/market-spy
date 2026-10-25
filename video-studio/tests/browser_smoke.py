"""Optional: run with a Python that has Playwright; requires a Chromium binary."""
import os
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    url = f'http://127.0.0.1:{port}'
    setup_token = secrets.token_urlsafe(32)
    password = secrets.token_urlsafe(20)
    env = dict(os.environ, VIDEO_STUDIO_DB=str(Path(tmp) / 'test.sqlite3'),
               PUBLIC_URL=url, STUDIO_SETUP_TOKEN=setup_token, TRUST_PROXY='0')
    gunicorn = str(ROOT / '.venv/bin/gunicorn')
    with open(Path(tmp) / 'server.log', 'w') as log:
        process = subprocess.Popen([gunicorn, '--no-control-socket', '--bind', f'127.0.0.1:{port}', 'app:create_app()'],
                                   cwd=ROOT, env=env, stdout=log, stderr=log)
        try:
            for _ in range(100):
                try:
                    urllib.request.urlopen(url + '/healthz', timeout=1).close()
                    break
                except OSError:
                    if process.poll() is not None:
                        raise RuntimeError('Gunicorn exited before readiness')
                    time.sleep(.1)
            else:
                raise RuntimeError('Gunicorn readiness timed out')
            with sync_playwright() as p:
                chromium = os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
                browser = p.chromium.launch(**({'executable_path': chromium} if chromium else {}))
                page = browser.new_page(viewport={'width':1440, 'height':1000})
                errors = []
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.goto(url)
                expect(page).to_have_url(url + '/login')
                page.get_by_role('link', name='首次使用？设置管理员账号').click()
                page.locator('[name=token]').fill(setup_token)
                page.locator('[name=username]').fill('owner')
                page.locator('[name=password]').fill(password)
                page.locator('[name=confirm]').fill(password)
                page.get_by_role('button', name='创建账号').click()
                expect(page).to_have_url(url + '/login')
                page.locator('[name=username]').fill('owner')
                page.locator('[name=password]').fill(password)
                page.get_by_role('button', name='登录工作台').click()
                expect(page).to_have_url(url + '/')
                page.get_by_role('button', name='创建第一个视频').click()
                page.locator('[name=title]').fill('端到端验证视频')
                page.get_by_role('button', name='插入分镜模板').click()
                page.get_by_role('button', name='保存视频', exact=True).click()
                expect(page.locator('.card')).to_have_count(1)
                page.get_by_role('button', name='记录数据', exact=True).click()
                page.locator('[name=views]').fill('1000')
                page.locator('[name=likes]').fill('80')
                page.get_by_role('button', name='保存数据', exact=True).click()
                expect(page.locator('#metrics-dialog')).not_to_be_visible()
                page.locator('[data-view=analytics]').click()
                expect(page.locator('#analytics')).to_contain_text('8.00%')
                page.reload()
                expect(page.locator('.card')).to_have_count(1)
                page.get_by_role('button', name='编辑脚本').click()
                page.locator('#script').fill('第二版脚本')
                page.get_by_role('button', name='保存视频', exact=True).click()
                expect(page.locator('#editor')).not_to_be_visible()
                page.get_by_role('button', name='编辑脚本').click()
                page.locator('#history summary').click()
                expect(page.locator('.revision')).to_have_count(2)
                page.on('dialog', lambda dialog: dialog.accept())
                page.locator('[data-restore="1"]').click()
                assert '核心内容' in page.locator('#script').input_value()
                page.get_by_role('button', name='保存视频', exact=True).click()
                expect(page.locator('#editor')).not_to_be_visible()
                page.set_viewport_size({'width':390,'height':844})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                page.get_by_role('button', name='退出登录').click()
                expect(page).to_have_url(url + '/login')
                assert page.request.get(url + '/api/videos').status == 401
                assert not errors, errors
                browser.close()
                print('PASS: setup, login, protected content, CRUD, revision restore, metrics, analytics, persistence, mobile, logout; no JS errors')
        finally:
            process.terminate()
            process.wait(timeout=10)
