# studypath-backend · 开发文档

> 状态：已确认　|　创建：2026-12-27　|　确认人：用户　|　确认时间：2026-12-27
> 上游方案：[studypath-backend.需求方案.md](studypath-backend.需求方案.md)（门禁跳过记录见方案第 10 节）

## 1. 文件级改动清单

| # | 文件路径（相对 backend/） | 新增/修改 | 职责 | 关键内容 |
| --- | --- | --- | --- | --- |
| 1 | `requirements.txt` | 修改 | 钉版依赖 | 追加 `djangorestframework-simplejwt==5.5.1`、`bcrypt==4.3.0` |
| 2 | `config/settings.py` | 修改 | 全局配置 | `AUTH_USER_MODEL="users.User"`、SimpleJWT、bcrypt、DRF 默认 JWT/IsAuthenticated/自定义 handler/分页、MIDDLEWARE 挂 RequestIdMiddleware、JSON 日志与文件轮转、`DATA_UPLOAD_MAX_MEMORY_SIZE=25*1024*1024`、`AI_*` 环境变量读取（一期默认关） |
| 3 | `config/urls.py` | 修改 | 根路由 | 保留 `admin/`、`api/`（core），新增 `/api/health` 与 `/api/v1/` 下各域路由 |
| 4 | `core/views.py` | 修改 | 兼容旧脚手架 | `health` 与 `TaskViewSet` 显式 `AllowAny`，响应结构不变 |
| 5 | `apps/__init__.py` 与各 app `__init__.py/apps.py/migrations/__init__.py` | 新增 | 9 个 app 包 | 含 `apps.common`（无 label 冲突）、`users` 等，`apps.py` 的 `name` 为完整 `apps.xxx`，`label` 用默认小写名 |
| 6 | `apps/common/codes.py` | 新增 | 29 业务码常量 | `BizCode` |
| 7 | `apps/common/exceptions.py` | 新增 | 异常层次 | `BusinessException` 及子类（含 40902/40903/40904/42201/42202/42203/41301/41501/42901/50302 等） |
| 8 | `apps/common/response.py` | 新增 | 统一信封 | `envelope()` / `ok()`（含 `request_id` 与 ISO timestamp） |
| 9 | `apps/common/handler.py` | 新增 | 全局异常出口 | BusinessException / IntegrityError(→500 50001) / OperationalError(→503 50301) / DRF 异常归一化（401→40101 或 40102、404→40401 或 40402、405→40501、400→40001 field_errors、403→40301）/ 未捕获→500 50002 |
| 10 | `apps/common/middleware.py` | 新增 | Request-ID 与 JSON 日志 | 透传/生成 `X-Request-Id`，写响应头；访问日志含 rid/uid/status/code/ms，慢请求 >1000ms WARN，不记 body/密码/token |
| 11 | `apps/common/permissions.py` | 新增 | 权限与归属 | `IsAdminRole`、`get_owned_object`（本人含软归属模型 user_id；course 走 `owner_course`）、`check_stage_writable` |
| 12 | `apps/common/pagination.py` | 新增 | 统一分页 | `StandardPagination`（可选 `?page=` 触发，越界 40002；`data={total,page,page_size,items}` 并包完整信封） |
| 13 | `apps/common/validators.py` | 新增 | 上传校验 | 扩展名白名单、20MB 上限（41301/41501）、MIME 基础检查、UUID 安全文件名 |
| 14 | `apps/common/models.py` | 新增 | SysLog | `db_table="sys_log"` + `record(request, action, ...)` |
| 15 | `apps/common/visibility.py` | 新增 | 公共可见性 Q 对象 | `public_or_owner_q(user_id, edu_level)` 供 word_book/question/resource 复用，避免三处重复 |
| 16 | `apps/common/auth.py` | 新增 | JWT 细节归一化 | 自定义 `JWTAuthentication` 子类：区分未携带(40101) 与 过期/非法(40102)，禁用时抛 40104 |
| 17 | `apps/common/admin.py` + 各 app `admin.py` | 新增 | Django Admin | 24 模型注册；公共三表支持上架/下架 action 写 SysLog、默认填充 `created_by` |
| 18 | `apps/common/management/commands/seed_base.py` | 新增 | 种子数据 | 幂等创建 admin/student、2 本内置词书+单词、示例题库、示例公共资料（`public/cet4_intro.txt` 文件落盘） |
| 19 | `apps/users/{models,serializers,services,views,urls_auth,urls_user}.py` | 新增 | 用户域 | `User`（AbstractBaseUser，password 映射 password_hash，is_staff/has_perm 属性方法）、`UserSetting`；注册/登录/刷新/me；10 分钟失败限流 |
| 20 | `apps/stages/{models,serializers,services,views,urls,urls_checkin}.py` | 新增 | 阶段/目标/打卡 | Stage/Goal/CheckIn；首个阶段自动 is_current；切换、归档、目标 upsert、打卡幂等（事务+唯一约束兜底）与连续天数 |
| 21 | `apps/courses/{models,serializers,services,views,urls_course,urls_schedule,urls_resource}.py` | 新增 | 课程/课表/资料 | Course/ScheduleItem/Resource/ResourceNote/VideoRecord；课表冲突检测（周次区间+时段相交）、上传/列表/详情更新/删除（公共 40302）、预览 `/media/` URL |
| 22 | `apps/tasks/{models,serializers,services,views,urls_task,urls_focus}.py` | 新增 | 任务/专注 | Task/Subtask（仅建表）/FocusSession；CRUD、toggle、开始（有未结束专注返回 40001）、暂停/恢复、结束（有效时长不含暂停）、放弃、历史 |
| 23 | `apps/vocab/{models,serializers,services,views,urls_book,urls_word}.py` | 新增 | 词汇域 | WordBook/Word/UserWord/ReviewLog；可见词书、自建增删改、词内单词（单条或批量 items）、复习队列（不认识→模糊→未学，另追加到期清晰词）、掌握度提交、生词本（批量组装 Word 字段） |
| 24 | `apps/exams/{models,serializers,services,views,urls_question,urls_paper,urls_wrong}.py` | 新增 | 测评域 | Question/Paper/PaperQuestion/AnswerRecord/WrongBook；题库 CRUD、组卷（100 分精确分摊、错题卷来源）、详情按状态脱敏答案、草稿暂存、事务交卷（行锁、客观题判分、错题首次=1、回滚测试） |
| 25 | `apps/ai/{models,apps}.py`（含迁移） | 新增 | AI 日志表 | 只建 `AiCallLog` 模型与迁移，**不建 views/urls**，一期无 AI 接口 |
| 26 | `apps/analytics/{services,views,urls_stats,urls_report}.py` | 新增 | 看板/导出/健康 | overview（无当前阶段返回零值）、CSV UTF-8 BOM 导出、新 `/api/health` |
| 27 | 各 app `tests.py`（或 `tests/`） | 新增 | 单元测试 | 九类矩阵，覆盖一期各域与 common |
| 28 | `docs/dev/studypath-backend/*.md` 与 `docs/api/*.md` | 新增/填写 | SOP 四件套 + 评估文档 + 接口联调文档 | 方案、开发文档、测试记录、质量体检（均在 `docs/dev/studypath-backend/`）；`docs/api/学程StudyPath_遗留脚手架评估.md`、`docs/api/接口与联调文档.md` |

### 1.1 编码实测后确认的实现调整（与上游示例代码的差异，均已落地验证）

1. **索引命名（Django E030 限制）**：Django 系统检查要求全项目索引名唯一（严于 MySQL 表级唯一），7 组重名索引采用带表前缀的唯一名，其余与需求 4.5 一致：
   - `resource`：`idx_res_course_type`（原 `idx_course_type`）、`idx_res_owner_status`（原 `idx_owner_status`）
   - `question`：`idx_q_owner_status`（原 `idx_owner_status`）
   - `word_book`：`idx_wb_owner_status`（原 `idx_owner_status`）
   - `sys_log`：`idx_syslog_request_id`、`idx_syslog_user_time`、`idx_syslog_action_time`（避免跨表重名 E030）
   - `ai_call_log`：`idx_ai_request_id`（原 `idx_request_id`）
   - `focus_session`：`idx_focus_task`（原 `idx_task`）；`answer_record`：`idx_ar_user_time`（原 `idx_user_created`，列修正为 `answered_at`）
   - `video_record`：`idx_vr_course`、`idx_vr_user_stage`；`check_in`：`idx_ci_user_stage`
2. **迁移引导命令 `python manage.py bootstrap_migrate`**：旧脚手架库已应用 `admin.0001`（其迁移依赖新的 `users.0001`），直接 `migrate` 会触发 `InconsistentMigrationHistory`。该命令在旧库上先单独执行 `users.0001` DDL 并登记迁移记录，再调标准 `migrate`；在全新空库上直接执行标准 `migrate`。配套 `users.0002_admin_log_user_fk` 移除旧库 `django_admin_log.user_id` 指向 `auth_user` 的旧外键（旧列 `int` 与 `users.id` `bigint` 不兼容，ORM 关联不受影响）。
3. **分页与格式参数**：全局默认分页保持 DRF 原生 `PageNumberPagination`，以保证旧 `/api/tasks/` 的 `{count, results}` 与旧测试不变；新业务列表接口统一 `ok([...])` 返回数组（支持 query 筛选，返回上限 200~500 条并在文档标明）。`StandardPagination` 类保留备用。`REST_FRAMEWORK` 设置 `FORMAT_QUERY_PARAM = None` / `URL_FORMAT_OVERRIDE = None`，使 `/reports/export?format=csv` 不被 DRF 渲染格式协商截胡。
4. **MySQL 时区表兼容性（Windows）**：实测本机 MySQL 未装载时区表（`CONVERT_TZ` 返回 NULL），`DateTimeField__date` 查询会失效；所有「当日已完成」「按日查专注」统一改为 Python 计算的 `本地日起始时间（aware datetime）<= 字段 < 次日` 区间查询。
5. **判分与草稿一致性**：`submit_paper` 写 `answer_record` 使用 `update_or_create`（暂存草稿后正式交卷不会撞 `uk_paper_question_answer` 唯一约束），交卷时未传题目的作答自动合并已暂存草稿；`correct_rate` 为客观题正确率。删除已被试卷引用的自建题目时自动改为 `status=2` 软下架以保留历史试卷完整可追溯。
6. **公共路由 401 语义**：自定义 JWT 认证类对未携带 token 返回 `None`，使 `AllowAny` 接口匿名可用；受保护接口由权限层抛 `NotAuthenticated` 经全局 handler 映射为 `40101`（携带了非法/过期 token 为 `40102`）。异常 handler 不访问懒加载 `request.user`，避免异常处理中二次触发认证。
7. **bcrypt 存储格式**：Django `BCryptPasswordHasher` 输出形如 `bcrypt$$2b$12$...`（带算法标识前缀），字段列名为 `password_hash`，Model 字段名为 `password`（`save(update_fields=["password"])`）。

## 2. 关键流程

### 2.1 主流程时序

```
客户端
  → RequestIdMiddleware（生成/透传 X-Request-Id，request.request_id）
  → Django 路由（/api/v1/... 无尾斜杠；/api/... 走旧 core）
  → JWTAuthentication（无 token 40101 / 过期无效 40102 / 禁用 40104；公开接口 AllowAny）
  → DRF permission_classes（IsAdminRole 等，角色不足 40301）
  → Serializer（格式/必填/取值范围校验，失败 40001，data.field_errors）
  → Service（业务规则、归属 get_owned_object / owner_course → 40302/40401，归档 check_stage_writable → 42201）
      ├─ 单表写：ORM save/create
      └─ 多表写：with transaction.atomic():
            · 注册：users + user_setting
            · 阶段切换：其余 is_current=False + 当前 True
            · 打卡：查重 + create（uk_user_date 并发兜底）
            · 组卷：paper + paper_question（批量）
            · 交卷：select_for_update(paper) → status= submitted? 42202 → 空白? 42203 → answer_record + wrong_book + paper 更新
  → ok(data, http_status, request) → {code:0, message:"ok", data, request_id, timestamp}
  ← 异常抛 BusinessException → custom_exception_handler → envelope（4xx WARN / 5xx ERROR + traceback，含 rid）
```

事务边界：
- 交卷：`transaction.atomic` 包住「锁定 paper → 判分 → 写 answer_record / wrong_book → 更新 paper」。任一步抛错整体回滚，`IntegrityError` 由 handler 映射 500/50001（AC-08）。
- 打卡：`transaction.atomic` 内查重 + 创建，捕获 `IntegrityError` 转 `CheckinDuplicateError(40904)` 防并发双写（需在 atomic 外层捕获避免 MySQL 事务中毒：service 内先查 + 视图/handler 对 IntegrityError 兜底；为同时满足幂等 40904 与 AC-08 50001，check_in 使用内层 `transaction.atomic()` savepoint 捕获 `IntegrityError` 后抛 40904）。
- 注册：`transaction.atomic` 创建 user + setting；username 前置查重 40901，唯一约束并发冲突由 handler 或 service 转 40901。

### 2.2 分支流程

| 条件 | 走向 | 返回 |
| --- | --- | --- |
| 用户首次创建阶段 | 无其它阶段时 `is_current=True` | 201，前端可直接拉任务/看板 |
| 阶段已归档（status=archived） | 写接口（目标/打卡/任务/课表/资料写入/专注结束等）调 `check_stage_writable` | 422/42201，读接口正常 |
| 按 id 访问资源不存在 | `get_owned_object` 查无 pk | 404/40401 |
| 按 id 访问存在但非本人 / 公共内容写 | `get_owned_object` 查到 pk 但 user_id 不符；公共词书/题库/资料 owner_id IS NULL | 403/40302 |
| 公共内容对学生列表可见性 | `Q(owner_id__isnull=True, status=1, edu_level=user.edu_level) \| Q(owner_id=user.id)` | 只返回本人或上架公共内容 |
| 试卷 draft 详情 | `status=="draft"` | questions 不含 `answer/analysis`，含 `my_answer`（已暂存草稿） |
| 试卷 submitted 详情 | `status=="submitted"` | questions 含 `answer/analysis/is_correct/score_got/user_answer` |

## 3. 数据结构与类型

```text
Envelope<T> = {
  code: int,            # 0 成功；非 0 为业务码（见 29 码表）
  message: string,      # 成功 "ok"，失败可读中文说明
  data: T | null,       # 列表接口为数组 T[]；分页请求 data={total,page,page_size,items}；失败一般为 null 或 {field_errors}
  request_id: string,   # 与响应头 X-Request-Id 一致
  timestamp: string     # ISO8601 本地时间（Asia/Shanghai）
}

角色 role: 'student' | 'admin'
学段 edu_level: 'college' | 'high' | 'middle'（一期默认 college）
优先级 priority: 'high' | 'medium' | 'low'
题型 qtype: 'single' | 'multiple' | 'judge' | 'blank' | 'essay'
掌握度 mastery: 'clear' | 'fuzzy' | 'unknown'
专注状态 status: 'running' | 'paused' | 'finished' | 'abandoned'
公共状态 status: 0 草稿 | 1 已上架 | 2 已下架
```

关键实现细节（对《代码开发文档》示例代码的修正，均在本需求范围内）：
1. `User` 密码字段 `password = CharField(db_column="password_hash")`，`PASSWORD_HASHERS` 首项 `BCryptPasswordHasher`；`is_staff`/`is_superuser` 用 property（role=='admin'），并实现 `has_perm`/`has_module_perms`/`has_module_perms`，不新增权限 M2M 表。
2. `AnswerRecord` 索引 `idx_user_created` 建在 `["user_id", "answered_at"]`（原 DDL 引用了不存在的 `created_at` 列，会导致 MySQL 建索引失败）。
3. `WrongBook.last_wrong_at` 用 `default=timezone.now`（不能用 `auto_now_add`，否则再次答错不刷新时间）；首次答错 `get_or_create(..., defaults={"wrong_count": 0, "last_wrong_at": ...})` 后统一 `+1`，保证首次为 1（原文档首次会变成 2）。
4. 组卷分值：基础分 `base = 100 // n`，前 `100 % n` 题各多分 1 分，`total_score` 精确等于 100；手动 `question_ids` 先去重并保持用户传入顺序。
5. 交卷 `correct_rate` = 客观题答对题数 / 客观题总题数（无客观题则为 0.0，保留 4 位小数），主观题不计规则分，`is_correct=None, score_got=0`；提交后详情返回完整批改结果。
6. 所有跨表关联（`word_id`、`question_id`、`course_id`、`resource_id`）均用 `BigIntegerField` 批量查回映射，禁止 `select_related('word')` / `word__book_id` 写法（无 FK 会抛 FieldError）。
7. 专注结束有效时长：优先使用前端传入 `duration_min`（若有）并夹紧到 `[0, elapsed_min + 5]` 容差区间；未传则用 `elapsed_min - paused_min`，`abandon=True` 时 `status=abandoned`。防止负数和篡改超时长。
8. `resources` 学生个人上传默认 `status=1`（本人立即可预览）；管理员在 Admin 新建公共内容默认 `status=0` 草稿（Q-09 安全口径）。
9. URL 全部不带尾斜杠（除保留的旧 `/api/health/`）；不在请求中提供尾斜杠即 40402/40401 统一信封（非 DRF 视图路径由自定义 handler 或 `handler404` 兜底为 JSON 404/40402）。

## 4. 新增/修改的函数签名

| 位置 | 签名 | 职责 | 异常 |
| --- | --- | --- | --- |
| common/response.py | `ok(data=None, http_status=200, request=None) -> Response` | 成功信封 | - |
| common/exceptions.py | `BusinessException(message="请求处理失败", code=None, data=None, http_status=None)` | 业务异常基类 | - |
| common/permissions.py | `get_owned_object(model, pk, user_id, *, stage_id=None) -> Model` | 归属校验 | `DataNotOwnedError`(40302) / `NotFoundError`(40401) |
| common/permissions.py | `check_stage_writable(stage) -> None` | 归档只读校验 | `UnprocessableError`(42201) |
| common/validators.py | `validate_upload(upload: UploadedFile) -> str` | 校验扩展名/大小/MIME 返回 ext | 41501 / 41301 |
| users/services.py | `register(username: str, password: str, edu_level: str = "college") -> tuple[User, dict]` | 注册 + 默认设置 + 签发 JWT | 40901 |
| users/services.py | `login(username: str, password: str, request) -> tuple[User, dict]` | 限流 + 鉴权 + 审计 | 42901 / 40103 / 40104 |
| users/services.py | `issue_tokens(user) -> dict` | 生成 access/refresh（带 role claim） | - |
| stages/services.py | `create_stage(user_id, grade, semester, name, *, edu_level="college", start_date=None, end_date=None) -> Stage` | 建阶段（首个自动当前） | 40903 |
| stages/services.py | `activate_stage(user_id, stage_id) -> Stage` / `archive_stage(user_id, stage_id) -> Stage` | 切换 / 归档（归档当前后自动切到最近可用阶段或置空） | 40302/40401 |
| stages/services.py | `set_goal(user_id, stage_id, target_score, weekly_minutes, vocab_goal) -> Goal` | upsert 目标 | 40302/40401/42201 |
| stages/services.py | `check_in(user_id, stage_id=None) -> tuple[CheckIn, dict]` | 打卡 + 连续统计 | 40904/42201/40401 |
| stages/services.py | `check_in_streak(user_id) -> dict` | `{current, longest, total}` | - |
| courses/services.py | `owner_course(user_id, course_id) -> Course` | 经 course→stage.user_id 校验归属 | 40401/40302 |
| courses/services.py | `add_schedule(user_id, data: dict) -> ScheduleItem` | 课表新增与冲突检测（同事务） | 40902/40302/42201/40001 |
| courses/services.py | `visible_resources(user_id, edu_level, course_id=None, scope="all")` | 公共+本人资料 queryset | - |
| tasks/services.py | `toggle_task(user_id, task_id) -> Task` / `start_focus(user_id, task_id=None) -> FocusSession` | 打勾 / 开始专注 | 40302/42201/40001 |
| tasks/services.py | `finish_focus(user_id, session_id, paused_min=0, duration_min=None, abandon=False) -> FocusSession` | 结束或放弃专注 | 40302/40401/40001/42201 |
| vocab/services.py | `review_queue(user_id, book_id, limit=20) -> list[Word]` | 复习优先级队列 | 40401/40302/40001 |
| vocab/services.py | `review_word(user_id, word_id, mastery, correct=False, mode="card") -> UserWord` | 掌握度 + review_log（事务） | 40001/40401 |
| exams/services.py | `compose_paper(user_id, edu_level, title, question_ids=None, *, course_id=None, qtype=None, chapter=None, count=10, from_wrong=False) -> Paper` | 手动/随机/错题组卷 | 42203/40001 |
| exams/services.py | `judge_objective(q: Question, user_answer) -> bool` | 客观题判分（多选忽略顺序、填空去空白忽略大小写） | - |
| exams/services.py | `submit_paper(user_id, paper_id, answers: dict[int, str]) -> dict` | 行锁事务判分、写错题 | 40401/40302/42202/42203 |
| exams/services.py | `save_draft(user_id, paper_id, answers: dict[int, str]) -> dict` | 暂存草稿（upsert answer_record，不改 paper 状态） | 40401/42202 |
| analytics/services.py | `overview(user_id) -> dict` / `export_csv(user_id, month) -> str` | 看板聚合 / CSV BOM 字符串 | 40001（month 格式） |

## 5. 错误处理

| 失败分支 | HTTP/业务码 | 日志级别与内容 | 用户看到什么 |
| --- | --- | --- | --- |
| Serializer 格式/必填错误 | 400 / 40001 | WARN（rid, uid, path，不记密码） | `message="参数校验失败"`，`data.field_errors` |
| 分页参数越界 | 400 / 40002 | WARN | 页码/每页条数非法说明 |
| 未带 token | 401 / 40101 | WARN | 请先登录 |
| token 过期/签名错误 | 401 / 40102 | WARN | 登录已过期，请重新登录或刷新令牌 |
| 账号密码错误 / 禁用 | 401 / 40103 / 40104 | WARN + sys_log(login_failed)（不记密码） | 账号或密码错误 / 账号已被禁用 |
| 角色不足 | 403 / 40301 | WARN | 需要管理员权限 |
| 越权 / 公共内容写入 | 403 / 40302 | WARN（重点，含 uid 与目标 pk） | 无权访问或修改该内容 |
| 记录不存在 / 路由不存在 | 404 / 40401 / 40402 | WARN | 资源不存在 / 接口不存在 |
| 方法不允许 | 405 / 40501 | WARN | 请求方法不支持 |
| 用户名已存在 | 409 / 40901 | WARN | 用户名已存在 |
| 课表冲突 | 409 / 40902 | WARN（含冲突课程名） | 具体冲突课程与时段 |
| 阶段重复 / 重复打卡 | 409 / 40903 / 40904 | WARN | 明确冲突说明 |
| 文件过大 / 类型不允许 | 413 / 41301、415 / 41501 | WARN | 大小或扩展名限制说明 |
| 阶段归档 / 重复交卷 / 空白卷 | 422 / 42201、42202、42203 | WARN | 对应业务规则提示 |
| 登录超限 | 429 / 42901 | WARN | 10 分钟后再试 |
| DB 约束/操作异常 | 500 / 50001（OperationalError 为 503/50301） | ERROR（exc_info 完整堆栈 + rid） | 数据冲突或服务暂不可用（不暴露 SQL/堆栈给前端） |
| 未捕获异常 | 500 / 50002 | ERROR（logger.exception 完整堆栈 + rid） | 系统开小差了，请稍后重试 |

## 6. 配置项

| 变量名 | 默认值 | 缺失时行为 | 写进 .env.example |
| --- | --- | --- | --- |
| DJANGO_SECRET_KEY / DJANGO_DEBUG / DJANGO_ALLOWED_HOSTS | 沿用现有 | 沿用现有 | 已有 |
| DB_NAME / DB_USER / DB_PASSWORD / DB_HOST / DB_PORT | 沿用现有（studybuddy/root/...） | 沿用现有 | 已有 |
| SIMPLE_JWT ACCESS/REFRESH | 2h / 7d | 常量写死 settings（无需环境变量） | 无需 |
| AI_ENABLED / AI_BASE_URL / AI_API_KEY / AI_MODEL / AI_TIMEOUT / AI_DAILY_QUOTA | False / 空 / 30s / 30 | 缺省关闭，仅预留配置供二期 | 是（注释标注二期） |

## 7. 数据迁移与兼容

- 执行顺序：`manage.py makemigrations users stages courses tasks vocab exams common ai`（`users` 迁移不依赖 `auth` 的表，仅 `AUTH_USER_MODEL` 切换由 Django 处理 contenttypes 等内建依赖）→ `manage.py migrate` → `manage.py seed_base`。
- 旧库已存在 `django_migrations`、`auth_user*`、`core_task`：`core` 模型未改，不产生新迁移；`auth` 自带表与 `django.contrib.admin` 默认 LogEntry（外键指向新 `settings.AUTH_USER_MODEL`，admin 迁移检查若指向旧表不受影响，因为 admin log 在库中已有 `user_id` 列且 Django 官方支持自定义 User 后直接迁移指向新表）。实测验证 migrate 全部通过；旧 `auth_user` 数据保留。
- 旧客户端兼容：`/api/health/`（尾斜杠）与 `/api/tasks/` 原样保留且允许匿名访问（`core/views.py` 加 `AllowAny`），原 `core` 测试继续通过；新前端调 `/api/v1/` 与 `/api/health`。
- 回滚：代码回滚到 `main` 即可恢复旧行为；新增 24 张表不影响旧表读写，如需回退数据库结构可逆序执行 `migrate <app> zero`（本次未上线前无需执行，且绝不触碰旧 `auth_user` 表）。

## 8. 回滚方案

1. 代码层：本地分支未推送前直接 `git checkout -- backend` 或回滚提交；线上部署若异常切回旧版本进程并重启。
2. 接口层：新接口全部位于 `/api/v1/`，旧接口在 `/api/` 不受影响，关闭新前端入口即可隔离影响。
3. 数据层：新建 24 表可独立回滚（`python manage.py migrate users zero` 等按反向依赖序），生产环境优先保留表不回滚数据，采用 forward-fix。

## 9. 单测计划

测试运行使用 MySQL `test_studybuddy` 独立测试库（Django 自动建/销）。所有测试不 mock 被测 Service/ORM，仅在必要时 mock 外部调用或人为触发异常验证回滚。

| 测试文件 | 覆盖流程 | 主要用例（对应九类矩阵） |
| --- | --- | --- |
| `apps/common/tests.py` | 信封、状态码、Request-ID、上传校验、分页、未登录/路由 404/405 | 正常路径、边界（分页 0/101/负页码、20MB 临界、扩展名大小写）、类型错误、异常兜底（50001/50002）、40101/40102/40301、敏感信息不入响应与日志 |
| `apps/users/tests.py` | 注册、登录、刷新、me 更新、禁用、限流 | 正常、密码过短/超长边界、缺字段 None、错误密码 40103、禁用 40104、连续 10 次失败 42901、并发/重复注册 40901、bcrypt 哈希不以明文存储、响应不含 password_hash |
| `apps/stages/tests.py` | 阶段 CRUD/切换/归档/目标/打卡连续天数 | 正常（首阶段自动当前）、重复年级学期 40903、归档写入 42201、越权 activate/goal 40302、重复打卡 40904 且仅 1 行、跨天连续天数计算（注入 checkin_date 构造，不 sleep） |
| `apps/courses/tests.py` | 课程归属、课表冲突、资料上传/公共区/删除 | 40902 边界（首尾相接不冲突、周次相交才冲突、不同周次不冲突）、weekday 1/7 与 0/8 边界、.exe 41501、超限 41301、公共资料只读 40302、课程归属他人 40302、目录穿越文件名安全化 |
| `apps/tasks/tests.py` | 任务 CRUD/打勾、专注开始/暂停/结束/历史 | 正常流转、空标题/非法 priority 40001、due_date 空值、他人任务 40302、归档阶段写 42201、重复 toggle 幂等切换、duration_min 边界（0、暂停扣减、负数夹紧）、阶段切换隔离 |
| `apps/vocab/tests.py` | 词书/单词、复习队列、掌握度、生词本 | 公共/自建可见性、下架公共词书不可见但 user_word 保留、生词本字段完整、review_count/correct_count 累计、review_log 条数、非法 mastery 40001、公共词书改删 40302 |
| `apps/exams/tests.py` | 题库 CRUD、组卷、草稿、交卷事务、错题本 | 正常判分（单选/多选乱序/判断/填空大小写）、总分=100 分摊、draft 不含答案、空白卷 42203、重复交卷 42202、模拟 WrongBook 保存抛错后整体回滚（answer_record=0 且 paper=draft，50001）、越权看卷 40302、公共题库删改 40302 |
| `apps/analytics/tests.py` | overview、CSV、health、AI 接口未开放 | 阶段隔离聚合、无当前阶段返回零值、month 格式非法 40001、CSV BOM 与中文、磁盘指标、AI/search 路径 404、SQL 注入关键词在过滤参数下安全返回空 |

时间相关测试一律通过直接构造/更新 `created_at`、`checkin_date`、`start_time` 字段注入时间，不使用 `time.sleep`。
