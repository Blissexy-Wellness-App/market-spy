"""Single-owner authentication with server-side, revocable sessions."""
import hashlib
import os
import secrets
import time

from flask import g, jsonify, redirect, request
from werkzeug.security import check_password_hash, generate_password_hash

COOKIE = 'studio_session'
LIFETIME = 12 * 60 * 60


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def initialize(con):
    con.executescript('''
    CREATE TABLE IF NOT EXISTS owner (
      id INTEGER PRIMARY KEY CHECK(id=1), username TEXT NOT NULL, password_hash TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS sessions (
      token_hash TEXT PRIMARY KEY, csrf TEXT NOT NULL, expires INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS login_attempts (
      key TEXT NOT NULL, attempted INTEGER NOT NULL);
    CREATE INDEX IF NOT EXISTS attempts_time ON login_attempts(attempted);
    ''')


def set_owner(con, username, password):
    if not username.strip() or len(username) > 100:
        raise ValueError('用户名需为 1–100 个字符')
    if not 12 <= len(password) <= 256:
        raise ValueError('密码需为 12–256 个字符')
    password_hash = generate_password_hash(password, method='scrypt')
    con.execute('INSERT INTO owner VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET username=excluded.username, password_hash=excluded.password_hash', (username.strip(), password_hash))
    con.execute('DELETE FROM sessions')
    con.execute('DELETE FROM login_attempts')


def register(app, connect):
    # Used for unknown usernames too, avoiding a fast path that reveals the owner name.
    dummy_hash = generate_password_hash(secrets.token_urlsafe(32), method='scrypt')

    def secure_cookie():
        return app.config['PUBLIC_URL'].startswith('https://')

    @app.before_request
    def protect():
        if request.path == '/healthz':
            return None
        if request.method in ('POST', 'PUT', 'DELETE', 'PATCH'):
            if not request.is_json:
                return jsonify(error='请使用 JSON 请求'), 415
            origin = request.headers.get('Origin')
            expected = app.config['PUBLIC_URL'] or request.host_url.rstrip('/')
            if origin and origin != expected:
                return jsonify(error='不允许跨站写入'), 403
        if request.path in ('/login', '/login.js', '/setup', '/setup.js', '/style.css', '/api/login', '/api/setup'):
            return None
        token = request.cookies.get(COOKIE, '')
        with connect() as con:
            row = con.execute('SELECT * FROM sessions WHERE token_hash=? AND expires>?', (digest(token), int(time.time()))).fetchone() if token else None
        if not row:
            if request.path.startswith('/api/'):
                return jsonify(error='请先登录'), 401
            return redirect('/login')
        g.session = dict(row)
        if request.method in ('POST', 'PUT', 'DELETE', 'PATCH') and not secrets.compare_digest(request.headers.get('X-CSRF-Token', ''), row['csrf']):
            return jsonify(error='登录验证已失效，请刷新后重试'), 403

    @app.after_request
    def headers(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        if secure_cookie():
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        return response

    @app.post('/api/login')
    def login():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error='请求格式错误'), 400
        username, password = data.get('username', ''), data.get('password', '')
        if not isinstance(username, str) or not isinstance(password, str) or len(username) > 100 or len(password) > 256:
            return jsonify(error='用户名或密码错误'), 400
        current = int(time.time())
        key = digest(request.remote_addr or 'unknown')
        with connect() as con:
            con.execute('BEGIN IMMEDIATE')
            con.execute('DELETE FROM login_attempts WHERE attempted<?', (current - 900,))
            owner = con.execute('SELECT * FROM owner WHERE id=1').fetchone()
            if owner is None:
                return jsonify(error='管理员尚未配置，请联系站点负责人完成初始化'), 503
            attempts = con.execute('SELECT COUNT(*) FROM login_attempts WHERE key=?', (key,)).fetchone()[0]
            if attempts >= 5:
                return jsonify(error='尝试次数过多，请在 15 分钟后重试'), 429, {'Retry-After': '900'}
            con.execute('INSERT INTO login_attempts VALUES(?,?)', (key, current))
            candidate_hash = owner['password_hash'] if username == owner['username'] else dummy_hash
            valid = check_password_hash(candidate_hash, password) and username == owner['username']
            if not valid:
                return jsonify(error='用户名或密码错误'), 401
            con.execute('DELETE FROM login_attempts WHERE key=?', (key,))
            con.execute('DELETE FROM sessions WHERE expires<=?', (current,))
            # Re-login replaces the current browser's session, without logging out other devices.
            old_token = request.cookies.get(COOKIE, '')
            con.execute('DELETE FROM sessions WHERE token_hash=?', (digest(old_token),))
            token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            con.execute('INSERT INTO sessions VALUES(?,?,?)', (digest(token), csrf, current + LIFETIME))
        response = jsonify(ok=True)
        response.set_cookie(COOKIE, token, max_age=LIFETIME, httponly=True, secure=secure_cookie(), samesite='Strict', path='/')
        return response

    @app.post('/api/setup')
    def setup():
        configured_token = os.environ.get('STUDIO_SETUP_TOKEN', '')
        if len(configured_token) < 32:
            return jsonify(error='首次启用未开放，请在托管平台配置首次启用密钥'), 503
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error='请求格式错误'), 400
        token = data.get('token', '')
        if not isinstance(token, str) or not secrets.compare_digest(digest(token), digest(configured_token)):
            return jsonify(error='首次启用密钥不正确'), 403
        username, password = data.get('username'), data.get('password')
        if not isinstance(username, str) or not isinstance(password, str):
            return jsonify(error='请填写用户名和密码'), 400
        try:
            with connect() as con:
                con.execute('BEGIN IMMEDIATE')
                if con.execute('SELECT 1 FROM owner WHERE id=1').fetchone():
                    return jsonify(error='管理员已创建，请直接登录'), 409
                set_owner(con, username, password)
        except ValueError as error:
            return jsonify(error=str(error)), 400
        return jsonify(ok=True)

    @app.get('/api/session')
    def session_info():
        return jsonify(csrf=g.session['csrf'])

    @app.post('/api/logout')
    def logout():
        with connect() as con:
            con.execute('DELETE FROM sessions WHERE token_hash=?', (g.session['token_hash'],))
        response = jsonify(ok=True)
        response.delete_cookie(COOKIE, httponly=True, secure=secure_cookie(), samesite='Strict', path='/')
        return response
