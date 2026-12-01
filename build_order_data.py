"""重建订单明细清洗数据。

口径：
1. 明细行全部保留（含 SN 序列号行），整行完全一致的记录只保留一条。
2. 月份优先取源表「月份」列，其次从单据号中的日期提取，再按业务签名 / 订单号回填。
3. 金额按单据只计一次：
   - 有单据号：同一单据号只保留第一行金额，其余明细行金额置 0；
   - 无单据号：同一客户 + 月份 + 金额视为同一张单据，只计一次金额。
"""
import json
import os
import re
from collections import Counter, defaultdict

BASE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(BASE, "订单明细_原始去重.json")
OUT = os.path.join(BASE, "订单明细_已清洗.json")
OUT_FULL = os.path.join(BASE, "销售数据_完整.json")
SALES = os.path.join(BASE, "sales_data.json")

SIG_FIELDS = [
    "店铺名称", "姓名", "单据号", "单据类型", "客户名", "联系人", "地址", "电话",
    "快递单号", "总数量", "总金额", "订单号", "仓库", "单据备注", "商品名称",
    "数量", "单价", "商品备注",
]


def num(v):
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "").replace("¥", "").replace("￥", "")
    try:
        return float(s)
    except ValueError:
        return 0.0


def text(v):
    return "" if v is None else str(v).strip()


def month_from_bill(bill):
    m = re.search(r"[A-Z]+[-](\d{4})-(\d{2})-", text(bill))
    return f"{m.group(1)}-{m.group(2)}" if m else None


def month_from_col(v):
    s = text(v)
    if not s:
        return None
    m = re.match(r"(\d{4})[-/年](\d{1,2})", s)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}"
    if re.fullmatch(r"\d{1,2}", s):
        return f"2026-{int(s):02d}"
    return None


SHOP_CANONICAL = {
    "histone京东自营旗舰店": "HiStone京东自营旗舰店",
}


def normalize_shop(v):
    """统一同一店铺的大小写写法，避免统计时被拆成多行。"""
    s = text(v)
    return SHOP_CANONICAL.get(s.lower(), s)


def signature(r):
    return tuple(text(r.get(k)) for k in SIG_FIELDS)


def build_month_indexes(raw):
    by_sig, by_order = {}, {}
    for r in raw:
        m = month_from_col(r.get("月份")) or month_from_bill(r.get("单据号"))
        if not m:
            continue
        by_sig.setdefault(signature(r), m)
        order = text(r.get("订单号"))
        if order:
            by_order.setdefault(order, m)
    return by_sig, by_order


def clean(raw):
    by_sig, by_order = build_month_indexes(raw)
    rows = []
    for r in raw:
        bill = text(r.get("单据号"))
        month = (month_from_col(r.get("月份")) or month_from_bill(bill)
                 or by_sig.get(signature(r)) or by_order.get(text(r.get("订单号"))))
        shop = normalize_shop(r.get("店铺名称"))
        brand = None
        up = shop.upper()
        if "ZKONG" in up or "智控" in shop:
            brand = "智控"
        elif "HISTONE" in up or "海石" in shop:
            brand = "海石"
        biz = text(r.get("单据类型"))
        rows.append({
            "src": "导入数据",
            "date": None,
            "month": month,
            "owner": text(r.get("姓名")) or None,
            "bizType": biz or None,
            "shop": shop or None,
            "category": None,
            "brand": brand,
            "product": text(r.get("商品名称")) or None,
            "returned": "退货" in biz,
            "cost": None,
            "amount": num(r.get("总金额")),
            "customer": text(r.get("客户名")) or None,
            "customerCategory": None,
            "contact": text(r.get("联系人")) or None,
            "phone": text(r.get("电话")) or None,
            "address": text(r.get("地址")) or None,
            "orderNo": text(r.get("订单号")) or None,
            "serial": text(r.get("SN")) or None,
            "express": text(r.get("快递单号")) or None,
            "payDate": None,
            "payMethod": None,
            "billNo": bill or None,
        })

    used = set()
    fixed = 0
    no_bill_groups = Counter()
    for row in rows:
        amt = row["amount"]
        if not amt:
            continue
        bill = text(row.get("billNo"))
        if bill:
            key = ("B", bill)
        else:
            key = ("N", text(row.get("customer")), text(row.get("month")), f"{amt:.2f}")
            no_bill_groups[key[1:]] += 1
        if key in used:
            row["amount"] = 0.0
            row["amountNote"] = "单据金额已按单据去重，仅首行计金额"
            fixed += 1
        else:
            used.add(key)
    return rows, fixed, no_bill_groups


def merge_with_sales(order_rows):
    """订单明细覆盖的月份用订单数据，其他月份用原始销售表补齐。"""
    with open(SALES, encoding="utf-8") as f:
        sales = json.load(f)
    order_months = {r["month"] for r in order_rows if r["month"] and (r["amount"] or 0)}
    merged = []
    for r in order_rows:
        o = dict(r)
        o["dataSource"] = "订单明细"
        merged.append(o)
    skipped = 0
    for r in sales:
        m = r.get("month")
        # 剔除明显异常的 2027-07（0 金额录入错误）和无月份记录
        if not m or m > "2026-12":
            skipped += 1
            continue
        # 入仓=仓库调拨，不是销售，不受订单明细的月份互斥影响，全部保留
        is_wh = r.get("src") == "入仓"
        if not is_wh and m in order_months:
            skipped += 1
            continue
        o = dict(r)
        o["dataSource"] = "原始销售表-入仓" if is_wh else "原始销售表"
        if "shop" in o:
            o["shop"] = normalize_shop(o.get("shop"))
        merged.append(o)
    return merged, skipped


def main():
    with open(RAW, encoding="utf-8") as f:
        raw = json.load(f)
    rows, fixed, groups = clean(raw)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, separators=(",", ":"))

    full, skipped = merge_with_sales(rows)
    with open(OUT_FULL, "w", encoding="utf-8") as f:
        json.dump(full, f, ensure_ascii=False, separators=(",", ":"))
    print(f"合并数据: {len(full)} 条（订单 {len(rows)} + 原始表补缺 {len(full)-len(rows)}，跳过 {skipped}）")

    total = sum(r["amount"] for r in rows)
    months = defaultdict(float)
    for r in rows:
        if r["month"] and r["amount"]:
            months[r["month"]] += r["amount"]
    bills = {r["billNo"] for r in rows if r["billNo"]}
    print(f"明细行: {len(rows)}  金额归零行: {fixed}  单据数: {len(bills)}")
    print(f"销售额合计: ¥{total:,.2f}")
    for m in sorted(months):
        print(f"  {m}: ¥{months[m]:,.2f}")
    print(f"无单据号重复组: {sum(1 for v in groups.values() if v > 1)}")


if __name__ == "__main__":
    main()
