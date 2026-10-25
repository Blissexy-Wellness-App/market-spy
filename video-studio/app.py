"""Authenticated video planning studio; Flask app served by Gunicorn in production."""
import argparse
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix
import auth

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get('VIDEO_STUDIO_DB', str(ROOT / 'data/studio.sqlite3')))
PLATFORMS = ('抖音', '小红书', '视频号', 'B站', 'TikTok', 'YouTube', 'Instagram')
STATUSES = ('选题', '脚本', '拍摄', '剪辑', '已发布')


def connect():
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys = ON')
    return con


def initialize():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with connect() as con:
        auth.initialize(con)
        con.executescript('''
        CREATE TABLE IF NOT EXISTS videos (
          id INTEGER PRIMARY KEY, title TEXT NOT NULL, platform TEXT NOT NULL,
          status TEXT NOT NULL, publish_date TEXT NOT NULL DEFAULT '',
          audience TEXT NOT NULL DEFAULT '', hook TEXT NOT NULL DEFAULT '',
          script TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
          url TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS revisions (
          id INTEGER PRIMARY KEY, video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
          hook TEXT NOT NULL, script TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS metrics (
          id INTEGER PRIMARY KEY, video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
          date TEXT NOT NULL, views INTEGER NOT NULL, likes INTEGER NOT NULL,
          comments INTEGER NOT NULL, shares INTEGER NOT NULL, saves INTEGER NOT NULL,
          UNIQUE(video_id, date));
        ''')


def now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def validate_video(data):
    fields = ('title', 'platform', 'status', 'publish_date', 'audience', 'hook', 'script', 'notes', 'url')
    result = {}
    for key in fields:
        value = data.get(key, '')
        if not isinstance(value, str) or len(value) > (50000 if key in ('script', 'notes') else 2000):
            raise ValueError('字段格式或长度不正确：' + key)
        result[key] = value.strip()
    if not result['title']:
        raise ValueError('请填写视频标题')
    if result['platform'] not in PLATFORMS or result['status'] not in STATUSES:
        raise ValueError('请选择有效的平台和制作阶段')
    if result['publish_date']:
        datetime.strptime(result['publish_date'], '%Y-%m-%d')
    if result['url'] and urlparse(result['url']).scheme not in ('http', 'https'):
        raise ValueError('发布链接必须以 http:// 或 https:// 开头')
    return result


def respond(status, data):
    return jsonify(data), status


def create_app():
    application = Flask(__name__, static_folder=None)
    public_url = (os.environ.get('PUBLIC_URL') or os.environ.get('RENDER_EXTERNAL_URL', '')).rstrip('/')
    if public_url:
        parsed = urlparse(public_url)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.path or parsed.query or parsed.fragment or parsed.username:
            raise ValueError('PUBLIC_URL must be an origin, e.g. https://studio.example.com')
        if parsed.scheme != 'https' and parsed.hostname not in ('localhost', '127.0.0.1'):
            raise ValueError('Public deployments require HTTPS')
        application.config['TRUSTED_HOSTS'] = [parsed.netloc, 'localhost', '127.0.0.1']
    application.config.update(MAX_CONTENT_LENGTH=150000, PUBLIC_URL=public_url)
    if os.environ.get('TRUST_PROXY') == '1':
        # Enable only behind a proxy that overwrites these headers and blocks direct access.
        application.wsgi_app = ProxyFix(application.wsgi_app, x_for=1, x_proto=1)
    initialize()
    auth.register(application, connect)

    @application.errorhandler(HTTPException)
    def http_error(error):
        return respond(error.code, {'error': error.description})

    @application.get('/healthz')
    def health():
        with connect() as con:
            configured = con.execute('SELECT 1 FROM owner WHERE id=1').fetchone() is not None
        return jsonify(status='ok', configured=configured)

    @application.get('/api/videos')
    def videos():
        with connect() as con:
            result = [dict(row) for row in con.execute('SELECT * FROM videos ORDER BY updated_at DESC, id DESC')]
            for video in result:
                video['metrics'] = [dict(r) for r in con.execute('SELECT * FROM metrics WHERE video_id=? ORDER BY date', (video['id'],))]
                video['revisions'] = [dict(r) for r in con.execute('SELECT * FROM revisions WHERE video_id=? ORDER BY id DESC', (video['id'],))]
        return jsonify(result)

    @application.get('/')
    @application.get('/login')
    @application.get('/setup')
    @application.get('/app.js')
    @application.get('/login.js')
    @application.get('/setup.js')
    @application.get('/style.css')
    def static_file():
        name = {'/': 'index.html', '/login': 'login.html', '/setup': 'setup.html'}.get(request.path, request.path.lstrip('/'))
        return send_from_directory(ROOT / 'static', name)

    application.add_url_rule('/api/videos', view_func=mutate, methods=['POST'])
    application.add_url_rule('/api/videos/<int:video_id>', view_func=lambda video_id: mutate(), methods=['PUT', 'DELETE'])
    application.add_url_rule('/api/videos/<int:video_id>/metrics', view_func=lambda video_id: mutate(), methods=['POST'], endpoint='metrics')
    return application


def mutate():
    try:
        data = {} if request.method == 'DELETE' and not request.content_length else request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValueError('请求必须为 JSON 对象')
        parts = request.path.strip('/').split('/')
        if parts[:2] != ['api', 'videos'] or len(parts) not in (2, 3, 4):
            return respond(404, {'error': '接口不存在'})
        video_id = int(parts[2]) if len(parts) > 2 else None
        with connect() as con:
            con.execute('BEGIN IMMEDIATE')
            previous = con.execute('SELECT * FROM videos WHERE id=?', (video_id,)).fetchone() if video_id else None
            if video_id and not previous:
                return respond(404, {'error': '视频不存在'})
            if len(parts) == 4 and parts[3] == 'metrics' and request.method == 'POST':
                date = data.get('date', '')
                datetime.strptime(date, '%Y-%m-%d')
                values = []
                for key in ('views', 'likes', 'comments', 'shares', 'saves'):
                    value = data.get(key, 0)
                    if type(value) is not int or not 0 <= value <= 10**12:
                        raise ValueError('统计数据必须是非负整数')
                    values.append(value)
                con.execute('''INSERT INTO metrics(video_id,date,views,likes,comments,shares,saves)
                  VALUES(?,?,?,?,?,?,?) ON CONFLICT(video_id,date) DO UPDATE SET
                  views=excluded.views, likes=excluded.likes, comments=excluded.comments,
                  shares=excluded.shares, saves=excluded.saves''', (video_id, date, *values))
            elif len(parts) == 3 and request.method == 'DELETE':
                con.execute('DELETE FROM videos WHERE id=?', (video_id,))
            elif (len(parts) == 2 and request.method == 'POST') or (len(parts) == 3 and request.method == 'PUT'):
                values = validate_video(data)
                if previous:
                    if data.get('updated_at') != previous['updated_at']:
                        return respond(409, {'error': '此视频已被其他窗口修改，请刷新后重试'})
                    con.execute('UPDATE videos SET ' + ','.join(k + '=?' for k in values) + ',updated_at=? WHERE id=?', (*values.values(), now(), video_id))
                else:
                    columns = ','.join(values)
                    video_id = con.execute(f'INSERT INTO videos({columns},updated_at) VALUES({",".join("?" for _ in range(len(values)+1))})', (*values.values(), now())).lastrowid
                if previous is None or previous['script'] != values['script'] or previous['hook'] != values['hook']:
                    con.execute('INSERT INTO revisions(video_id,hook,script,created_at) VALUES(?,?,?,?)', (video_id, values['hook'], values['script'], now()))
            else:
                return respond(404, {'error': '接口不存在'})
        return respond(200, {'id': video_id, 'ok': True})
    except (ValueError, TypeError, OverflowError):
        return respond(400, {'error': '请检查标题、平台、日期及数据格式；统计值需为非负整数'})
    except sqlite3.Error:
        return respond(500, {'error': '数据库操作失败，请检查服务器日志和磁盘状态'})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8000)
    args = parser.parse_args()
    if args.host not in ('127.0.0.1', 'localhost'):
        parser.error('Development server only supports loopback; use Gunicorn for deployment')
    create_app().run(host=args.host, port=args.port, debug=False)
