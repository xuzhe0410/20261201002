import json, re, os
from datetime import datetime, timedelta
from openpyxl import load_workbook

SRC = r"C:\Users\billion1\Desktop\海石\2026年徐喆海石销售记录表（最新）.xlsx"
OUT = r"D:\WORKBUDDY\2026-11-26-09-30-58\sales_data.json"
SHEETS = ["入仓", "Histone京东自营旗舰店", "京东-必领服务产品专营店", "天猫百之望专卖店", "软件"]
EPOCH = datetime(1899, 12, 30)
DATE_RE = re.compile(r'^(\d{4})[/\-\.](\d{1,2})(?:[/\-\.](\d{1,2}))?')

def s(v):
    if v is None:
        return None
    t = str(v).strip()
    return t or None

def num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return int(v) if float(v).is_integer() else float(v)
    t = str(v).replace(',', '').strip()
    if not t:
        return None
    try:
        x = float(t)
    except ValueError:
        return None
    return int(x) if x.is_integer() else x

def norm_date(v):
    if v is None or str(v).strip() == '':
        return None
    if isinstance(v, (int, float)):
        n = int(v)
        if 1 < n < 80000:
            return (EPOCH + timedelta(days=n)).strftime('%Y-%m-%d')
        return None
    m = DATE_RE.match(str(v).strip())
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    da = int(m.group(3)) if m.group(3) else 1
    if 1 <= mo <= 12 and 1 <= da <= 31:
        return f"{y:04d}-{mo:02d}-{da:02d}"
    return None

wb = load_workbook(SRC, read_only=True, data_only=True)
rows = []

for name in SHEETS:
    ws = wb[name]
    it = ws.iter_rows(values_only=True)
    header = [re.sub(r'\s+', '', str(c)) if c is not None else '' for c in next(it)]
    idx = {h: i for i, h in enumerate(header) if h}

    def get(row, key):
        i = idx.get(key)
        return row[i] if i is not None and i < len(row) else None

    for row in it:
        if all(c is None or str(c).strip() == '' for c in row):
            continue
        soft = (name == '软件')
        date = norm_date(get(row, '日期' if soft else '发货日期'))
        rec = {
            "src": name,
            "date": date,
            "month": date[:7] if date else None,
            "owner": s(get(row, '责任人')),
            "bizType": None if soft else s(get(row, '发货类别')),
            "shop": s(get(row, '所属店铺')),
            "category": '软件' if soft else s(get(row, '发货产品大类')),
            "brand": None if soft else s(get(row, '品牌')),
            "product": s(get(row, '软件名称' if soft else '发货产品明细')),
            "returned": False if soft else (s(get(row, '是否退货')) == '是'),
            "cost": None if soft else num(get(row, '成本价')),
            "amount": num(get(row, '实际收款')),
            "customer": s(get(row, '客户名称')),
            "contact": None if soft else s(get(row, '联系人')),
            "phone": None if soft else s(get(row, '电话')),
            "address": None if soft else s(get(row, '地址')),
            "orderNo": None if soft else s(get(row, '订单号')),
            "serial": None if soft else s(get(row, '产品序列号')),
            "express": None if soft else s(get(row, '快递单号')),
            "payDate": None if soft else norm_date(get(row, '收款日期')),
            "payMethod": None if soft else s(get(row, '付款方式')),
        }
        rows.append(rec)

wb.close()
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, 'w', encoding='utf-8') as f:
    json.dump(rows, f, ensure_ascii=False, separators=(',', ':'))

print(f"写入完成：{len(rows)} 条，{os.path.getsize(OUT)} 字节 -> {OUT}")
