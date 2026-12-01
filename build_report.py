"""
从 report_template.html 生成单文件成品 销售报表管理系统.html。
把 SheetJS 与两份内置数据内嵌到占位符中，产物仍是纯本地单文件。
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))


def read(name):
    with open(os.path.join(BASE, name), encoding='utf-8') as f:
        return f.read()


tpl = read('report_template.html')
parts = [
    ('__XLSX_LIB__', read('xlsx.full.min.js')),
    ('__DATA_JSON__', read('sales_data.json')),
    ('__ORDER_DATA__', read('销售数据_完整.json')),
]
for token, content in parts:
    if token not in tpl:
        raise SystemExit('模板缺少占位符: ' + token)
    tpl = tpl.replace(token, content, 1)

out = os.path.join(BASE, '销售报表管理系统.html')
with open(out, 'w', encoding='utf-8') as f:
    f.write(tpl)
print('已生成:', out)
print('字节数:', os.path.getsize(out))
