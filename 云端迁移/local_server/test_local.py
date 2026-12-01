"""本地模拟环境端到端测试：静态页、登录、分页、筛选、CRUD、RLS 隔离、金额口径。"""
import json
import urllib.error
import urllib.request
from urllib.parse import quote

BASE = 'http://127.0.0.1:8787'
PASS = 0
FAIL = 0


def call(method, path, body=None, token=None, extra=None):
    data = json.dumps(body).encode('utf-8') if body is not None else None
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    if extra:
        headers.update(extra)
    # 浏览器端 URLSearchParams 会编码中文，这里用 quote 模拟同样行为
    req = urllib.request.Request(BASE + quote(path, safe='/?:=&%()*,'),
                                 data=data, headers=headers, method=method)
    try:
        res = urllib.request.urlopen(req, timeout=10)
    except urllib.error.HTTPError as e:
        res = e
    raw = res.read().decode('utf-8')
    parsed = None
    if raw:
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = raw
    return res.status, dict(res.headers), parsed


def check(name, ok, detail=''):
    global PASS, FAIL
    if ok:
        PASS += 1
        print('PASS  ' + name + ('  ' + detail if detail else ''))
    else:
        FAIL += 1
        print('FAIL  ' + name + '  ' + detail)


def count_of(headers):
    for k in ('Content-Range', 'content-range'):
        if k in headers:
            return int(headers[k].split('/')[-1])
    return None


# 1. 静态页与适配器
st, _, body = call('GET', '/')
check('静态页面可访问', st == 200 and '本地模拟环境' in body)
st, _, body = call('GET', '/cloud-mock.js')
check('模拟适配器可访问', st == 200 and 'createWorkBuddyCloud' in body)

# 2. 登录
st, _, r = call('POST', '/api/auth/send-otp', {'phone': '13800138000'})
check('发送验证码', st == 200 and r['data']['mockCode'] == '123456')
vid = r['data']['verificationId']
st, _, r = call('POST', '/api/auth/verify-otp',
                {'phone': '13800138000', 'verificationId': vid, 'token': '123456'})
token = r['data']['access_token'] if st == 200 and r.get('data') else None
check('验证码登录', bool(token), 'owner=' + (r.get('data', {}).get('user', {}).get('id', '') if r.get('data') else ''))
st, _, r = call('GET', '/api/auth/session', token=token)
check('会话恢复', st == 200 and r['data'] is not None)

# 3. 分页与总数字
st, h, rows = call('GET',
    '/api/rest/v1/hc_customers?select=*&order=id.desc&limit=20&offset=0&count=exact', token=token)
check('客户表分页', st == 200 and len(rows) == 20 and count_of(h) == 237,
      'rows=' + str(len(rows)) + ' total=' + str(count_of(h)))

# 4. 筛选 + 金额口径（2026-09 应为 411822.71）
st, h, rows = call('GET',
    '/api/rest/v1/hc_sales?select=month,amount&month=eq.2026-09&limit=5000&count=exact', token=token)
total_sep = sum(float(r['amount']) for r in rows)
check('按月份筛选', st == 200 and count_of(h) > 0,
      'count=' + str(count_of(h)) + ' 金额=¥' + format(total_sep, '.2f'))
check('2026-09 金额口径', abs(total_sep - 411822.71) < 0.01)

# 5. OR 模糊匹配（模拟页面搜索框）
st, _, rows = call('GET',
    '/api/rest/v1/hc_sales?select=id,customer,shop&or=(customer.ilike.*邓杜科*,shop.ilike.*京东*)&limit=5',
    token=token)
check('OR 模糊搜索', st == 200 and len(rows) > 0, '命中 ' + str(len(rows)) + ' 条')

# 6. 全量金额
all_rows, offset = [], 0
while True:
    st, _, rows = call('GET', '/api/rest/v1/hc_sales?select=amount&limit=1000&offset=' + str(offset), token=token)
    all_rows.extend(rows)
    if len(rows) < 1000:
        break
    offset += 1000
grand = sum(float(r['amount']) for r in all_rows)
check('全量销售金额', len(all_rows) == 2279 and abs(grand - 1451355.58) < 0.01,
      '条数=' + str(len(all_rows)) + ' 金额=¥' + format(grand, '.2f'))

# 7. CRUD
st, _, r = call('POST', '/api/rest/v1/hc_customers',
                {'customer': '本地测试客户', 'contact': '测试', 'phone': '13900000000'}, token=token)
new_id = r[0]['id'] if st in (200, 201) and isinstance(r, list) else None
check('新增记录', bool(new_id) and r[0]['owner_id'] == 'local-admin')
st, _, r = call('PATCH', '/api/rest/v1/hc_customers?id=eq.' + str(new_id), {'note': '已更新'}, token=token)
check('编辑记录', st == 200 and len(r) == 1 and r[0]['note'] == '已更新')
st, _, r = call('DELETE', '/api/rest/v1/hc_customers?id=eq.' + str(new_id), token=token)
check('删除记录', st == 200 and len(r) == 1)

# 8. 未登录拒绝
st, _, r = call('GET', '/api/rest/v1/hc_customers?select=*')
check('未登录拒绝访问', st == 401)

# 9. 账号隔离（模拟 RLS）
st, _, r = call('POST', '/api/auth/send-otp', {'phone': '13911112222'})
vid2 = r['data']['verificationId']
st, _, r = call('POST', '/api/auth/verify-otp',
                {'phone': '13911112222', 'verificationId': vid2, 'token': '123456'})
token2 = r['data']['access_token']
st, h, rows = call('GET', '/api/rest/v1/hc_customers?select=*&count=exact', token=token2)
check('账号隔离（RLS 模拟）', len(rows) == 0 and count_of(h) == 0,
      '另一账号可见 ' + str(len(rows)) + ' 条')

print()
print('结果: PASS=' + str(PASS) + '  FAIL=' + str(FAIL))
if FAIL:
    raise SystemExit(1)
