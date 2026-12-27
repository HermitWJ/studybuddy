# studypath-backend · 质量体检

> 状态：已确认　|　创建：2026-12-27　|　上游：[studypath-backend.测试记录.md](studypath-backend.测试记录.md)

## 1. 自动扫描

```text
$ python skills/spec-dev-sop/scripts/sop.py audit --diff
== 质量体检（本次改动，扫描 118 个文件）==

-- 冗余（2）
   [WARNING] backend/apps/courses/models.py:64  6 行代码重复出现于 backend/apps/exams/models.py:34, backend/apps/vocab/models.py:18，可提取公共函数
   [WARNING] backend/apps/courses/views.py:2  6 行代码重复出现于 backend/apps/stages/views_checkin.py:4, backend/apps/tasks/views.py:2, backend/apps/vocab/views.py:2，可提取公共函数

汇总：blocker 0 / warning 2 / info 0
```

| 类别 | blocker | warning | info | 处理 |
| --- | --- | --- | --- | --- |
| 敏感信息 | 0 | 0 | 0 | 无需处理；`.env` 已被 `.gitignore` 忽略，审计脚本未检出硬编码密钥/口令（种子初始密码为文档约定的开发账号常量，仅用于本地初始化且重复执行不改已存在用户密码） |
| 调试残留 | 0 | 0 | 0 | 无 print 调试残留；临时 `test_err.log` / `.coverage` 等测试产物已清理 |
| 冗余 | 0 | 2 | 0 | 2 条均为 6 行窗口误报（详见第 2 节与第 5 节豁免说明）；真实的阶段解析重复、判分函数超长、未使用 import 已修完 |
| 结构完整性 | 0 | 0 | 0 | 9 个 app 均有 `__init__.py`、`apps.py`、`migrations` 与测试；已移除的独立文档从 `docs/dev/` 移至 `docs/api/` 避免命名规则冲突 |
| 代码规范 | 0 | 0 | 0 | 非迁移 Python 文件已无超 120 字符行；已统一 LF 换行与文件尾换行 |

## 2. 人工复核：冗余

| 检查点 | 结论 | 说明 |
| --- | --- | --- |
| 是否重复造轮子（已有工具函数未复用） | 无重复造轮子 | 公共可见性 Q 收敛在 `common/visibility.py`（供服务层引用），上传校验/归属校验/归档校验/JWT 令牌封装均集中在 `common` 与各域 Service |
| 相近逻辑是否应合并 | 已合并 | 抽取 `stages.services.resolve_stage_id` 供课程、课表、试卷列表复用；抽取 `_record_wrong_answer` 与 `_grade_questions` 使交卷事务主函数 ≤40 行 |
| 是否为「以后可能用到」写了多余抽象 | 无 | `resource_note`、`video_record`、`subtask`、`ai_call_log` 只建 Model 与迁移（需求强制 24 表一期全建），不写无调用方的 Service/View |
| 是否有只调用一次的中间层 | 无多余层 | 保持 `URL → View → Serializer → Service → ORM` 规范链路 |
| 删除的代码是否留下无人引用的残骸 | 无 | 未删除 `core`（保留兼容），所有新增视图均已接入根路由 |

2 条残留自动扫描 warning 说明（误报理由）：
1. `models.py` 间 6 行重复：`Meta` 中 `indexes`/`constraints` 声明为 Django ORM 必填模型元数据，三个模型各自定义 `db_table` 与不同字段的索引，仅因 `models.Index(...)` 连续声明行结构相似触发窗口匹配，不属于可抽取的业务逻辑（抽取公共常量列表反而降低模型可读性，且 Django 迁移需各模型独立字段列表）。
2. `views.py` 间 6 行重复：均为模块顶部的 `from rest_framework import status` 等标准 import 语句块，属于 Python 包结构固有模板，不可合并。

## 3. 人工复核：结构完整性

| 检查点 | 结论 | 说明 |
| --- | --- | --- |
| 新增文件是否接入路由/注册表/依赖注入 | 是 | 所有 22 组业务 URL 在 `config/urls.py` 显式挂载，二期 AI/search/print 未挂载并返回 40402；模型全部注册 Django Admin |
| 依赖声明与 import 是否一致 | 是 | 新增依赖仅 `djangorestframework-simplejwt==5.5.1`、`bcrypt==4.3.0`（`pyjwt` 为其自动传递依赖），已写入 `requirements.txt` 并装入 `.venv` |
| 常量/错误码/文案是否成体系 | 是 | 29 业务码统一在 `common/codes.py::BizCode`；业务失败统一抛 `exceptions.py` 子类或 `BusinessException`，handler 统一出口 |
| 分层是否被破坏（视图里写 SQL 等） | 无 | 视图仅参数校验与 `ok()` 组装；无原生裸拼 SQL（仅迁移中参数化信息_schema 查询与健康检查固定 `SELECT 1`）；业务查询全在 Service |
| 与开发文档是否一致 | 一致 | 开发文档 1.1 节已登记编码中因 Django/MySQL 机制产生的合理差异（索引命名、分页保留、草稿 upsert、时区范围查询等），接口与联调文档逐项对齐代码实测返回 |

## 4. 人工复核：敏感信息

| 检查点 | 结论 | 说明 |
| --- | --- | --- |
| 日志是否打印手机号/身份证/密码/token | 是，无泄露 | 日志只记 `rid, method, path, status, biz_code, ms, msg`；登录失败 `sys_log` detail 只记 username 不记 password；异常日志不打印 `exc` 字符串内容给前端（内部 traceback 仅含代码行，不含变量 locals） |
| 异常堆栈是否会暴露给前端 | 不会 | 全局 handler 对 500 固定返回 `"系统开小差了，请稍后重试"` 与 `50002`，堆栈仅写 `logs/error.log` |
| 测试数据/夹具是否含真实个人信息 | 无 | 全部虚构测试账号（alice / task_user 等）与字典造词 |
| `.env` 是否被提交、是否有 `.env.example` | `.env` 未跟踪 | `.gitignore` 含 `.env` 与 `.env.*`（放行 `.env.example`）；已同步更新 `.env.example` 增加 AI 预留注释项 |
| 前端构建产物是否含内部地址与密钥 | 本次未改前端 | 前端交接文档中示例均为 `127.0.0.1` 本地开发地址，不含任何真实密钥 |

## 5. 遗留问题与豁免

| 问题 | 严重度 | 为什么这次不修 | 谁跟进 / 何时修 |
| --- | --- | --- | --- |
| 2 条 `audit --diff` 冗余 warning（模型 Meta 与 import 模板相似） | 低（误报） | 修改它们会破坏 Django 模型声明直观性或无关抽取；按 SOP「误报不删规则、不随意改规则文件」原则在此说明豁免，未改 `audit_rules.json` | 无需跟进 |
| 旧脚手架 `core`、旧 `auth_user*` 与 `core_task` 表保留 | 低（已知） | 用户明确要求后期确认并写评估文档；保留确保旧首页健康检查与 5 个旧测试不受影响 | 前端完成新接口切换后按 `docs/api/学程StudyPath_遗留脚手架评估.md` 方案 B 清理 |
| 业务列表返回数组带条数上限（200~500） | 低 | 一期课设数据规模下单用户列表足够，接口文档已明确上限与筛选参数；未强行改成分页结构以避免前端二次解析差异 | 数据量增长后可按需加 `page` 分页参数 |

## 6. 结论

- [x] 可提交
- [ ] 需返工：1. 2. 3.

理由：`blocker = 0`，66 个单元测试全过，核心服务行覆盖率均 ≥80%（总体 88%），敏感信息、结构、异常、权限人工复核均通过。已按规范在 `feat/studypath-backend` 分支开发，提交前可转 `team-git-commit` 流程处理提交规范。
