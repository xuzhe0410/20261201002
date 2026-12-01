/**
 * 验证前端 cloud-mock.js 适配器本身：
 * 在最小 DOM 环境中加载它，走一遍登录 → 分页 → 筛选 → 写入 → 删除。
 * 运行： node test_mock_adapter.mjs
 */
import fs from 'fs';

const store = {};
globalThis.localStorage = {
  getItem: k => (k in store ? store[k] : null),
  setItem: (k, v) => { store[k] = String(v); },
  removeItem: k => { delete store[k]; }
};
globalThis.document = { getElementById: () => null };
globalThis.location = { origin: 'http://127.0.0.1:8787', href: 'http://127.0.0.1:8787/' };
globalThis.window = globalThis;

eval(fs.readFileSync('cloud-mock.js', 'utf8'));

let pass = 0, fail = 0;
function check(name, ok, detail = '') {
  if (ok) { pass++; console.log('PASS  ' + name + (detail ? '  ' + detail : '')); }
  else { fail++; console.log('FAIL  ' + name + '  ' + detail); }
}

const cloud = globalThis.WorkBuddyCloud.createWorkBuddyCloud({});

const sent = await cloud.auth.sendOtp({ phone: '13800138000' });
check('适配器发送验证码', !sent.error && sent.data.mockCode === '123456');

const done = await cloud.auth.verifyOtp({
  phone: '13800138000',
  verificationId: sent.data.verificationId,
  isExistingUser: sent.data.isExistingUser,
  token: '123456'
});
check('适配器登录并持有 token', !done.error && !!localStorage.getItem('haishi_mock_token'));

const sess = await cloud.auth.getSession();
check('适配器恢复会话', !sess.error && !!sess.data && sess.data.user.id === 'local-admin');

// 与页面 loadRows() 完全一致的链式调用
const res = await cloud.database.from('hc_customers')
  .select('*', { count: 'exact' })
  .order('id', { ascending: false })
  .range(0, 19);
check('适配器分页 + 总数', !res.error && res.data.length === 20 && res.count === 237,
  'rows=' + res.data.length + ' count=' + res.count);

// 与页面搜索框一致的 OR 调用
const found = await cloud.database.from('hc_sales')
  .select('id,customer')
  .or('customer.ilike.%邓杜科%,shop.ilike.%京东%')
  .limit(5);
check('适配器 OR 模糊搜索', !found.error && found.data.length > 0, '命中 ' + found.data.length + ' 条');

// 写入 / 编辑 / 删除
const ins = await cloud.database.from('hc_customers')
  .insert({ customer: '适配器测试客户', phone: '13700000000' }).select();
const id = ins.data && ins.data[0] && ins.data[0].id;
check('适配器新增', !ins.error && !!id && ins.data[0].owner_id === 'local-admin');

const upd = await cloud.database.from('hc_customers').update({ note: '适配器修改' }).eq('id', id).select();
check('适配器编辑', !upd.error && upd.data.length === 1 && upd.data[0].note === '适配器修改');

const del = await cloud.database.from('hc_customers').delete().eq('id', id).select();
check('适配器删除', !del.error && del.data.length === 1);

await cloud.auth.signOut();
const after = await cloud.auth.getSession();
check('适配器退出登录', !after.error && after.data === null);

console.log('\n结果: PASS=' + pass + '  FAIL=' + fail);
if (fail) process.exit(1);
