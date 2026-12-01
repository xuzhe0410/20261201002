/**
 * 海石销售报表 · 本地数据 → 云端导入文件生成器
 *
 * 用法（在本目录或项目根目录执行）：
 *   node 05_本地数据转云端导入文件.js
 *
 * 输入：../销售数据_完整.json
 * 输出：./导入数据/hc_customers.json
 *       ./导入数据/hc_sales.json
 *       ./导入数据/hc_products.json
 *       ./导入数据/hc_warehouse.json
 *
 * 输出文件可直接粘贴进 02_云版报表系统.html 对应表的「批量导入 JSON」。
 * 注意：不生成 id / owner_id / created_at —— 这三列由数据库默认值填充，
 *       owner_name 由页面在导入时从当前会话昵称写入。
 */
const fs = require('fs');
const path = require('path');

const INPUT = path.join(__dirname, '..', '销售数据_完整.json');
const OUT_DIR = path.join(__dirname, '导入数据');

const rows = JSON.parse(fs.readFileSync(INPUT, 'utf8'));
if (!Array.isArray(rows)) throw new Error('输入文件不是数组：' + INPUT);

/** 空值统一为 null，避免空字符串写入 DATE / NUMERIC 列时报错 */
function s(v) {
  if (v === null || v === undefined) return null;
  const t = String(v).trim();
  return t === '' || t === 'null' || t === 'undefined' ? null : t;
}
/** 严格 YYYY-MM-DD，其它形式一律 null（PostgREST 的 DATE 列不接受空串） */
function date(v) {
  const t = s(v);
  return t && /^\d{4}-\d{2}-\d{2}$/.test(t) ? t : null;
}
/** 金额保留两位；空值返回 null，非法值返回 fallback */
function num(v, fallback) {
  if (v === null || v === undefined || v === '') return fallback;
  const n = Number(String(v).replace(/,/g, ''));
  return Number.isFinite(n) ? Number(n.toFixed(2)) : fallback;
}
function bool(v) {
  if (typeof v === 'boolean') return v;
  if (v === 1 || v === '1' || v === 'true') return true;
  return false;
}
function uniqBy(list, keyFn) {
  const seen = new Set();
  return list.filter(r => {
    const k = keyFn(r);
    if (!k || seen.has(k)) return false;
    seen.add(k);
    return true;
  });
}

/* ---------- 客户表 ---------- */
const customers = uniqBy(
  rows.filter(r => s(r.customer)),
  r => [s(r.customer), s(r.phone), s(r.address)].join('|')
).map(r => ({
  customer: s(r.customer),
  contact: s(r.contact),
  phone: s(r.phone),
  address: s(r.address),
  category: s(r.customerCategory),
  note: null
}));

/* ---------- 销售记录表（排除入仓） ---------- */
const sales = rows.filter(r => s(r.src) !== '入仓').map(r => ({
  sale_date: date(r.date),
  month: s(r.month),
  customer: s(r.customer),
  shop: s(r.shop),
  brand: s(r.brand),
  product: s(r.product),
  src: s(r.src),
  owner: s(r.owner),
  amount: num(r.amount, 0),
  returned: bool(r.returned),
  serial: s(r.serial),
  order_no: s(r.orderNo),
  bill_no: s(r.billNo)
}));

/* ---------- 产品表 ---------- */
const products = uniqBy(
  rows.filter(r => s(r.product)),
  r => [s(r.product), s(r.brand)].join('|')
).map(r => ({
  product: s(r.product),
  brand: s(r.brand),
  category: s(r.category),
  cost: num(r.cost, null),
  note: null
}));

/* ---------- 入仓表 ---------- */
const warehouse = rows.filter(r => s(r.src) === '入仓').map(r => ({
  ship_date: date(r.date),
  customer: s(r.customer),
  shop: s(r.shop),
  biz_type: s(r.bizType),
  brand: s(r.brand),
  product: s(r.product),
  serial: s(r.serial),
  owner: s(r.owner),
  express: s(r.express)
}));

if (!fs.existsSync(OUT_DIR)) fs.mkdirSync(OUT_DIR, { recursive: true });
const out = { hc_customers: customers, hc_sales: sales, hc_products: products, hc_warehouse: warehouse };
Object.entries(out).forEach(([table, list]) => {
  const file = path.join(OUT_DIR, table + '.json');
  fs.writeFileSync(file, JSON.stringify(list, null, 2), 'utf8');
  console.log(table.padEnd(14), String(list.length).padStart(5), '条 →', file);
});

const sum = sales.reduce((a, r) => a + r.amount, 0);
console.log('销售金额合计：¥' + sum.toFixed(2));
