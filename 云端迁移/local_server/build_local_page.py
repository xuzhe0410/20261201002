"""
从云版页面生成本地模拟页面。
只做四处替换：SDK script、PUBLIC_CONFIG、标题、顶部提示条。
业务 JS（登录门、CRUD、月报）一字不改，确保本地验证结果可平移到云端。
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(BASE), '02_云版报表系统.html')
OUT = os.path.join(BASE, 'index.html')

with open(SRC, encoding='utf-8') as f:
    html = f.read()

replacements = [
    (
        '<script src="https://cdn.jsdelivr.net/npm/@tencent-ai/workbuddy-cloud-sdk@dev/lib/index.global.js"></script>',
        '<script src="cloud-mock.js"></script>'
    ),
    (
        "const PUBLIC_CONFIG = {\n"
        "  endpoint: '__ENDPOINT__',\n"
        "  oauthRelayBaseUrl: '__OAUTH_RELAY_BASE_URL__',\n"
        "  publishableKey: '__PUBLISHABLE_KEY__'\n"
        "};",
        "const PUBLIC_CONFIG = {\n"
        "  endpoint: location.origin + '/api',\n"
        "  oauthRelayBaseUrl: location.origin,\n"
        "  publishableKey: 'local-mock'\n"
        "};"
    ),
    ('<title>SRS 销售报表系统 · 云端版</title>', '<title>SRS 销售报表系统 · 本地模拟环境</title>'),
    ('<h1>SRS 销售报表系统 · 云端版</h1>', '<h1>SRS 销售报表系统 · 本地模拟环境</h1>'),
    (
        '<div id="configBanner" class="banner hide">\n'
        '    <b>尚未填入云服务配置。</b> 请用发布环境返回的 <code>publicConfig</code> 替换文件底部的\n'
        '    <code>PUBLIC_CONFIG</code> 三个占位值，再发布上线。参见 <code>04_上线操作清单.md</code>。\n'
        '  </div>',
        '<div id="configBanner" class="banner">\n'
        '    <b>本地模拟环境已就绪。</b> SQLite 数据库 haishi_local.db，接口 127.0.0.1:8787/api。'
        '测试手机号 <code>13800138000</code>，点「获取验证码」会自动回填 <code>123456</code>。'
        '切换云端只需把 cloud-mock.js 换成云端 SDK。\n'
        '  </div>'
    ),
]

for old, new in replacements:
    if old not in html:
        raise SystemExit('替换失败，源文件中未找到片段：\n' + old[:120])
    html = html.replace(old, new, 1)

with open(OUT, 'w', encoding='utf-8') as f:
    f.write(html)

print('已生成:', OUT)
print('字节数:', os.path.getsize(OUT))
