"""局域网版端到端测试：页面访问、统一登录、跨设备数据共享、账号权限隔离。"""
import json
import urllib.error
import urllib.request

BASE = 'http://127.0.0.1:8788'
LAN = 'http://192.168.6.27:8788'
PASS = 0
FAIL = 0


def call(base, method, path, body=None, token=None):
    data = json.dumps(body).encode('utf-8') if body is not None else None
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        res = urllib.request.urlopen(req, timeout=10)
    except urllib.error.HTTPError as e:
        res = e
    raw = res.read().decode('utf-8')
    try:
        parsed = json.loads(raw) if raw else None
    except ValueError:
        parsed = raw
    return res.status, parsed


def check(name, ok, detail=''):
    global PASS, FAIL
    if ok:
        PASS += 1
        print('PASS  ' + name + ('  ' + detail if detail else ''))
    else:
        FAIL += 1
        print('FAIL  ' + name + '  ' + detail)


# 1. 本机与局域网 IP 都能访问页面
st, body = call(BASE, 'GET', '/')
check('本机访问页面', st == 200 and '局域网版' in body)
st, body = call(LAN, 'GET', '/')
check('局域网 IP 访问页面', st == 200 and '局域网版' in body)

# 2. 登录
st, r = call(BASE, 'POST', '/api/app/login', {'user': 'admin', 'pass': 'wrong'})
check('错误密码被拒绝', st == 401)
st, r = call(BASE, 'POST', '/api/app/login', {'user': 'admin', 'pass': 'admin123'})
token1 = r.get('token') if st == 200 else None
check('管理员登录', st == 200 and bool(token1))
check('管理员权限为全部模块', r['account']['role'] == 'admin' and len(r['account']['perms']) == 17)
st, r = call(BASE, 'GET', '/api/app/session', token=token1)
check('会话恢复', st == 200 and r['account']['user'] == 'admin')

# 3. KV 读写与跨设备共享（模拟第二台设备用同账号登录）
st, r = call(BASE, 'PUT', '/api/app/kv/haishi_test_key',
             {'value': '{"shared":true}'}, token=token1)
check('写入共享数据', st == 200)
st, r = call(BASE, 'POST', '/api/app/login', {'user': 'admin', 'pass': 'admin123'})
token2 = r['token']
st, kv = call(LAN, 'GET', '/api/app/kv', token=token2)
check('局域网 IP 上另一会话读到相同数据',
      st == 200 and kv.get('haishi_test_key') == '{"shared":true}')

# 4. 账号创建与权限隔离
st, r = call(BASE, 'POST', '/api/app/accounts',
             {'user': 'zhang', 'name': '张三', 'pass': 'pw123', 'role': 'user', 'perms': ['sales']},
             token=token1)
check('新建普通账号', st == 201)
st, r = call(BASE, 'POST', '/api/app/login', {'user': 'zhang', 'pass': 'pw123'})
token3 = r['token']
check('普通账号登录', st == 200 and bool(token3))
st, r = call(BASE, 'GET', '/api/app/accounts', token=token3)
check('普通账号不能管理账号', st == 403)
st, r = call(BASE, 'PUT', '/api/app/kv/zhang_private', {'value': 'mine'}, token=token3)
check('普通账号写入自己的数据', st == 200)
st, kv = call(BASE, 'GET', '/api/app/kv', token=token1)
check('管理员看不到他人私有数据', 'zhang_private' not in kv)

# 5. 修改权限、禁用、删除
st, r = call(BASE, 'PATCH', '/api/app/accounts/zhang', {'perms': ['sales', 'detail']}, token=token1)
check('修改账号权限', st == 200)
st, r = call(BASE, 'GET', '/api/app/accounts', token=token1)
zh = next((a for a in r if a['user'] == 'zhang'), None)
check('权限修改已生效', zh and zh['perms'] == ['sales', 'detail'])
st, r = call(BASE, 'PATCH', '/api/app/accounts/zhang', {'active': False}, token=token1)
check('禁用账号', st == 200)
st, r = call(BASE, 'POST', '/api/app/login', {'user': 'zhang', 'pass': 'pw123'})
check('禁用后无法登录', st == 403)
st, r = call(BASE, 'DELETE', '/api/app/accounts/zhang', token=token1)
check('删除账号', st == 200)
st, r = call(BASE, 'DELETE', '/api/app/accounts/admin', token=token1)
check('默认管理员不可删除', st == 400)

# 清理
call(BASE, 'DELETE', '/api/app/kv/haishi_test_key', token=token1)

print()
print('结果: PASS=' + str(PASS) + '  FAIL=' + str(FAIL))
if FAIL:
    raise SystemExit(1)
