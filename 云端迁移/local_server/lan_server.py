"""
局域网版主报表系统服务。
绑定 0.0.0.0:8788，局域网设备用 http://192.168.6.27:8788/ 访问。
账号与业务数据全部存服务端 SQLite，多设备共享同一套数据。

启动： python lan_server.py
"""
import json
import os
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

import db

HOST = '0.0.0.0'
PORT = 8788
BASE = os.path.dirname(os.path.abspath(__file__))
PAGE_PATH = os.path.join(os.path.dirname(os.path.dirname(BASE)), '销售报表管理系统_局域网版.html')


def jbytes(obj):
    return json.dumps(obj, ensure_ascii=False).encode('utf-8')


def clean_account(row):
    d = dict(row)
    d.pop('pass_hash', None)
    if 'perms' in d:
        try:
            d['perms'] = json.loads(d['perms'] or '[]')
        except ValueError:
            d['perms'] = []
    if 'active' in d:
        d['active'] = bool(d['active'])
    return d


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        print('  ' + self.command + ' ' + self.path)

    def _send(self, status, obj):
        body = jbytes(obj)
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', 'Authorization,Content-Type')
        self.send_header('Access-Control-Allow-Methods', 'GET,POST,PUT,PATCH,DELETE,OPTIONS')
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        try:
            n = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            n = 0
        if not n:
            return {}
        return json.loads(self.rfile.read(n).decode('utf-8'))

    def _token(self):
        auth = self.headers.get('Authorization', '')
        return auth[7:].strip() if auth.lower().startswith('bearer ') else None

    def _app_user(self, conn):
        token = self._token()
        if not token:
            return None
        row = conn.execute(
            'SELECT a.* FROM app_sessions s JOIN app_accounts a ON a.user=s.user '
            'WHERE s.token=?', (token,)).fetchone()
        return dict(row) if row else None

    def do_OPTIONS(self):
        self._send(200, {})

    def do_GET(self):
        self._dispatch('GET')

    def do_POST(self):
        self._dispatch('POST')

    def do_PUT(self):
        self._dispatch('PUT')

    def do_PATCH(self):
        self._dispatch('PATCH')

    def do_DELETE(self):
        self._dispatch('DELETE')

    def _dispatch(self, method):
        path = urlparse(self.path).path
        try:
            if method == 'GET' and path in ('/', '/index.html', '/report'):
                if not os.path.exists(PAGE_PATH):
                    self._send(500, {'error': '缺少局域网版页面文件: ' + PAGE_PATH})
                    return
                with open(PAGE_PATH, 'rb') as f:
                    body = f.read()
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path.startswith('/api/app/'):
                self._api(method, path)
                return
            self._send(404, {'error': 'not found'})
        except Exception as e:
            self._send(500, {'error': str(e)})

    def _api(self, method, path):
        body = self._body() if method in ('POST', 'PUT', 'PATCH') else {}
        conn = db.connect()
        try:
            # 登录
            if path == '/api/app/login' and method == 'POST':
                user = str(body.get('user', '')).strip()
                row = conn.execute('SELECT * FROM app_accounts WHERE user=?', (user,)).fetchone()
                if not row or row['pass_hash'] != db.pwd_hash(body.get('pass', '')):
                    self._send(401, {'error': '账号或密码错误'})
                    return
                if not row['active']:
                    self._send(403, {'error': '账号已被禁用'})
                    return
                token = secrets.token_urlsafe(32)
                conn.execute('INSERT INTO app_sessions VALUES (?,?,?)', (token, user, db.now_iso()))
                conn.commit()
                self._send(200, {'token': token, 'account': clean_account(row)})
                return

            # 会话恢复
            if path == '/api/app/session' and method == 'GET':
                u = self._app_user(conn)
                self._send(200, {'account': clean_account(u) if u else None})
                return

            if path == '/api/app/logout' and method == 'POST':
                token = self._token()
                if token:
                    conn.execute('DELETE FROM app_sessions WHERE token=?', (token,))
                    conn.commit()
                self._send(200, {'ok': True})
                return

            # 以下接口都需要登录
            u = self._app_user(conn)
            if not u:
                self._send(401, {'error': '未登录或会话已过期'})
                return

            # 账号列表 / 新建（仅管理员）
            if path == '/api/app/accounts':
                if u['role'] != 'admin':
                    self._send(403, {'error': '仅管理员可管理账号'})
                    return
                if method == 'GET':
                    rows = conn.execute('SELECT * FROM app_accounts ORDER BY created').fetchall()
                    self._send(200, [clean_account(r) for r in rows])
                    return
                if method == 'POST':
                    user = str(body.get('user', '')).strip()
                    if not user or not body.get('pass'):
                        self._send(400, {'error': '账号和密码必填'})
                        return
                    if conn.execute('SELECT 1 FROM app_accounts WHERE user=?', (user,)).fetchone():
                        self._send(409, {'error': '账号已存在'})
                        return
                    perms = body.get('perms') or []
                    conn.execute('INSERT INTO app_accounts VALUES (?,?,?,?,?,?,?)', (
                        user, body.get('name') or user, db.pwd_hash(body['pass']),
                        body.get('role') or 'user',
                        json.dumps(perms, ensure_ascii=False), 1, db.now_iso()))
                    conn.commit()
                    self._send(201, {'ok': True})
                    return

            # 账号编辑 / 删除
            if path.startswith('/api/app/accounts/'):
                if u['role'] != 'admin':
                    self._send(403, {'error': '仅管理员可管理账号'})
                    return
                target = unquote(path.rsplit('/', 1)[-1])
                if method == 'PATCH':
                    row = conn.execute('SELECT * FROM app_accounts WHERE user=?', (target,)).fetchone()
                    if not row:
                        self._send(404, {'error': '账号不存在'})
                        return
                    fields = {}
                    for k in ('name', 'role', 'active'):
                        if k in body:
                            fields[k] = int(bool(body[k])) if k == 'active' else body[k]
                    if body.get('pass'):
                        fields['pass_hash'] = db.pwd_hash(body['pass'])
                    if 'perms' in body:
                        fields['perms'] = json.dumps(body['perms'], ensure_ascii=False)
                    if fields:
                        sql = 'UPDATE app_accounts SET ' + ','.join(k + '=?' for k in fields) + ' WHERE user=?'
                        conn.execute(sql, list(fields.values()) + [target])
                        conn.commit()
                    self._send(200, {'ok': True})
                    return
                if method == 'DELETE':
                    if target == u['user']:
                        self._send(400, {'error': '不能删除当前登录账号'})
                        return
                    if target == 'admin':
                        self._send(400, {'error': '默认管理员账号不能删除'})
                        return
                    conn.execute('DELETE FROM app_sessions WHERE user=?', (target,))
                    conn.execute('DELETE FROM app_accounts WHERE user=?', (target,))
                    conn.commit()
                    self._send(200, {'ok': True})
                    return

            # 业务数据 KV：按账号隔离，但同一账号跨设备共享
            if path == '/api/app/kv' and method == 'GET':
                rows = conn.execute('SELECT key,value FROM app_kv WHERE user=?', (u['user'],)).fetchall()
                self._send(200, {r['key']: r['value'] for r in rows})
                return

            if path.startswith('/api/app/kv/'):
                key = unquote(path.rsplit('/', 1)[-1])
                if method == 'PUT':
                    conn.execute('INSERT INTO app_kv(user,key,value) VALUES (?,?,?) '
                                 'ON CONFLICT(user,key) DO UPDATE SET value=excluded.value',
                                 (u['user'], key, body.get('value')))
                    conn.commit()
                    self._send(200, {'ok': True})
                    return
                if method == 'DELETE':
                    conn.execute('DELETE FROM app_kv WHERE user=? AND key=?', (u['user'], key))
                    conn.commit()
                    self._send(200, {'ok': True})
                    return

            self._send(404, {'error': 'unknown api'})
        finally:
            conn.close()


if __name__ == '__main__':
    db.init_db()
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print('局域网主报表系统已启动: http://' + HOST + ':' + str(PORT) + '/')
    print('本机访问: http://127.0.0.1:' + str(PORT) + '/')
    print('默认账号: admin / admin123')
    print('按 Ctrl+C 停止')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('\n服务已停止')
        srv.server_close()
