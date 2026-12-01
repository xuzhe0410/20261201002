"""
海石销售报表 · 本地模拟云端服务
用 Python 标准库实现，零第三方依赖。

启动： python server.py
访问： http://127.0.0.1:8787/

提供：
  1. 静态托管 index.html / cloud-mock.js
  2. 认证模拟：手机号 OTP、微信登录、会话恢复、退出
  3. 类 PostgREST 接口：GET/POST/PATCH/DELETE /api/rest/v1/<table>
  4. 按 owner_id 强制过滤，模拟云端 RLS 行隔离

切换到真实云端时，前端只需把 cloud-mock.js 换成云端 SDK，业务代码不改。
"""
import hashlib
import json
import os
import secrets
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import db

HOST = '127.0.0.1'
PORT = 8787
BASE = os.path.dirname(os.path.abspath(__file__))
TEST_PHONE = '13800138000'
TEST_CODE = '123456'

OP_SQL = {
    'eq': '=', 'neq': '!=', 'gt': '>', 'gte': '>=', 'lt': '<', 'lte': '<=',
    'like': 'LIKE', 'ilike': 'LIKE',
}


def jbytes(obj):
    return json.dumps(obj, ensure_ascii=False).encode('utf-8')


def user_for_phone(phone):
    """固定测试手机号对应已导入数据的 owner；其它手机号生成独立账号用于隔离验证。"""
    if phone == TEST_PHONE:
        return {'id': db.ADMIN_ID, 'name': db.ADMIN_NAME, 'phone': phone}
    uid = 'u_' + hashlib.sha1(phone.encode('utf-8')).hexdigest()[:12]
    return {'id': uid, 'name': '测试用户' + phone[-4:], 'phone': phone}


def allowed_cols(table):
    return set(db.FIELDS.get(table, []))


def normalize_value(table, col, val):
    if col in db.BOOL_FIELDS.get(table, ()):
        return 1 if str(val).lower() in ('true', '1') else 0
    if col in db.NUM_FIELDS.get(table, ()):
        try:
            return float(val)
        except (TypeError, ValueError):
            return val
    return val


def build_condition(table, col, op, val, args):
    """返回 SQL 片段；不合法列名直接丢弃，避免注入。"""
    if col not in allowed_cols(table):
        return None
    if op == 'is':
        return '"' + col + '" IS NULL' if str(val).lower() == 'null' else None
    if op == 'in':
        vals = [normalize_value(table, col, x) for x in str(val).strip('()').split(',')]
        if not vals:
            return None
        args.extend(vals)
        return '"' + col + '" IN (' + ','.join(['?'] * len(vals)) + ')'
    if op in ('like', 'ilike'):
        args.append(str(val).replace('*', '%'))
        return '"' + col + '" LIKE ?'
    sqlop = OP_SQL.get(op, '=')
    args.append(normalize_value(table, col, val))
    return '"' + col + '" ' + sqlop + ' ?'


def parse_or(raw):
    s = (raw or '').strip()
    if s.startswith('(') and s.endswith(')'):
        s = s[1:-1]
    out = []
    for seg in s.split(','):
        parts = seg.strip().split('.')
        if len(parts) >= 3:
            out.append((parts[0], parts[1], '.'.join(parts[2:])))
    return out


def build_where(table, query, user_id):
    args = [user_id]
    clauses = ['"owner_id" = ?']          # 模拟 RLS：任何用户只能触碰自己的行
    for key in query:
        if key in ('select', 'order', 'limit', 'offset', 'or', 'count'):
            continue
        raw = query[key][0]
        if '.' in raw:
            op, val = raw.split('.', 1)
        else:
            op, val = 'eq', raw
        cond = build_condition(table, key, op, val, args)
        if cond:
            clauses.append(cond)
    or_parts = []
    for key in query:
        if key != 'or':
            continue
        for col, op, val in parse_or(query[key][0]):
            cond = build_condition(table, col, op, val, args)
            if cond:
                or_parts.append(cond)
    if or_parts:
        clauses.append('(' + ' OR '.join(or_parts) + ')')
    return ' AND '.join(clauses), args


def select_sql(table, query):
    raw = (query.get('select') or ['*'])[0].strip()
    if raw == '*' or not raw:
        return '*', ['*']
    cols = [c.strip() for c in raw.split(',') if c.strip() in allowed_cols(table)]
    if not cols:
        cols = ['id']
    return ','.join('"' + c + '"' for c in cols), cols


def order_sql(table, query):
    raw = (query.get('order') or ['id.desc'])[0]
    bits = raw.split('.')
    col = bits[0] if bits[0] in allowed_cols(table) else 'id'
    direction = 'DESC' if len(bits) > 1 and bits[1].lower() == 'desc' else 'ASC'
    return '"' + col + '" ' + direction


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        print('  ' + self.command + ' ' + self.path)

    def _send(self, status, obj, headers=None):
        body = jbytes(obj)
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', 'Authorization,Content-Type,Prefer')
        self.send_header('Access-Control-Allow-Methods', 'GET,POST,PATCH,DELETE,OPTIONS')
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, body, mime):
        self.send_response(200)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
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

    def _user(self):
        auth = self.headers.get('Authorization', '')
        if not auth.lower().startswith('bearer '):
            return None
        token = auth[7:].strip()
        conn = db.connect()
        try:
            row = conn.execute(
                'SELECT u.* FROM local_sessions s JOIN local_users u ON u.id=s.user_id '
                'WHERE s.token=?', (token,)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def do_OPTIONS(self):
        self._send(200, {})

    def do_GET(self):
        self._dispatch('GET')

    def do_POST(self):
        self._dispatch('POST')

    def do_PATCH(self):
        self._dispatch('PATCH')

    def do_DELETE(self):
        self._dispatch('DELETE')

    def _dispatch(self, method):
        p = urlparse(self.path)
        path, q = p.path, parse_qs(p.query, keep_blank_values=True)
        try:
            if method == 'GET' and path in ('/', '/index.html'):
                with open(os.path.join(BASE, 'index.html'), 'rb') as f:
                    self._send_bytes(f.read(), 'text/html; charset=utf-8')
                return
            if method == 'GET' and path == '/cloud-mock.js':
                with open(os.path.join(BASE, 'cloud-mock.js'), 'rb') as f:
                    self._send_bytes(f.read(), 'application/javascript; charset=utf-8')
                return
            if path.startswith('/api/auth/'):
                self._auth(method, path)
                return
            if path.startswith('/api/rest/v1/'):
                self._rest(method, path.rsplit('/', 1)[-1], q)
                return
            self._send(404, {'error': 'not found'})
        except Exception as e:
            self._send(500, {'error': str(e)})

    # ---------------- 认证模拟 ----------------
    def _auth(self, method, path):
        body = self._body() if method == 'POST' else {}
        conn = db.connect()
        try:
            if path == '/api/auth/send-otp':
                phone = str(body.get('phone', '')).strip()
                if len(phone) != 11 or not phone.isdigit():
                    self._send(400, {'error': '请输入 11 位手机号'})
                    return
                vid = secrets.token_hex(8)
                conn.execute('INSERT INTO local_otps VALUES (?,?,?,?)',
                             (vid, phone, TEST_CODE,
                              (datetime.now() + timedelta(minutes=5)).strftime('%Y-%m-%dT%H:%M:%SZ')))
                conn.commit()
                existing = bool(conn.execute('SELECT 1 FROM local_users WHERE phone=?', (phone,)).fetchone())
                self._send(200, {'data': {'verificationId': vid, 'isExistingUser': existing,
                                          'mockCode': TEST_CODE}, 'error': None})
                return

            if path == '/api/auth/verify-otp':
                phone = str(body.get('phone', '')).strip()
                vid = str(body.get('verificationId', ''))
                code = str(body.get('token', '')).strip()
                row = conn.execute('SELECT * FROM local_otps WHERE verification_id=?', (vid,)).fetchone()
                if not row or row['phone'] != phone or row['code'] != code:
                    self._send(400, {'error': '验证码错误或已过期（本地模拟码 ' + TEST_CODE + '）'})
                    return
                u = user_for_phone(phone)
                conn.execute('INSERT OR IGNORE INTO local_users VALUES (?,?,?,?)',
                             (u['id'], u['name'], phone, db.now_iso()))
                token = secrets.token_urlsafe(32)
                conn.execute('INSERT INTO local_sessions VALUES (?,?,?)',
                             (token, u['id'], db.now_iso()))
                conn.commit()
                self._send(200, {'data': {'user': u, 'access_token': token}, 'error': None})
                return

            if path == '/api/auth/wechat':
                u = user_for_phone(TEST_PHONE)
                u = dict(u)
                u['name'] = '微信用户-管理员'
                conn.execute('INSERT OR IGNORE INTO local_users VALUES (?,?,?,?)',
                             (u['id'], u['name'], '', db.now_iso()))
                token = secrets.token_urlsafe(32)
                conn.execute('INSERT INTO local_sessions VALUES (?,?,?)',
                             (token, u['id'], db.now_iso()))
                conn.commit()
                self._send(200, {'data': {'user': u, 'access_token': token}, 'error': None})
                return

            if path == '/api/auth/session':
                user = self._user()
                self._send(200, {'data': ({'user': user} if user else None), 'error': None})
                return

            if path == '/api/auth/signout':
                auth = self.headers.get('Authorization', '')
                if auth.lower().startswith('bearer '):
                    conn.execute('DELETE FROM local_sessions WHERE token=?', (auth[7:].strip(),))
                    conn.commit()
                self._send(200, {'error': None})
                return
            self._send(404, {'error': 'unknown auth endpoint'})
        finally:
            conn.close()

    # ---------------- 类 PostgREST 接口 ----------------
    def _rest(self, method, table, q):
        if table not in db.FIELDS:
            self._send(404, {'error': 'table not found: ' + table})
            return
        user = self._user()
        if not user:
            self._send(401, {'error': 'not signed in'})
            return
        conn = db.connect()
        try:
            if method == 'GET':
                self._rest_get(conn, table, q, user)
            elif method == 'POST':
                self._rest_post(conn, table, user)
            elif method == 'PATCH':
                self._rest_patch(conn, table, q, user)
            elif method == 'DELETE':
                self._rest_delete(conn, table, q, user)
            else:
                self._send(405, {'error': 'method not allowed'})
        finally:
            conn.close()

    def _rest_get(self, conn, table, q, user):
        where, args = build_where(table, q, user['id'])
        cols_sql, cols = select_sql(table, q)
        order = order_sql(table, q)
        try:
            limit = max(1, min(5000, int((q.get('limit') or ['1000'])[0])))
            offset = max(0, int((q.get('offset') or ['0'])[0]))
        except ValueError:
            limit, offset = 1000, 0
        rows = conn.execute(
            'SELECT ' + cols_sql + ' FROM ' + table + ' WHERE ' + where +
            ' ORDER BY ' + order + ' LIMIT ? OFFSET ?', args + [limit, offset]).fetchall()
        want_count = ((q.get('count') or [''])[0] == 'exact'
                      or 'count=exact' in self.headers.get('Prefer', ''))
        headers = {}
        if want_count:
            total = conn.execute('SELECT COUNT(*) FROM ' + table + ' WHERE ' + where, args).fetchone()[0]
            last = offset + len(rows) - 1
            headers['Content-Range'] = str(offset) + '-' + str(max(offset, last)) + '/' + str(total)
        data = [db.serialize(table, r, cols) for r in rows]
        self._send(200, data, headers)

    def _rest_post(self, conn, table, user):
        body = self._body()
        rows = body if isinstance(body, list) else [body]
        writable = set(db.FIELDS[table][4:]) | {'owner_name'}
        saved = []
        for r in rows:
            clean = {k: v for k, v in r.items() if k in writable and v != ''}
            clean['owner_id'] = user['id']
            clean.setdefault('owner_name', user.get('name'))
            for c in db.BOOL_FIELDS.get(table, ()):
                if c in clean:
                    clean[c] = 1 if clean[c] else 0
            for c in db.NUM_FIELDS.get(table, ()):
                if c in clean and clean[c] is not None:
                    try:
                        clean[c] = float(clean[c])
                    except (TypeError, ValueError):
                        clean[c] = 0.0
            keys = list(clean.keys())
            marks = ','.join(['?'] * len(keys))
            names = ','.join('"' + k + '"' for k in keys)
            cur = conn.execute('INSERT INTO ' + table + ' (' + names + ') VALUES (' + marks + ')',
                               [clean[k] for k in keys])
            clean['id'] = cur.lastrowid
            saved.append(db.serialize(table, clean, ['*']))
        conn.commit()
        self._send(201, saved)

    def _rest_patch(self, conn, table, q, user):
        body = self._body()
        writable = set(db.FIELDS[table][4:]) | {'owner_name'}
        sets = {k: v for k, v in body.items() if k in writable}
        if not sets:
            self._send(400, {'error': 'no updatable fields'})
            return
        for c in db.BOOL_FIELDS.get(table, ()):
            if c in sets:
                sets[c] = 1 if sets[c] else 0
        for c in db.NUM_FIELDS.get(table, ()):
            if c in sets and sets[c] is not None:
                sets[c] = float(sets[c])
        where, args = build_where(table, q, user['id'])
        assign = ','.join('"' + k + '"=?' for k in sets)
        sql = 'UPDATE ' + table + ' SET ' + assign + ' WHERE ' + where + ' RETURNING *'
        rows = conn.execute(sql, list(sets.values()) + args).fetchall()
        conn.commit()
        self._send(200, [db.serialize(table, r, ['*']) for r in rows])

    def _rest_delete(self, conn, table, q, user):
        where, args = build_where(table, q, user['id'])
        rows = conn.execute('DELETE FROM ' + table + ' WHERE ' + where + ' RETURNING *', args).fetchall()
        conn.commit()
        self._send(200, [db.serialize(table, r, ['*']) for r in rows])


if __name__ == '__main__':
    db.init_db()
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print('本地模拟服务已启动: http://' + HOST + ':' + str(PORT) + '/')
    print('测试手机号: ' + TEST_PHONE + '  验证码: ' + TEST_CODE)
    print('按 Ctrl+C 停止')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('\n服务已停止')
        srv.server_close()
