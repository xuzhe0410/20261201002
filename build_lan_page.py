"""
从 report_template.html 生成局域网版主系统。

改造点：
  1. 业务脚本整体包进 bootApp()，登录成功后才执行（保证先从服务端拉取共享数据）
  2. 登录改为服务端统一账号校验（不再用 localStorage 里的账号副本）
  3. localStorage 的写入异步同步到服务端 app_kv，按账号隔离、跨设备共享
  4. 账号管理改为服务端 API

原单文件版 销售报表管理系统.html 保持不变。
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))

def read(name):
    with open(os.path.join(BASE, name), encoding='utf-8') as f:
        return f.read()

tpl = read('report_template.html')

# ---------- 定位业务脚本 ----------
xlsx_tag = '<script>__XLSX_LIB__</script>'
pos = tpl.index(xlsx_tag) + len(xlsx_tag)
script_start = tpl.index('<script>', pos) + len('<script>')
script_end = tpl.index('</script>', script_start)
old_script = tpl[script_start:script_end]

biz_from = old_script.index('const BUILTIN_DATA = __DATA_JSON__;')
auth_from = old_script.index('/* ================= 登录与账号管理 ================= */')
biz_body = old_script[biz_from:auth_from]

LOGIN_JS = r"""
/* ===== 局域网版：服务端统一账号 + 共享数据 ===== */
const LAN_API = location.origin + '/api/app';
const $$ = id => document.getElementById(id);
let lanToken = null, lanAccount = null;

// 登录页显示当前访问地址，方便同网段其他计算机照着地址登录
(function showAccessAddress(){
  const demo = $$('loginMask').querySelector('.login-demo');
  if(!demo) return;
  const url = location.origin + '/';
  const bar = document.createElement('div');
  bar.style.cssText = 'margin-top:10px;padding:9px 11px;background:#f0fdf4;border:1px solid #bbf7d0;border-radius:8px;color:#166534;font-size:12px;line-height:1.9;cursor:pointer';
  const line = document.createElement('div');
  line.style.cssText = 'font-family:Consolas,monospace;font-size:13px';
  line.textContent = url;
  const head = document.createElement('div');
  head.style.cssText = 'font-weight:600;margin-bottom:3px';
  head.textContent = '本机访问地址（点击复制）';
  const tip = document.createElement('div');
  tip.style.cssText = 'font-size:11px;color:#15803d';
  tip.textContent = '同网段其他设备用浏览器打开此地址即可登录';
  bar.appendChild(head); bar.appendChild(line); bar.appendChild(tip);
  bar.onclick = () => {
    if(navigator.clipboard) navigator.clipboard.writeText(url).catch(()=>{});
    else { const t=document.createElement('textarea');t.value=url;document.body.appendChild(t);t.select();document.execCommand('copy');t.remove(); }
    tip.textContent = '已复制：' + url;
  };
  demo.parentNode.insertBefore(bar, demo.nextSibling);
})();

async function apiCall(path, opts){
  opts = opts || {};
  const h = Object.assign({'Content-Type':'application/json'}, opts.headers || {});
  if(lanToken) h.Authorization = 'Bearer ' + lanToken;
  const res = await fetch(LAN_API + path, {method: opts.method || 'GET', headers: h, body: opts.body});
  const text = await res.text();
  let data = null;
  if(text){ try{ data = JSON.parse(text); }catch(e){} }
  if(!res.ok){
    const err = new Error((data && data.error) || ('HTTP ' + res.status));
    err.status = res.status;
    throw err;
  }
  return data;
}

async function lanLogin(){
  const u = $$('loginUser').value.trim(), p = $$('loginPass').value;
  if(!u || !p){ $$('loginErr').textContent = '请输入账号和密码'; return; }
  try{
    $$('loginErr').textContent = '';
    const r = await apiCall('/login', {method:'POST', body:JSON.stringify({user:u, pass:p})});
    lanToken = r.token; lanAccount = r.account;
    sessionStorage.setItem('haishi_lan_token', lanToken);
    await enterApp();
  }catch(e){ $$('loginErr').textContent = e.message || '登录失败'; }
}

async function lanRestore(){
  const t = sessionStorage.getItem('haishi_lan_token');
  if(!t){ $$('loginMask').classList.remove('hide'); return; }
  lanToken = t;
  try{
    const r = await apiCall('/session', {method:'GET'});
    if(!r.account) throw new Error('会话已过期，请重新登录');
    lanAccount = r.account;
    await enterApp();
  }catch(e){
    lanToken = null; lanAccount = null;
    sessionStorage.removeItem('haishi_lan_token');
    $$('loginMask').classList.remove('hide');
    $$('loginErr').textContent = e.message || '';
  }
}

async function enterApp(){
  // 1) 先拉取该账号在服务端保存的业务数据
  const kv = await apiCall('/kv', {method:'GET'});
  Object.keys(kv).forEach(k => localStorage.setItem(k, kv[k]));
  // 2) 之后的每次本地写入都同步回服务端
  installKvSync();
  // 3) 登录页退场，业务脚本开始执行
  $$('loginMask').classList.add('hide');
  bootApp();
}

function installKvSync(){
  const pending = {};
  let timer = null, flushing = false;
  const _set = localStorage.setItem.bind(localStorage);
  const _del = localStorage.removeItem.bind(localStorage);
  localStorage.setItem = function(k, v){ _set(k, v); pending[k] = String(v); schedule(); };
  localStorage.removeItem = function(k){ _del(k); pending[k] = null; schedule(); };
  function schedule(){ clearTimeout(timer); timer = setTimeout(flush, 300); }
  async function flush(){
    if(flushing){ schedule(); return; }
    const items = {};
    Object.keys(pending).forEach(k => { items[k] = pending[k]; delete pending[k]; });
    if(!Object.keys(items).length) return;
    flushing = true;
    for(const k of Object.keys(items)){
      const v = items[k];
      try{
        if(v === null) await apiCall('/kv/' + encodeURIComponent(k), {method:'DELETE'});
        else await apiCall('/kv/' + encodeURIComponent(k), {method:'PUT', body:JSON.stringify({value:v})});
      }catch(e){ pending[k] = v; }
    }
    flushing = false;
    if(Object.keys(pending).length) schedule();
  }
  window.addEventListener('beforeunload', () => { if(Object.keys(pending).length) flush(); });
}

$$('btnLogin').onclick = lanLogin;
$$('loginPass').onkeydown = e => { if(e.key === 'Enter') lanLogin(); };
$$('loginUser').onkeydown = e => { if(e.key === 'Enter') $$('loginPass').focus(); };
lanRestore();
"""

ACCOUNT_JS = r"""

/* ===== 服务端账号管理 ===== */
let currentUser = null;
const ALL_PAGES = Object.keys(titles).concat(['accounts']);
let accounts = [];
function canAccess(page){
  if(!currentUser) return false;
  if(currentUser.role === 'admin') return true;
  return Array.isArray(currentUser.perms) && currentUser.perms.includes(page);
}
function applyPerms(){
  document.querySelectorAll('.nav a[data-page]').forEach(a => {
    a.style.display = canAccess(a.dataset.page) ? '' : 'none';
  });
  const grp = $('salesMenuToggle') ? $('salesMenuToggle').parentElement : null;
  if(grp) grp.style.display = (canAccess('sales') || canAccess('monthly')) ? '' : 'none';
  const q = $('quickNav');
  if(q){
    q.innerHTML = '<option value="">— 选择报表 / 模块 —</option>';
    ALL_PAGES.filter(p => p !== 'accounts' && canAccess(p)).forEach(p => {
      const o = document.createElement('option'); o.value = p; o.textContent = titles[p] || p; q.appendChild(o);
    });
  }
  if($('curUser')) $('curUser').textContent = currentUser
    ? (currentUser.name + '（' + (currentUser.role === 'admin' ? '管理员' : '普通用户') + '）') : '未登录';
  if($('navAccounts')) $('navAccounts').style.display = canAccess('accounts') ? '' : 'none';
}
document.querySelectorAll('.nav a[data-page]').forEach(a => {
  const old = a.onclick;
  a.onclick = e => {
    if(!canAccess(a.dataset.page)){ toast('当前账号无权访问该模块'); return; }
    if(old) old(e);
  };
});
async function refreshAccounts(){
  if(!canAccess('accounts')){ accounts = []; return; }
  try{ accounts = await apiCall('/accounts', {method:'GET'}); }
  catch(e){ accounts = []; toast('账号列表读取失败：' + e.message); }
  renderAccounts();
}
function renderAccounts(){
  const body = $('accBody'); if(!body) return;
  body.innerHTML = accounts.map(a => {
    const perms = a.role === 'admin' ? '全部模块' : ((a.perms || []).map(p => titles[p] || p).join('、') || '无');
    return '<tr><td>' + esc(a.user) + '</td><td>' + esc(a.name || '') + '</td>'
      + '<td><span class="tag ' + (a.role === 'admin' ? 'blue' : 'gray') + '">' + (a.role === 'admin' ? '管理员' : '普通用户') + '</span></td>'
      + '<td><span class="tag ' + (a.active ? 'green' : 'red') + '">' + (a.active ? '启用' : '禁用') + '</span></td>'
      + '<td>' + esc(perms) + '</td><td>' + esc(a.created || '') + '</td><td>'
      + '<button class="btn ghost sm" data-edit="' + esc(a.user) + '">编辑</button> '
      + '<button class="btn ghost sm" data-pwd="' + esc(a.user) + '">重置密码</button> '
      + '<button class="btn ghost sm" data-toggle="' + esc(a.user) + '">' + (a.active ? '禁用' : '启用') + '</button> '
      + '<button class="btn danger sm" data-del="' + esc(a.user) + '">删除</button></td></tr>';
  }).join('');
  body.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => openAccForm('edit', b.dataset.edit));
  body.querySelectorAll('[data-pwd]').forEach(b => b.onclick = () => openAccForm('reset', b.dataset.pwd));
  body.querySelectorAll('[data-toggle]').forEach(b => b.onclick = () => toggleAcc(b.dataset.toggle));
  body.querySelectorAll('[data-del]').forEach(b => b.onclick = () => deleteAcc(b.dataset.del));
}
let accMode = 'new', accEditUser = null;
function openAccForm(mode, user){
  accMode = mode; accEditUser = user || null;
  $('accErr').textContent = '';
  const a = user ? accounts.find(x => x.user === user) : null;
  $('accModalTitle').textContent = mode === 'new' ? '新建账号' : mode === 'reset' ? '重置密码' : '编辑账号';
  $('accUser').value = a ? a.user : '';
  $('accName').value = a ? (a.name || '') : '';
  $('accPass').value = '';
  $('accRole').value = a ? a.role : 'user';
  $('accUser').disabled = mode !== 'new';
  $('accName').disabled = mode === 'reset';
  $('accRole').disabled = mode === 'reset';
  $('accPassLabel').textContent = mode === 'reset' ? '新密码' : '密码';
  $('accPass').placeholder = mode === 'new' ? '必填' : mode === 'reset' ? '必填' : '留空表示不修改';
  $('accPermWrap').style.display = mode === 'reset' ? 'none' : '';
  $('accPerms').innerHTML = ALL_PAGES.filter(p => p !== 'accounts').map(p =>
    '<label><input type="checkbox" value="' + p + '" ' + ((a && a.perms || []).includes(p) ? 'checked' : '') + '>' + esc(titles[p] || p) + '</label>').join('');
  $('accModal').classList.add('show');
}
function closeAccForm(){ $('accModal').classList.remove('show'); }
function checkedPerms(){ return Array.from($('accPerms').querySelectorAll('input:checked')).map(x => x.value); }
async function saveAcc(){
  const pass = $('accPass').value;
  try{
    if(accMode === 'reset'){
      if(!pass){ $('accErr').textContent = '请输入新密码'; return; }
      await apiCall('/accounts/' + encodeURIComponent(accEditUser), {method:'PATCH', body:JSON.stringify({pass})});
      toast('密码已重置');
    }else{
      const user = $('accUser').value.trim(), name = $('accName').value.trim(), role = $('accRole').value;
      if(!user){ $('accErr').textContent = '请输入账号'; return; }
      if(!name){ $('accErr').textContent = '请输入姓名'; return; }
      if(accMode === 'new'){
        if(!pass){ $('accErr').textContent = '请输入密码'; return; }
        await apiCall('/accounts', {method:'POST', body:JSON.stringify({user, name, pass, role, perms:checkedPerms()})});
        toast('账号已创建');
      }else{
        const payload = {name, role, perms:checkedPerms()};
        if(pass) payload.pass = pass;
        await apiCall('/accounts/' + encodeURIComponent(accEditUser), {method:'PATCH', body:JSON.stringify(payload)});
        toast('账号已保存');
      }
    }
    closeAccForm();
    await refreshAccounts();
  }catch(e){ $('accErr').textContent = e.message || '保存失败'; }
}
async function toggleAcc(user){
  const a = accounts.find(x => x.user === user); if(!a) return;
  try{
    await apiCall('/accounts/' + encodeURIComponent(user), {method:'PATCH', body:JSON.stringify({active:!a.active})});
    await refreshAccounts();
    toast(a.active ? '账号已禁用' : '账号已启用');
  }catch(e){ toast(e.message); }
}
async function deleteAcc(user){
  if(!confirm('确认删除账号 ' + user + ' ？')) return;
  try{
    await apiCall('/accounts/' + encodeURIComponent(user), {method:'DELETE'});
    await refreshAccounts();
    toast('账号已删除');
  }catch(e){ toast(e.message); }
}
async function doLogout(){
  try{ await apiCall('/logout', {method:'POST'}); }catch(e){}
  lanToken = null; lanAccount = null; currentUser = null;
  sessionStorage.removeItem('haishi_lan_token');
  $$('loginMask').classList.remove('hide');
  applyPerms();
}
$('accNew').onclick = () => openAccForm('new', null);
$('accModalClose').onclick = closeAccForm;
$('accCancel').onclick = closeAccForm;
$('accSave').onclick = saveAcc;
$('accRole').onchange = () => { $('accPermWrap').style.display = $('accRole').value === 'admin' ? 'none' : ''; };
$('btnLogout').onclick = doLogout;

currentUser = lanAccount;
applyPerms();
refreshAccounts();
// 首次登录时把基线数据写入服务端，保证各设备起点一致
if(localStorage.getItem(MAIN_STORE) === null) localStorage.setItem(MAIN_STORE, JSON.stringify(DATA));
"""

new_script = LOGIN_JS + '\nfunction bootApp(){\n' + biz_body + ACCOUNT_JS + '\n}\n'
new_html = tpl[:script_start] + new_script + tpl[script_end:]

# ---------- 替换数据与文案 ----------
for token, content in [
    ('__XLSX_LIB__', read('xlsx.full.min.js')),
    ('__DATA_JSON__', read('sales_data.json')),
    ('__ORDER_DATA__', read('销售数据_完整.json')),
]:
    if token not in new_html:
        raise SystemExit('占位符缺失: ' + token)
    new_html = new_html.replace(token, content, 1)

new_html = new_html.replace('<title>SRS 销售报表系统</title>',
                            '<title>SRS 销售报表系统 · 局域网版</title>', 1)
new_html = new_html.replace('首次使用默认账号：<code>admin</code> / 密码 <code>admin123</code><br>登录后可在「账号管理」中新建账号、分配权限。本地版账号保存在浏览器本地，仅用于菜单权限控制。',
                            '局域网统一账号：<code>admin</code> / 密码 <code>admin123</code><br>账号与报表数据保存在服务端，同一账号在任意设备看到相同数据。', 1)

out = os.path.join(BASE, '销售报表管理系统_局域网版.html')
with open(out, 'w', encoding='utf-8') as f:
    f.write(new_html)
print('已生成:', out)
print('字节数:', os.path.getsize(out))
