-- ============================================================
-- 海石销售报表系统 · 云端数据库建表脚本（PostgreSQL）
-- ============================================================
-- 使用说明：
--   1. 本文件每条 SQL 都是「单独一条语句」，用云服务的
--      workbuddy_cloudservice_db_exec_sql 工具执行，mode 如下标注。
--   2. 切勿把多条语句合并成一次调用（后端只接受单条 prepared statement）。
--   3. 执行顺序：先建表(1-4) → 表注释(5-8) → RLS 开启(9-12)
--      → GRANT(13-16) → 策略 DROP+CREATE(17 起)。
--   4. DROP POLICY IF EXISTS 已带上，重复执行是幂等的。
--   5. 四张表均为「仅本人可见/可写」的私有表（owner_id = auth.uid()）。
--      如需团队共享，见 04_上线操作清单.md 的「团队共享改法」。
-- ============================================================

-- ---------- 1. 客户表 ----------
-- mode: migrate
CREATE TABLE hc_customers (
  id          BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  owner_id    TEXT        NOT NULL DEFAULT auth.uid(),
  owner_name  TEXT,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  customer    TEXT,
  contact     TEXT,
  phone       TEXT,
  address     TEXT,
  category    TEXT,
  note        TEXT
)

-- ---------- 2. 销售记录表 ----------
-- mode: migrate
CREATE TABLE hc_sales (
  id          BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  owner_id    TEXT        NOT NULL DEFAULT auth.uid(),
  owner_name  TEXT,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  sale_date   DATE,
  month       TEXT,
  customer    TEXT,
  shop        TEXT,
  brand       TEXT,
  product     TEXT,
  src         TEXT,
  owner       TEXT,
  amount      NUMERIC(14,2) DEFAULT 0,
  returned    BOOLEAN     DEFAULT false,
  serial      TEXT,
  order_no    TEXT,
  bill_no     TEXT
)

-- ---------- 3. 产品表 ----------
-- mode: migrate
CREATE TABLE hc_products (
  id          BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  owner_id    TEXT        NOT NULL DEFAULT auth.uid(),
  owner_name  TEXT,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  product     TEXT,
  brand       TEXT,
  category    TEXT,
  cost        NUMERIC(14,2),
  note        TEXT
)

-- ---------- 4. 入仓表 ----------
-- mode: migrate
CREATE TABLE hc_warehouse (
  id          BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  owner_id    TEXT        NOT NULL DEFAULT auth.uid(),
  owner_name  TEXT,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  ship_date   DATE,
  customer    TEXT,
  shop        TEXT,
  biz_type    TEXT,
  brand       TEXT,
  product     TEXT,
  serial      TEXT,
  owner       TEXT,
  express     TEXT
)

-- ---------- 5-8. 表注释 ----------
-- mode: migrate（每条单独执行）
COMMENT ON TABLE hc_customers IS '海石销售-客户表'
COMMENT ON TABLE hc_sales IS '海石销售-销售记录表'
COMMENT ON TABLE hc_products IS '海石销售-产品表'
COMMENT ON TABLE hc_warehouse IS '海石销售-入仓表'

-- ---------- 9-12. 开启行级安全 ----------
-- mode: migrate（每条单独执行）
ALTER TABLE hc_customers ENABLE ROW LEVEL SECURITY
ALTER TABLE hc_sales ENABLE ROW LEVEL SECURITY
ALTER TABLE hc_products ENABLE ROW LEVEL SECURITY
ALTER TABLE hc_warehouse ENABLE ROW LEVEL SECURITY

-- ---------- 13-16. 授权（GRANT 与 RLS 是两道独立的门，缺一即 42501） ----------
-- mode: migrate（每条单独执行）
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.hc_customers TO authenticated, anon
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.hc_sales TO authenticated, anon
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.hc_products TO authenticated, anon
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.hc_warehouse TO authenticated, anon

-- ---------- 17 起. RLS 策略（每张表 4 条：SELECT / INSERT / UPDATE / DELETE） ----------
-- 先 DROP 再 CREATE，保证幂等；每条单独一次 exec_sql（mode: migrate）

-- 客户表
DROP POLICY IF EXISTS hc_customers_select_own ON hc_customers
CREATE POLICY hc_customers_select_own ON hc_customers FOR SELECT TO authenticated, anon USING (owner_id = auth.uid())
DROP POLICY IF EXISTS hc_customers_insert_own ON hc_customers
CREATE POLICY hc_customers_insert_own ON hc_customers FOR INSERT TO authenticated, anon WITH CHECK (owner_id = auth.uid())
DROP POLICY IF EXISTS hc_customers_update_own ON hc_customers
CREATE POLICY hc_customers_update_own ON hc_customers FOR UPDATE TO authenticated, anon USING (owner_id = auth.uid()) WITH CHECK (owner_id = auth.uid())
DROP POLICY IF EXISTS hc_customers_delete_own ON hc_customers
CREATE POLICY hc_customers_delete_own ON hc_customers FOR DELETE TO authenticated, anon USING (owner_id = auth.uid())

-- 销售记录表
DROP POLICY IF EXISTS hc_sales_select_own ON hc_sales
CREATE POLICY hc_sales_select_own ON hc_sales FOR SELECT TO authenticated, anon USING (owner_id = auth.uid())
DROP POLICY IF EXISTS hc_sales_insert_own ON hc_sales
CREATE POLICY hc_sales_insert_own ON hc_sales FOR INSERT TO authenticated, anon WITH CHECK (owner_id = auth.uid())
DROP POLICY IF EXISTS hc_sales_update_own ON hc_sales
CREATE POLICY hc_sales_update_own ON hc_sales FOR UPDATE TO authenticated, anon USING (owner_id = auth.uid()) WITH CHECK (owner_id = auth.uid())
DROP POLICY IF EXISTS hc_sales_delete_own ON hc_sales
CREATE POLICY hc_sales_delete_own ON hc_sales FOR DELETE TO authenticated, anon USING (owner_id = auth.uid())

-- 产品表
DROP POLICY IF EXISTS hc_products_select_own ON hc_products
CREATE POLICY hc_products_select_own ON hc_products FOR SELECT TO authenticated, anon USING (owner_id = auth.uid())
DROP POLICY IF EXISTS hc_products_insert_own ON hc_products
CREATE POLICY hc_products_insert_own ON hc_products FOR INSERT TO authenticated, anon WITH CHECK (owner_id = auth.uid())
DROP POLICY IF EXISTS hc_products_update_own ON hc_products
CREATE POLICY hc_products_update_own ON hc_products FOR UPDATE TO authenticated, anon USING (owner_id = auth.uid()) WITH CHECK (owner_id = auth.uid())
DROP POLICY IF EXISTS hc_products_delete_own ON hc_products
CREATE POLICY hc_products_delete_own ON hc_products FOR DELETE TO authenticated, anon USING (owner_id = auth.uid())

-- 入仓表
DROP POLICY IF EXISTS hc_warehouse_select_own ON hc_warehouse
CREATE POLICY hc_warehouse_select_own ON hc_warehouse FOR SELECT TO authenticated, anon USING (owner_id = auth.uid())
DROP POLICY IF EXISTS hc_warehouse_insert_own ON hc_warehouse
CREATE POLICY hc_warehouse_insert_own ON hc_warehouse FOR INSERT TO authenticated, anon WITH CHECK (owner_id = auth.uid())
DROP POLICY IF EXISTS hc_warehouse_update_own ON hc_warehouse
CREATE POLICY hc_warehouse_update_own ON hc_warehouse FOR UPDATE TO authenticated, anon USING (owner_id = auth.uid()) WITH CHECK (owner_id = auth.uid())
DROP POLICY IF EXISTS hc_warehouse_delete_own ON hc_warehouse
CREATE POLICY hc_warehouse_delete_own ON hc_warehouse FOR DELETE TO authenticated, anon USING (owner_id = auth.uid())

-- ============================================================
-- 建表完成后，用以下只读工具核对（无需 SQL）：
--   workbuddy_cloudservice_db_list_tables  → 4 张表、RLS=on
--   workbuddy_cloudservice_db_list_rls     → 16 条策略
--   workbuddy_cloudservice_db_describe_table {table:'hc_sales'} → 字段/默认值
-- ============================================================
