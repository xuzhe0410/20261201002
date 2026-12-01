/**
 * 从模板中抽取登录/账号管理代码块，用最小 DOM mock 验证真实逻辑。
 * 运行： node test_auth_logic.mjs
 */
import fs from 'fs';

const html = fs.readFileSync('report_template.html', 'utf8');
const from = html.indexOf('/* ================= 登录与账号管理 ================= */');
const to = html.indexOf('/* ---------- 恢复会话 ---------- */');
if (from < 0 || to < 0) throw new Error('未找到账号管理代码块');
const code = html.slice(from, to);

const store = {};
const localStorage = {
  getItem: k => (k in store ? store[k] : null),
  setItem: (k, v) => { store[k] = String(v); },
  removeItem: k => { delete store[k]; }
};

let checkedBoxes = [];
const els = {};
function el(id) {
  if (!els[id]) {
    els[id] = {
      id, value: '', textContent: '', innerHTML: '', placeholder: '', disabled: false,
      style: { display: '' },
      classList: { add() {}, remove() {}, toggle() {} },
      dataset: {}, onclick: null, onchange: null, onkeydown: null,
      querySelectorAll(sel) {
        if (sel === 'input:checked') return checkedBoxes;
        return [];
      },
      appendChild() {}, focus() {}, click() {}
    };
  }
  return els[id];
}

const navAs = ['dash', 'customers', 'crm', 'follow', 'sales', 'monthly', 'daily',
  'profit', 'detail', 'warehouse', 'link', 'db', 'sync', 'datamgr', 'source',
  'whdata', 'accounts'].map(p => ({
    dataset: { page: p }, style: { display: '' }, onclick: null, click() {}
  }));

const documentMock = {
  getElementById: el,
  createElement(tag) { return { tag, value: '', textContent: '', style: {}, dataset: {} }; },
  querySelectorAll(sel) {
    if (sel === '.nav a[data-page]') return navAs;
    return [];
  },
  querySelector(sel) {
    if (sel === '.page.active') return { id: 'page-dash' };
    if (sel === '.nav a[data-page]') return navAs.find(a => a.style.display !== 'none');
    return null;
  }
};

const titles = Object.fromEntries(navAs.map(a => [a.dataset.page, a.dataset.page]));
const factory = new Function(
  '$', 'document', 'localStorage', 'titles', 'toast', 'esc', 'confirm',
  code + '\nreturn {api:{doLogin,doLogout,canAccess,applyPerms,openAccForm,saveAcc,renderAccounts,toggleAcc,deleteAcc,pwdHash},'
       + ' get accounts(){return accounts}, get currentUser(){return currentUser}};'
);
const ctx = factory(el, documentMock, localStorage, titles, () => {}, s => String(s), () => true);
const api = ctx.api;

let pass = 0, fail = 0;
function check(name, ok, detail = '') {
  if (ok) { pass++; console.log('PASS  ' + name + (detail ? '  ' + detail : '')); }
  else { fail++; console.log('FAIL  ' + name + '  ' + detail); }
}

// 1 默认账号
check('默认管理员账号存在', ctx.accounts.length === 1 && ctx.accounts[0].user === 'admin');
check('密码哈希非明文', ctx.accounts[0].pass !== 'admin123' && ctx.accounts[0].pass === api.pwdHash('admin123'));

// 2 错误密码
el('loginUser').value = 'admin'; el('loginPass').value = 'wrong';
api.doLogin();
check('错误密码被拒绝', ctx.currentUser === null && el('loginErr').textContent.includes('错误'));

// 3 正确登录与管理员权限
el('loginPass').value = 'admin123';
api.doLogin();
check('管理员登录成功', !!ctx.currentUser && ctx.currentUser.user === 'admin');
check('管理员可访问账号管理', api.canAccess('accounts') === true && api.canAccess('datamgr') === true);

// 4 新建普通账号，仅授权 sales / detail
el('accUser').value = 'zhang'; el('accName').value = '张三';
el('accPass').value = 'pw123'; el('accRole').value = 'user';
checkedBoxes = [{ value: 'sales' }, { value: 'detail' }];
api.saveAcc();
const zhang = ctx.accounts.find(a => a.user === 'zhang');
check('新建账号', !!zhang && zhang.perms.length === 2 && zhang.role === 'user');

// 5 普通账号登录后权限受控
api.doLogout();
el('loginUser').value = 'zhang'; el('loginPass').value = 'pw123';
api.doLogin();
check('普通账号登录成功', !!ctx.currentUser && ctx.currentUser.user === 'zhang');
check('普通账号无权访问账号管理', api.canAccess('accounts') === false);
check('普通账号仅可访问已授权模块',
  api.canAccess('sales') === true && api.canAccess('detail') === true && api.canAccess('dash') === false);
check('无权限菜单被隐藏', navAs.find(a => a.dataset.page === 'accounts').style.display === 'none'
  && navAs.find(a => a.dataset.page === 'sales').style.display !== 'none');

// 6 禁用账号后无法登录
api.doLogout();
api.toggleAcc('zhang');
el('loginUser').value = 'zhang'; el('loginPass').value = 'pw123';
api.doLogin();
check('禁用账号无法登录', ctx.currentUser === null && el('loginErr').textContent.includes('禁用'));

// 7 重置密码后可用新密码登录
api.openAccForm('reset', 'zhang');
el('accPass').value = 'newpw';
api.saveAcc();
api.toggleAcc('zhang');
el('loginPass').value = 'newpw';
api.doLogin();
check('重置密码生效', !!ctx.currentUser && ctx.currentUser.user === 'zhang');

// 8 删除保护
api.deleteAcc('zhang');
check('当前登录账号不可删除', ctx.accounts.some(a => a.user === 'zhang'));
api.doLogout();
api.deleteAcc('admin');
check('默认管理员不可删除', ctx.accounts.some(a => a.user === 'admin'));

console.log('\n结果: PASS=' + pass + '  FAIL=' + fail);
if (fail) process.exit(1);
