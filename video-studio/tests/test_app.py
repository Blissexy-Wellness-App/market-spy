import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from werkzeug.serving import make_server
import auth
import time
from unittest.mock import patch

import app


class StudioTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_db = app.DB
        app.DB = Path(self.temp.name) / 'test.sqlite3'
        app.initialize()
        self.application = app.create_app()
        with app.connect() as con:
            auth.set_owner(con, 'owner', 'a-test-only-password')
        self.client = self.application.test_client()
        self.client.post('/api/login', json={'username':'owner','password':'a-test-only-password'})
        self.cookie = self.client.get_cookie(auth.COOKIE).value
        self.csrf = self.client.get('/api/session').json['csrf']
        self.server = make_server('127.0.0.1', 0, self.application, threaded=True)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        app.DB = self.old_db
        self.temp.cleanup()

    def request(self, method, path, data=None, headers=None):
        connection = http.client.HTTPConnection(*self.server.server_address)
        request_headers = {'Content-Type': 'application/json', 'Cookie': auth.COOKIE+'='+self.cookie, 'X-CSRF-Token':self.csrf}
        request_headers.update(headers or {})
        connection.request(method, path, json.dumps(data) if data is not None else None, request_headers)
        response = connection.getresponse()
        body = response.read()
        connection.close()
        return response.status, json.loads(body) if path.startswith('/api/') else body

    def create(self):
        code, result = self.request('POST', '/api/videos', {
            'title': '产后恢复的三个误区', 'platform': '小红书', 'status': '脚本',
            'script': '初版脚本', 'hook': '你也遇到过这个问题吗？'})
        self.assertEqual(code, 200)
        return result['id']

    def test_login_required_and_no_default_account(self):
        anonymous = self.application.test_client()
        self.assertEqual(anonymous.get('/').status_code, 302)
        self.assertEqual(anonymous.get('/api/videos').status_code, 401)
        self.assertEqual(anonymous.post('/api/videos', json={}).status_code, 401)
        with app.connect() as con:
            con.execute('DELETE FROM owner')
        self.assertEqual(anonymous.post('/api/login', json={'username':'owner','password':'wrong'}).status_code, 503)

    def test_one_time_browser_setup(self):
        with app.connect() as con:
            con.execute('DELETE FROM owner')
            con.execute('DELETE FROM sessions')
        client = self.application.test_client()
        token = 'test-setup-token-at-least-thirty-two-characters'
        with patch.dict('os.environ', {'STUDIO_SETUP_TOKEN': token}):
            self.assertFalse(client.get('/healthz').json['configured'])
            self.assertEqual(client.post('/api/setup', json={'token':'wrong','username':'owner','password':'long-test-password'}).status_code, 403)
            self.assertEqual(client.post('/api/setup', json={'token':token,'username':'owner','password':'short'}).status_code, 400)
            data = {'token':token,'username':'newowner','password':'new-owner-test-password'}
            self.assertEqual(client.post('/api/setup', json=data).status_code, 200)
            self.assertTrue(client.get('/healthz').json['configured'])
            self.assertEqual(client.post('/api/setup', json=data).status_code, 409)
            self.assertEqual(client.post('/api/login', json={'username':'newowner','password':'new-owner-test-password'}).status_code, 200)

    def test_setup_closed_without_token(self):
        with patch.dict('os.environ', {'STUDIO_SETUP_TOKEN': ''}):
            self.assertEqual(self.application.test_client().post('/api/setup', json={}).status_code, 503)

    def test_login_failures_throttled(self):
        client = self.application.test_client()
        for _ in range(5):
            response = client.post('/api/login', json={'username':'owner','password':'wrong'})
            self.assertEqual(response.status_code, 401)
        self.assertEqual(client.post('/api/login', json={'username':'owner','password':'a-test-only-password'}).status_code, 429)
        with app.connect() as con:
            con.execute('UPDATE login_attempts SET attempted=?', (int(time.time())-901,))
        self.assertEqual(client.post('/api/login', json={'username':'owner','password':'a-test-only-password'}).status_code, 200)

    def test_csrf_logout_and_session_expiry(self):
        self.assertEqual(self.client.post('/api/videos', json={}).status_code, 403)
        response = self.client.post('/api/logout', json={}, headers={'X-CSRF-Token':self.csrf})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get('/api/videos').status_code, 401)
        self.assertEqual(self.request('GET', '/api/videos')[0], 401)
        self.client.post('/api/login', json={'username':'owner','password':'a-test-only-password'})
        with app.connect() as con:
            con.execute('UPDATE sessions SET expires=0')
        self.assertEqual(self.client.get('/api/videos').status_code, 401)

    def test_password_reset_invalidates_sessions(self):
        with app.connect() as con:
            owner = con.execute('SELECT * FROM owner').fetchone()
            self.assertNotIn('a-test-only-password', owner['password_hash'])
            auth.set_owner(con, 'owner', 'replacement-test-password')
        self.assertEqual(self.client.get('/api/videos').status_code, 401)
        self.assertEqual(self.client.post('/api/login', json={'username':'owner','password':'a-test-only-password'}).status_code, 401)
        self.assertEqual(self.client.post('/api/login', json={'username':'owner','password':'replacement-test-password'}).status_code, 200)

    def test_https_cookie_headers_and_origin(self):
        self.application.config['PUBLIC_URL'] = 'https://studio.example.com'
        client = self.application.test_client()
        response = client.post('/api/login', json={'username':'owner','password':'a-test-only-password'}, base_url='https://studio.example.com')
        self.assertEqual(response.status_code, 200)
        cookie = response.headers['Set-Cookie']
        for flag in ('Secure', 'HttpOnly', 'SameSite=Strict'):
            self.assertIn(flag, cookie)
        self.assertIn('max-age=', response.headers['Strict-Transport-Security'])
        self.assertIn("frame-ancestors 'none'", response.headers['Content-Security-Policy'])
        self.assertEqual(client.post('/api/login', json={}, headers={'Origin':'https://evil.example'}, base_url='https://studio.example.com').status_code, 403)
        self.assertEqual(client.post('/api/login', data='{}', base_url='https://studio.example.com').status_code, 415)

    def test_create_update_and_revision_history(self):
        video_id = self.create()
        code, videos = self.request('GET', '/api/videos')
        self.assertEqual(code, 200)
        self.assertEqual(len(videos), 1)
        original = videos[0]
        self.assertEqual(original['id'], video_id)
        self.assertEqual(len(original['revisions']), 1)
        modified = {**original, 'script': '修改后的脚本', 'status': '剪辑'}
        self.assertEqual(self.request('PUT', f'/api/videos/{video_id}', modified)[0], 200)
        updated = self.request('GET', '/api/videos')[1][0]
        self.assertEqual(updated['status'], '剪辑')
        self.assertEqual([r['script'] for r in updated['revisions']], ['修改后的脚本', '初版脚本'])
        self.assertEqual(self.request('PUT', f'/api/videos/{video_id}', modified)[0], 409)
        restored = {**updated, 'script': original['script'], 'hook': original['hook']}
        self.assertEqual(self.request('PUT', f'/api/videos/{video_id}', restored)[0], 200)
        final = self.request('GET', '/api/videos')[1][0]
        self.assertEqual(final['script'], '初版脚本')
        self.assertEqual(len(final['revisions']), 3)

    def test_metrics_update_and_chronological_order(self):
        video_id = self.create()
        for date, views in [('2026-10-25', 100), ('2026-10-24', 50), ('2026-10-25', 130)]:
            code, _ = self.request('POST', f'/api/videos/{video_id}/metrics', {'date': date, 'views': views, 'likes': 10})
            self.assertEqual(code, 200)
        metrics = self.request('GET', '/api/videos')[1][0]['metrics']
        self.assertEqual([m['views'] for m in metrics], [50, 130])
        self.assertEqual(metrics[-1]['likes'], 10)

    def test_delete_cascades(self):
        video_id = self.create()
        self.request('POST', f'/api/videos/{video_id}/metrics', {'date': '2026-10-25', 'views': 20})
        self.assertEqual(self.request('DELETE', f'/api/videos/{video_id}')[0], 200)
        self.assertEqual(self.request('GET', '/api/videos')[1], [])
        with app.connect() as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM revisions').fetchone()[0], 0)
            self.assertEqual(con.execute('SELECT COUNT(*) FROM metrics').fetchone()[0], 0)

    def test_invalid_inputs_and_missing_video(self):
        for data in ({}, {'title': 'x', 'platform': 'unknown', 'status': '脚本'}, []):
            self.assertEqual(self.request('POST', '/api/videos', data)[0], 400)
        video_id = self.create()
        for data in ({'date': 'invalid'}, {'date': '2026-10-25', 'views': -1}, {'date': '2026-10-25', 'views': 1.5}):
            self.assertEqual(self.request('POST', f'/api/videos/{video_id}/metrics', data)[0], 400)
        self.assertEqual(self.request('DELETE', '/api/videos/9999')[0], 404)

    def test_data_persists_and_initialization_is_repeatable(self):
        self.create()
        app.initialize()
        self.assertEqual(len(self.request('GET', '/api/videos')[1]), 1)

    def test_static_assets_and_path_traversal(self):
        for path, expected in [('/', '映序'.encode()), ('/app.js', b'openEditor'), ('/style.css', b'@media')]:
            code, body = self.request('GET', path)
            self.assertEqual(code, 200)
            self.assertIn(expected, body)
        self.assertEqual(self.request('GET', '/../../app.py')[0], 404)

    def test_cross_origin_write_rejected(self):
        code, _ = self.request('POST', '/api/videos', {}, {'Origin': 'https://untrusted.example'})
        self.assertEqual(code, 403)


if __name__ == '__main__':
    unittest.main()
