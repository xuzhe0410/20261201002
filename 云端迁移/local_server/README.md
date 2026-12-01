# 本地模拟环境使用说明

在不上云的情况下，用本地 SQLite + 本地 HTTP 服务把云端链路完整跑通。
页面、接口、字段、权限行为都与云端版一致，后续上云只需换掉前端 SDK 引入。

## 启动

在本目录执行：

```
python server.py
```

看到下面这行即启动成功：

```
本地模拟服务已启动: http://127.0.0.1:8787/
```

浏览器打开：**http://127.0.0.1:8787/**

> 这是零依赖方案，只用 Python 标准库。首次启动会自动建表并灌入 3195 条数据。
> 需要局域网访问时，把 `server.py` 顶部的 `HOST` 改为你的内网 IP。

## 登录

| 项目 | 值 |
|---|---|
| 测试手机号 | `13800138000` |
| 验证码 | `123456` |

点「获取验证码」后，页面会自动回填手机号和验证码，直接点「登录 / 注册」即可。
这个账号对应已导入数据的 owner（`local-admin`），登录后能看到全部业务数据。

也可以用其他任意 11 位手机号注册，但按模拟 RLS 规则看不到管理员的数据，可用于验证账号隔离。
「微信登录」在本地直接建立管理员会话，不走真实授权跳转。

## 验证点

1. **客户表**：237 条，分页、搜索、新增、编辑、删除。
2. **销售记录表**：2279 条，按月份/客户/店铺筛选，2026-09 金额 ¥411,822.71。
3. **产品表**：181 条；**入仓表**：916 条。
4. **销售月报**：加载月度汇总，合计 ¥1,451,355.58。
5. **批量导入 JSON**：可把 `../导入数据/*.json` 粘贴进任意表测试写入。
6. **账号隔离**：换手机号登录后业务表为 0 条，验证 RLS 模拟生效。

## 架构对应关系

| 本地模拟 | 云端真实 |
|---|---|
| SQLite `haishi_local.db` | PostgreSQL 云数据库 |
| `db.py` 建表 + owner_id 默认值 | `01_建表与RLS.sql` |
| 服务端强制 `owner_id = 当前用户` | RLS 策略 `owner_id = auth.uid()` |
| `/api/rest/v1/<table>` | PostgREST 数据库接口 |
| 手机号 OTP / 微信登录模拟 | WorkBuddy Cloud Auth |
| `cloud-mock.js` | `@tencent-ai/workbuddy-cloud-sdk` |

`index.html` 的业务代码与 `../02_云版报表系统.html` **完全一致**，只替换了 SDK 引入和配置地址。
因此本地验证通过的行为可以直接平移到云端。

## 切换到真实云端

1. 在 `index.html` 里把 `<script src="cloud-mock.js"></script>` 换成云端 CDN：

   ```html
   <script src="https://cdn.jsdelivr.net/npm/@tencent-ai/workbuddy-cloud-sdk@dev/lib/index.global.js"></script>
   ```

2. 把 `PUBLIC_CONFIG` 换成发布环境返回的真实值。
3. 按 `../04_上线操作清单.md` 建表、开登录、发布、导入数据。

业务 JS（登录门、CRUD、月报、导入）不需要改动。

## 自检命令

```
python test_local.py          # 后端 15 项：接口、分页、筛选、CRUD、隔离、金额
node test_mock_adapter.mjs    # 前端 9 项：适配器与本地服务配合
python build_local_page.py    # 云版页面有改动时重新生成本地页面
```

## 数据重置

删除 `haishi_local.db` 后重新启动 `server.py`，会自动重建并从 `../导入数据/` 灌入初始数据。
会话表也会一并重建，需重新登录。
