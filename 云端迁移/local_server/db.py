"""
本地模拟数据库层：用 SQLite 复刻云端 PostgreSQL 四张业务表。
字段顺序与 01_建表与RLS.sql 完全一致；owner_id 在本地由服务端按会话注入，
等价于云端的 DEFAULT auth.uid() + RLS 行隔离。
"""
import json
import os
import sqlite3
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, 'haishi_local.db')
IMPORT_DIR = os.path.join(os.path.dirname(BASE), '导入数据')

# 与 01_建表与RLS.sql 一一对应：id / owner_id / owner_name / created_at + 业务字段
FIELDS = {
    'hc_customers': ['id', 'owner_id', 'owner_name', 'created_at',
                     'customer', 'contact', 'phone', 'address', 'category', 'note'],
    'hc_sales': ['id', 'owner_id', 'owner_name', 'created_at',
                 'sale_date', 'month', 'customer', 'shop', 'brand', 'product',
                 'src', 'owner', 'amount', 'returned', 'serial', 'order_no', 'bill_no'],
    'hc_products': ['id', 'owner_id', 'owner_name', 'created_at',
                    'product', 'brand', 'category', 'cost', 'note'],
    'hc_warehouse': ['id', 'owner_id', 'owner_name', 'created_at',
                     'ship_date', 'customer', 'shop', 'biz_type', 'brand',
                     'product', 'serial', 'owner', 'express'],
}

DATE_FIELDS = {'hc_sales': {'sale_date'}, 'hc_warehouse': {'ship_date'}}
NUM_FIELDS = {'hc_sales': {'amount'}, 'hc_products': {'cost'}}
BOOL_FIELDS = {'hc_sales': {'returned'}}

ADMIN_ID = 'local-admin'
ADMIN_NAME = '本地管理员'


def now_iso():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


# 与前端 pwdHash 完全一致的 32 位 FNV 变体（局域网版账号校验用）
def pwd_hash(s):
    h = 5381
    for ch in str(s or ''):
        h = (((h << 5) & 0xFFFFFFFF) + h) & 0xFFFFFFFF
        h = (h ^ ord(ch)) & 0xFFFFFFFF
    return format(h, 'x')


APP_PAGES = ['dash', 'customers', 'crm', 'follow', 'sales', 'monthly', 'daily',
             'profit', 'detail', 'warehouse', 'link', 'db', 'sync', 'datamgr',
             'source', 'whdata', 'accounts']


def seed_app_accounts(conn):
    if conn.execute('SELECT COUNT(*) FROM app_accounts').fetchone()[0]:
        return
    conn.execute('INSERT INTO app_accounts VALUES (?,?,?,?,?,?,?)',
                 ('admin', '系统管理员', pwd_hash('admin123'), 'admin',
                  json.dumps(APP_PAGES, ensure_ascii=False), 1, now_iso()))


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA foreign_keys=ON')
    return conn


def sql_type(table, col):
    if col in NUM_FIELDS.get(table, ()):
        return 'REAL'
    if col in BOOL_FIELDS.get(table, ()) or col in DATE_FIELDS.get(table, ()):
        return 'TEXT'
    return 'TEXT'


def ddl(table):
    cols = [
        'id INTEGER PRIMARY KEY AUTOINCREMENT',
        'owner_id TEXT NOT NULL',
        'owner_name TEXT',
        "created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))",
    ]
    for c in FIELDS[table][4:]:
        extra = ' DEFAULT 0' if c in NUM_FIELDS.get(table, ()) else ''
        if c in BOOL_FIELDS.get(table, ()):
            extra = ' DEFAULT 0'
        cols.append('"' + c + '" ' + sql_type(table, c) + extra)
    return 'CREATE TABLE IF NOT EXISTS ' + table + ' (\n  ' + ',\n  '.join(cols) + '\n)'


def init_db():
    conn = connect()
    try:
        for t in FIELDS:
            conn.execute(ddl(t))
            conn.execute('CREATE INDEX IF NOT EXISTS idx_' + t + '_owner ON ' + t + '(owner_id)')
        for t in ('hc_sales', 'hc_warehouse'):
            conn.execute('CREATE INDEX IF NOT EXISTS idx_' + t + '_owner_id ON ' + t + '(owner_id,id)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_hc_sales_owner_month ON hc_sales(owner_id,month)')

        # 认证模拟所需的表
        conn.execute('''CREATE TABLE IF NOT EXISTS local_users (
            id TEXT PRIMARY KEY, name TEXT, phone TEXT, created_at TEXT)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS local_sessions (
            token TEXT PRIMARY KEY, user_id TEXT, created_at TEXT)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS local_otps (
            verification_id TEXT PRIMARY KEY, phone TEXT, code TEXT, expires_at TEXT)''')

        # 局域网主报表系统：统一账号与共享数据
        conn.execute('''CREATE TABLE IF NOT EXISTS app_accounts (
            user TEXT PRIMARY KEY, name TEXT, pass_hash TEXT, role TEXT,
            perms TEXT, active INTEGER DEFAULT 1, created TEXT)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS app_sessions (
            token TEXT PRIMARY KEY, user TEXT, created_at TEXT)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS app_kv (
            user TEXT, key TEXT, value TEXT, PRIMARY KEY (user, key))''')
        seed_app_accounts(conn)

        import_seed_data(conn)
        conn.commit()
    finally:
        conn.close()


def import_seed_data(conn):
    """首次启动时把已生成的云端导入 JSON 灌入 SQLite，owner 为本地管理员。"""
    for table in ('hc_customers', 'hc_products', 'hc_sales', 'hc_warehouse'):
        n = conn.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0]
        if n:
            continue
        path = os.path.join(IMPORT_DIR, table + '.json')
        if not os.path.exists(path):
            continue
        with open(path, encoding='utf-8') as f:
            rows = json.load(f)
        cols = FIELDS[table][4:]
        data = []
        for r in rows:
            vals = []
            for c in cols:
                v = r.get(c)
                if c in BOOL_FIELDS.get(table, ()):
                    v = 1 if v else 0
                if c in NUM_FIELDS.get(table, ()) and v is not None:
                    try:
                        v = float(v)
                    except (TypeError, ValueError):
                        v = 0.0
                vals.append(v)
            data.append(tuple([ADMIN_ID, ADMIN_NAME, now_iso()] + vals))
        if not data:
            continue
        names = 'owner_id,owner_name,created_at,' + ','.join('"' + c + '"' for c in cols)
        marks = ','.join(['?'] * (3 + len(cols)))
        conn.executemany(
            'INSERT INTO ' + table + ' (' + names + ') VALUES (' + marks + ')', data)
        print('[seed] ' + table + ': ' + str(len(data)) + ' rows')


def serialize(table, row, columns):
    d = dict(row)
    if columns and columns != ['*']:
        d = {k: d.get(k) for k in columns}
    for c in BOOL_FIELDS.get(table, ()):
        if c in d:
            d[c] = bool(d[c])
    return d


def counts(conn):
    out = {}
    for t in FIELDS:
        out[t] = conn.execute('SELECT COUNT(*) FROM ' + t).fetchone()[0]
    return out
