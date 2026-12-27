# studypath-backend · 遗留脚手架与历史表处置评估文档

> 状态：待后期确认（本次后端开发默认采用「最小侵入保留」策略）　|　创建：2026-12-27
> 关联需求：`studypath-backend`（分支 `feat/studypath-backend`）

## 1. 背景与现状盘点

仓库初始脚手架包含 Django 示例 app `core` 与默认 `auth` 用户体系：

| 对象 | 位置 / 表名 | 现状 | 现有依赖方 |
| --- | --- | --- | --- |
| 健康检查接口 | `GET /api/health/`（带尾斜杠） | 返回裸 JSON：`{status:"ok", service, time, database:{connected, engine, version, error}}` | 前端 `src/api/task.js` 的 `getHealth()`、首页展示；`core/tests.py::HealthApiTests` |
| 示例任务 CRUD | `/api/tasks/`（GET/POST/PATCH/DELETE） | `core.Task` 模型，默认分页 `{count, results}`，无登录鉴权 | 前端 `src/api/task.js` 的 `getTasks/createTask/updateTask/deleteTask`；`core/tests.py::TaskApiTests` |
| 脚手架任务表 | `core_task`（MySQL） | 存示例 title/done/created_at | `core` 模型 |
| 默认用户表 | `auth_user` 及 `auth_group`、`auth_permission`、`auth_user_groups` 等 M2M 表 | Django 默认用户体系；库中已有迁移记录与表结构 | Django 自带 `admin` 迁移记录、旧 `auth_user` 数据 |
| 业务数据库表 | 新增 `users` 等 24 张表 | 本次新建；`users.User`（`password` 映射列 `password_hash`）作为 `AUTH_USER_MODEL` | 新的 `/api/v1/` 全部接口 |

## 2. 本次开发已采用的默认处置（安全默认）

1. **保留旧表，不删任何历史数据**：`core_task`、`auth_user*` 全部原样保留，不回滚、不删除。新 `users` 表独立创建（用户名空间独立，互不冲突）。
2. **保留 `core` 代码与 `/api/` 路由**：旧前端首页健康检查和示例任务接口继续可用。仅为配合全局 DRF `DEFAULT_PERMISSION_CLASSES = IsAuthenticated`，在 `core/views.py` 给 `health` 和 `TaskViewSet` 显式加了 `permission_classes = [AllowAny]`。**接口路径、请求参数、成功响应与列表分页结构保持不变**；错误响应（如 400/404）受全局统一异常处理器影响返回业务码信封 `{code, message, data, request_id, timestamp}`（现有前端 `frontend/src/api/request.js` 已兼容读取 `message`），非 `/api` 的页面 404 同样返回该信封 JSON（`code=40402`）。
3. **新增独立的健康检查 `/api/health`**（无尾斜杠，公开可访问）：返回统一信封 `data={db, media_writable, disk_usage}`，供新前端与部署巡检使用；与旧 `/api/health/` 并存。
4. **`AUTH_USER_MODEL` 切换到 `users.User`**：Django 的 `admin` 日志表（`django_admin_log.user_id`）在迁移时改为指向 `users.User`（新表均新建无历史包袱）。旧 `auth_user` 表里的账号**不能**再用于新系统登录（新系统只认 `users` 表），但仍留在库中备查。

## 3. 后期可选方案对比（供用户拍板）

### 方案 A：长期并存（现状延续）

- 做法：一直保留 `core` 和旧表，业务只用 `apps/*` 与 `/api/v1/`。
- 优点：零迁移风险，脚手架随时可回退。
- 缺点：库中永久多 6~7 张无用表；`core.Task` 与 `apps.tasks.Task` 命名相近，新同事阅读代码易混淆。
- 适用：近期需要频繁做脚手架对比演示。

### 方案 B：前端切换完成后一次性清理（推荐目标态）

- 前置条件：前端首页健康检查改为调 `GET /api/health`（解析 `res.data.db`）或 `/api/v1` 信封；不再调用 `task.js` 中的 `/api/tasks/`。
- 步骤：
  1. 删除前端 `src/api/task.js` 与首页对示例任务的调用，改调新接口。
  2. 后端 `settings.INSTALLED_APPS` 移除 `"core"`，根路由删除 `path("api/", include("core.urls"))`（或仅保留 `path("api/health/", ...)` 重定向到新 health 以防书签失效）。
  3. 删除 `backend/core/` 目录。
  4. 数据库手动清理遗留表（**不要在代码迁移里自动 DROP 生产表**，需先备份）：
     ```sql
     -- 执行前先 mysqldump 备份 studybuddy 库
     DROP TABLE IF EXISTS django_admin_log;  -- 若确认不需要旧日志（一般建议保留该表，仅删业务旧表）
     DROP TABLE IF EXISTS core_task;
     DROP TABLE IF EXISTS auth_user_user_permissions, auth_user_groups, auth_user;
     -- auth_group / auth_group_permissions / auth_permission 被 django.contrib.auth 框架表引用，除非同时卸载 auth，否则不建议删
     ```
  5. 跑 `python manage.py migrate --fake core zero` 清理 `django_migrations` 中 `core` 的记录（或删除 `core` 后忽略历史记录行）。
- 风险：若误删 `auth_permission` / `contenttypes` 相关表会影响 `django.contrib.admin` 与权限表。因此建议只删 `core_task` 与 `auth_user` 三件套（若保留 `django.contrib.auth` 应用，删除 `auth_user` 后需避免 Django 系统检查或 Admin 再访问默认模型——由于 `AUTH_USER_MODEL` 已是 `users.User`，Django 不会再用 `auth.User` 模型，但 `auth` 框架迁移表会期望 `auth_user` 存在；**所以更稳妥的清理是：只删 `core_task` 与 `core` app，保留 Django 自带的 `auth_*` 空表**，它们不存新业务数据也无副作用）。

### 方案 C：物理外键 / 用户表合并迁移

- 不做。`users` 与 `auth_user` 主键不兼容且密码哈希算法不同（旧默认 PBKDF2，新系统 bcrypt），强行合并会导致老密码校验失败或主键冲突；脚手架阶段没有需要迁移的真实用户数据，直接废弃旧表即可。

## 4. 建议结论

- **短期（本次）**：采用方案 A 的保守形态，保证旧首页和旧测试 100% 通过，新功能全部在 `/api/v1`。
- **后期前端联调完成后**：执行方案 B 的精简版——删 `core` app 与 `core_task` 表；Django 内建 `auth_*` 框架表保留不删（属 Django 自带 `auth` app 的正常迁移产物，无安全风险也不影响业务）。
