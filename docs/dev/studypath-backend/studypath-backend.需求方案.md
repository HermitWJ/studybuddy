# studypath-backend · 开发方案

> 状态：已确认　|　创建：2026-12-27　|　确认人：用户　|　确认时间：2026-12-27

## 1. 需求与目标

### 1.1 一句话目标

让学生能够在学程 StudyPath 平台完成一期 P0 闭环：注册登录 → 创建/切换阶段与目标打卡 → 录入课表与上传/预览课件 → 管理任务与专注计时 → 背词与刷题判分/错题本 → 查看看板与导出 CSV 报告，且管理员可通过 Django Admin 上架公共内容供学生端只读使用。

### 1.2 场景与动机

| 用户/角色 | 场景 | 现在的做法（痛点） | 解决后 |
| --- | --- | --- | --- |
| 学生（student） | 日常课程学习与自主规划自评 | 工具割裂，无后端持久化与阶段隔离 | 一套 `/api/v1` 接口按 user_id + stage_id 隔离支撑全部一期页面 |
| 管理员（admin） | 维护公共词书、题库、公共资料 | 暂无公共内容入口 | 种子账号 + Django Admin 上传、上下架并写 sys_log，学生端按学段只读可见 |
| 前端工程师 | 对接后端接口、处理异常与联调 | 仅有示例 CRUD，无统一契约 | 获得统一信封、29 业务码、JWT 刷新与完整接口/联调文档 |

### 1.3 验收标准

| # | 场景 | 输入/操作 | 期望结果 |
| --- | --- | --- | --- |
| 1 | 注册/登录/刷新 | 注册新用户、重复注册、错误密码登录、正确登录、刷新 token | 首次 201 且自动建 user_setting；重复 409/40901；错密 401/40103；登录 200 返回 token/refresh/user；刷新 200 返回新 token |
| 2 | 三层校验与越权 | 无 token 访问、学生访问他人任务/试卷/阶段、学生删公共词书/题库/资料 | 无 token 401/40101（过期/无效 401/40102）；越权 403/40302；公共内容修改/删除 403/40302；不存在 404/40401 |
| 3 | 阶段隔离与归档 | 建「大一上」加 2 任务 → 新建「大二上」切换 → 切回 → 重复建 → 归档后写入 | 切换后任务/看板按新阶段隔离，切回完整恢复；重复年级+学期 409/40903；归档阶段写入 422/42201 |
| 4 | 目标与打卡 | 设阶段目标、今日打卡两次、查连续天数 | 目标 upsert 成功；首次打卡 201 含分钟快照；第二次 409/40904；连续天数按 checkin_date 连续计算 |
| 5 | 课程与课表冲突 | 录入课程与周一 08:00-09:40（1-16 周）课表，再录周一 08:30-10:00（1-16 周） | 后者 409/40902，message 含冲突课程名「高等数学」，库中无新记录；不同周次/不重叠时段正常写入 |
| 6 | 资料上传与公共资料可见 | 上传 .exe、25MB 文件、3MB PDF；删本人资料/删公共资料 | .exe → 415/41501；25MB → 413/41301；PDF → 201 且 URL 可访问；删公共资料 403/40302 |
| 7 | 任务与专注计时 | 新建任务、修改、打勾、开始专注、暂停/结束（扣暂停时长）、查历史 | 列表仅当前用户当前阶段；toggle 写 completed_at；finish 计算有效时长（不含暂停）并落 status=finished |
| 8 | 词汇学习 | 查公共词书、取复习队列、提交掌握度、查生词本 | 公共词书为 owner_id IS NULL & status=1 & 同学段；复习队列按 不认识→模糊→未学 排序；生词本只含 unknown/fuzzy；review_log 追加写 |
| 9 | 组卷判分与错题本 | 手动/随机组卷、取卷（不含答案）、交卷、重复交卷、空白卷、并发交卷 | 组卷总分=100；draft 详情不泄露 answer；客观题判分、错题入 wrong_book（首次 wrong_count=1）同事务；重复交卷 422/42202；空白卷 422/42203 |
| 10 | 看板与 CSV 导出 | 有专注与完成任务后查 overview、导出当月 CSV | 数值与明细表一致且限定当前阶段；CSV 带 UTF-8 BOM、Excel 中文不乱码 |
| 11 | 公共内容上下架（Q-09） | Admin 建草稿词书(status=0) → 上架(1) → 学生查看 → 下架(2) | status=0/2 学生公共区不可见，status=1 同学段可见且只读，上下架写 sys_log，已产生 user_word 保留 |
| 12 | 信封与日志链路 | 任一 4xx/5xx 请求 | 响应头带 X-Request-Id、响应体带同值 request_id、code/message/timestamp；4xx WARN、5xx ERROR 且不含密码/token |
| 13 | 一期外接口边界 | 请求 `/api/v1/ai/explain`、`/api/v1/search`、`/api/v1/reports/print` | 不暴露业务路由，返回 404（HTTP 404，信封 40402 或 Django 404 归一化） |

## 2. 范围

### 2.1 本次要做

- [x] 按域拆 app：`backend/apps/{common,users,stages,courses,tasks,vocab,exams,ai,analytics}`，24 张业务表（含 `sys_log`、`ai_call_log`）全部建 Model、唯一约束与命名索引并生成迁移。
- [x] `common` 公共能力：29 业务码、统一信封 `ok/envelope`、异常类与全局 handler、RequestIdMiddleware + JSON 行日志、`IsAdminRole`/`get_owned_object`/`check_stage_writable`、统一分页、上传白名单/大小/UUID 命名、`SysLog` 审计、文件公共可见性工具。
- [x] JWT 认证与 bcrypt：`SimpleJWT`（access 2h / refresh 7d）、`bcrypt` 哈希、登录失败按 IP 10 分钟限流（42901）、`/auth/refresh`。
- [x] 一期 P0 接口：认证与用户名片/设置、阶段（增/列表/切换/归档/目标）、打卡（打卡/日历与连续天数）、课程 CRUD、课表增/列表/删（冲突检测）、资料上传/列表/预览地址/删除（公共资料区）、任务 CRUD/打勾、专注开始/暂停/结束/放弃/历史、词书（公共+自建增删改/查）与词书内单词添加、复习队列/掌握度/生词本、题库增删改查（公共+自建）/组卷/试卷列表/详情/暂存草稿/交卷判分/错题本（含掌握标记与错题重组成卷）、看板 overview、CSV 导出、`/api/health`。
- [x] `seed_base` 管理命令（幂等）：admin/student 账号、2 本内置公共词书、示例公共题库与公共资料。
- [x] Django Admin 注册 24 表，词书/题目/资料提供「上架/下架」action（置 status 并写 SysLog），公共内容默认 `owner_id=NULL, created_by=管理员`。
- [x] 完整单元测试（九类矩阵）、SOP 审计、给前端的《接口与联调文档》、《遗留脚手架与历史表处置评估文档》。

### 2.2 明确不做（非目标）

- 不暴露二期接口：AI 三项（`/ai/*`）、全局搜索（`/search`）、报告打印页接口（`/reports/print`）、Excel 导入、课件批注（`resource_note`）、子任务接口、拼写游戏、连续打卡提醒/浏览器推送、继承上学期模板。
- 不做三期功能：自研管理后台 API（`/admin/contents`）、网课收藏接口（`video_record`）、用户管理/禁用 API、备份脚本。
- 不做前端页面开发（只写后端与交付给前端的接口联调文档，不改 `frontend/` 代码）。
- 不接第三方词库/题库 API，不接 Redis，不接对象存储，不引入 LibreOffice 转码。
- 不物理删除遗留 `auth_user` 系列表与 `core_task` 表，不删除 `core` app 及其路由（留评估文档供后期确认）。

### 2.3 待定事项

| 事项 | 影响 | 谁决定 | 最晚决定时间 |
| --- | --- | --- | --- |
| `core` 示例 CRUD、`/api/health/` 与遗留表清理 | 仅影响旧脚手架示例页，不影响新 `/api/v1` | 用户（详见 `docs/api/学程StudyPath_遗留脚手架评估.md`） | 前端正式切换新接口后 |

## 2.4 交付物索引

- 前端接口与联调文档：`docs/api/接口与联调文档.md`
- 遗留脚手架与历史表处置评估：`docs/api/学程StudyPath_遗留脚手架评估.md`
- SOP 四件套：`docs/dev/studypath-backend/`

## 3. 现状与影响面

| 层 | 涉及文件 | 改动方式 | 会不会破坏现有行为 |
| --- | --- | --- | --- |
| 配置 | `backend/config/settings.py` | 修改 | `AUTH_USER_MODEL` 改为 `users.User`；全局 DRF 默认改 JWT + IsAuthenticated；为保旧接口原行为给 `core` 视图显式加 `AllowAny` |
| 路由 | `backend/config/urls.py` | 修改 | 追加 `/api/health` 与 `/api/v1/`；原 `admin/` 与 `api/`（core）保留 |
| 旧脚手架 | `backend/core/views.py` | 修改 | 仅给 `health` 与 `TaskViewSet` 显式加 `permission_classes=[AllowAny]`，请求/响应结构不变，旧前端 `task.js` 不受影响 |
| 依赖 | `backend/requirements.txt` | 修改 | 新增钉版 `djangorestframework-simplejwt==5.5.1`、`bcrypt==4.3.0`（已装入 `.venv`） |
| 业务代码 | `backend/apps/**` | 新增 | 全部新业务隔离在 `apps/`，老路由不变 |
| 数据库 | MySQL `studybuddy` | 迁移新增 | 新增 `users` 等 24 张表及索引；旧 `auth_user*`、`core_task` 表保留不动（零数据丢失） |
| 前端 | `frontend/` | 不改 | 由前端后续按联调文档接入 `/api/v1` |

## 4. 接口契约

统一前缀 `/api/v1/`（下表省略前缀），统一信封 `{code, message, data, request_id, timestamp}`，除文件下载外列表类 `data` 为数组（与开发文档示例一致）。详细请求/响应字段与示例在《接口与联调文档》逐项列出。

| 方法 | 路径 | 入参摘要 | 出参 data | 主要业务码 | 权限 |
| --- | --- | --- | --- | --- | --- |
| POST | /auth/register | username, password | token, refresh, user | 40001/40901 | 公开 |
| POST | /auth/login | username, password | token, refresh, user | 40103/40104/42901 | 公开 |
| POST | /auth/refresh | refresh | token, refresh | 40102 | 公开 |
| GET/PUT | /users/me | PUT: nickname/avatar/major/grade 及可选 setting | GET: {user, setting}；PUT: user（或含 setting） | 40001/40101 | 登录 |
| GET/POST | /stages | POST: grade, semester, name, start_date?, end_date? | 数组 / 新建对象 | 40903 | 登录 |
| POST | /stages/{id}/activate | - | 阶段对象 | 40302/40401 | 本人 |
| POST | /stages/{id}/archive | - | 阶段对象 | 40302/40401 | 本人 |
| GET/PUT | /stages/{id}/goal | target_score, weekly_minutes, vocab_goal | 目标对象 | 40302/42201 | 本人 |
| GET/POST | /checkins | POST: stage_id?；GET: month? | POST: 打卡结果+streak；GET: 日期数组+streak | 40904/42201 | 登录 |
| GET/POST | /courses | POST: stage_id, name, teacher?, credit?, color? | 数组 / 课程对象 | 40302/42201 | 登录 |
| GET/PATCH/DELETE | /courses/{id} | PATCH: 可编辑字段 | 课程对象（含课表/资料数） | 40302/42201 | 本人（经 stage） |
| GET/POST | /schedules | POST: course_id, weekday, start_time, end_time, week_start?, week_end?, location? | 数组（联带 course_name/color） / 对象 | 40902/42201 | 本人课程 |
| DELETE | /schedules/{id} | - | null | 40302/42201 | 本人课程 |
| GET/POST | /resources | GET: course_id?, scope?；POST: multipart file, title?, course_id?, category?, edu_level? | 数组（含 url/public） / 资源对象 | 41301/41501/40302 | 登录/本人 |
| PATCH/DELETE | /resources/{id} | PATCH: title/category/course_id | 资源对象 / null | 40302/40401 | 本人（公共 40302） |
| GET/POST | /tasks | GET: status?, course_id?, due_date?；POST: title, description?, priority?, due_date?, course_id? | 数组 / 任务对象 | 40001/42201 | 本人当前阶段 |
| GET/PATCH/DELETE | /tasks/{id} | PATCH: title/priority/due_date/course_id/description | 任务对象 / null | 40302/42201 | 本人 |
| PATCH | /tasks/{id}/toggle | - | {id, status, completed_at} | 40302/42201 | 本人 |
| GET/POST | /focus-sessions | POST: task_id?；GET history 参数见下 | POST: 专注对象 | 40401/40302/40001 | 登录 |
| PATCH | /focus-sessions/{id}/finish | paused_min?, duration_min?, abandon? | 专注对象 | 40001/40302/42201 | 本人 |
| PATCH | /focus-sessions/{id}/pause | action: pause/resume | 专注对象 | 40001/40302 | 本人 |
| GET | /focus-sessions/history | date? / stage_id?（默认当前阶段） | 专注对象数组 | 40101 | 本人 |
| GET/POST | /word-books | POST: title, description?, edu_level? | 数组（含 public/word_count） / 词书对象 | 40001 | 登录 |
| PATCH/DELETE | /word-books/{id} | PATCH: title/description | 词书对象 / null | 40302/40401 | 本人自建（公共 40302） |
| GET/POST | /word-books/{id}/words | POST: spelling, meaning, phonetic?, example?（或 items 数组批量） | 单词数组 | 40302 | 读：可见；写：本人自建 |
| GET | /words | book_id, limit? | 单词数组（复习队列） | 40001/40401 | 可见词书 |
| POST | /words/{id}/review | mastery, correct?, mode? | user_word 摘要 | 40001/40401 | 登录 |
| GET | /words/wrong-book | book_id? | 生词数组（含 spelling/meaning） | - | 本人 |
| GET/POST | /questions | GET: course_id?, chapter?, difficulty?, qtype?, scope?；POST: qtype/stem/answer/options? 等 | 数组 / 题目对象 | 40001/40302 | 登录 |
| PATCH/DELETE | /questions/{id} | PATCH: 可编辑字段 | 题目对象 / null | 40302/40401 | 本人自建（公共 40302） |
| GET/POST | /papers | GET: status?；POST: title, question_ids? 或 course_id/qtype/chapter/count，或 source=wrong | 数组 / 组卷结果 | 42203/40001 | 本人当前阶段 |
| GET | /papers/{id} | - | 试卷+题目（draft 不含答案；submitted 含答案/解析/我的作答） | 40302/40401 | 本人 |
| PUT | /papers/{id}/draft | answers: {"qid": "..."} | {answered_count, unanswered_count} | 42202/42203 | 本人（未交卷） |
| POST | /papers/{id}/submit | answers: {"qid": "..."} | {paper_id, score, total_score, correct_rate, wrong_count, ...} | 42202/42203/50001 | 本人 |
| GET | /wrong-book | is_mastered?（默认 0） | 错题数组（含题干/选项/错次） | - | 本人 |
| POST | /wrong-book/{question_id}/toggle-mastered | - | {question_id, is_mastered} | 40401 | 本人 |
| GET | /analytics/overview | - | 今日概览/周专注/按日分布/目标与打卡状态（无当前阶段返回全零且 stage_id=null） | 40101 | 本人 |
| GET | /reports/export | month=YYYY-MM, format=csv | 文件附件（UTF-8 BOM CSV，非信封） | 40001 | 本人 |
| GET | /api/health | - | {code:0, data:{db, media_writable, disk_usage}} | 503/50301 | 公开 |

## 5. 数据模型变更

新建 24 张表（全部 `InnoDB` / `utf8mb4`，PK `id` BigAutoField）：

| App | 表（db_table） | 关键字段与约束（除自增 id 外） | 历史数据处理 |
| --- | --- | --- | --- |
| users | users | username(uk_username 唯一), password(db_column=password_hash, bcrypt), nickname, avatar, major, grade, role(student/admin), edu_level(college/high/middle), is_active, created_at, updated_at；idx_role | 新表，旧 auth_user 保留不动 |
| users | user_setting | user_id(unique uk_user), weekly_goal_min=600, remind_time?, notify_enabled, created_at, updated_at | 新表，注册事务内自动创建 |
| stages | stage | user_id, grade, semester, edu_level, name, start_date?, end_date?, status(active/archived), is_current；uk(user_id,grade,semester)；idx_user_current | 新表 |
| stages | goal | stage_id(unique uk_stage), target_score, weekly_minutes, vocab_goal, created_at, updated_at | 新表 |
| stages | check_in | user_id, stage_id, checkin_date, minutes_snapshot, created_at；uk(user_id,checkin_date)；idx_user_stage | 新表 |
| courses | course | stage_id, name, teacher, credit(3,1), color, progress, created_at, updated_at；idx_stage、idx_stage_name | 新表 |
| courses | schedule_item | course_id, weekday(1-7), start_time, end_time, week_start, week_end, weeks, location, created_at；idx_course_week、idx_course_weekrange | 新表 |
| courses | resource | course_id?, owner_id?, created_by?, title, file_type, file_path, file_size, category, edu_level, status(0/1/2), created_at, updated_at；3 个索引 | 新表 |
| courses | resource_note | resource_id, page_no, content, is_key, created_at；idx_res_page（一期建表） | 新表 |
| courses | video_record | user_id, stage_id, course_id?, title, url, platform, progress, remark?, duration_min?, cover_url?, created_at, updated_at（一期建表） | 新表 |
| vocab | word_book | owner_id?, created_by?, title, description, source(builtin/public/custom), edu_level, status, created_at, updated_at；idx_owner_status、idx_created_by | 新表 |
| vocab | word | book_id, spelling, phonetic, meaning, example?, created_at；idx_book、idx_book_spelling | 新表 |
| vocab | user_word | user_id, word_id, mastery, review_count, correct_count, next_review_at?, last_review_at?, created_at, updated_at；uk(user_id,word_id) 等 2 个索引 | 新表 |
| vocab | review_log | user_word_id, user_id, result, mode, reviewed_at（追加写） | 新表 |
| tasks | task | user_id, stage_id, course_id?, title, description?, priority, due_date?, status, completed_at?, created_at, updated_at；3 个组合索引 | 新表 |
| tasks | subtask | task_id, title, is_done, sort_no, created_at；idx_task（一期建表） | 新表 |
| tasks | focus_session | user_id, stage_id, task_id?, start_time, end_time?, duration_min, status, created_at；3 个索引 | 新表 |
| exams | question | owner_id?, created_by?, course_id?, chapter, qtype, stem, options(JSON)?, answer, analysis?, difficulty, edu_level, status, created_at, updated_at；3 个索引 | 新表 |
| exams | paper | user_id, stage_id, title, total_score, score?, status(draft/submitted), submitted_at?, created_at, updated_at；idx_user_stage_status、idx_user_created | 新表 |
| exams | paper_question | paper_id, question_id, score, sort_no；uk(paper_id,question_id)；idx_paper_no | 新表 |
| exams | answer_record | paper_id, question_id, user_id, user_answer?, is_correct?, score_got, answered_at, ai_score?, ai_feedback?；uk(paper_id,question_id)；idx(user_id,answered_at) 命名 idx_user_created（修正原文档引用不存在 created_at 列的笔误） | 新表 |
| exams | wrong_book | user_id, question_id, wrong_count, last_wrong_at, is_mastered, created_at, updated_at；uk(user_id,question_id)；idx_user_count | 新表 |
| common | sys_log | user_id?, action, target_type, target_id?, ip, request_id, detail(JSON)?, created_at；3 个索引 | 新表 |
| ai | ai_call_log | user_id, stage_id?, biz_type, model, prompt_tokens, completion_tokens, latency_ms, status, error_code?, request_id, created_at；3 个索引（一期仅建表） | 新表 |

说明：跨表引用字段统一用 `BigIntegerField`（不建物理 FK 约束，与代码开发文档模型一致）；关联对象在 Service 层用批量查询组装，不使用 `select_related('word')` / `word__...` 等依赖 FK 语法的写法（修正文档示例中的崩溃隐患）。

## 6. 关键取舍

### 6.1 采用方案

按代码开发文档的 24 表结构（BigIntegerField 弱关联）与 `/api/v1/` 契约实现，并修正示例代码中会导致运行错误或数据不一致的细节；一期只暴露一期接口，AI 只建表。

### 6.2 备选方案与放弃理由

| 备选 | 优点 | 缺点 | 为什么不用 |
| --- | --- | --- | --- |
| 改用 Django ForeignKey 外键关联 | ORM join / select_related 方便 | 与需求 4.5 物理 DDL 列定义、索引及架构锁定边界不一致；Admin 上传顺序耦合重 | 锁定边界明确不改 24 表结构，用批量查询组装即可避免 N+1 |
| 删除 core 并重建干净库 | 数据库整洁 | 直接破坏现有前端首页健康检查和 `core` 测试；用户未拍板清理 | 用户要求「后期确认，写评估文档」，保留旧代码与旧表最稳妥 |
| 一期顺手实现 AI 三项 | 二期省事 | 用户明确选「仅一期 P0 闭环」，且 AI 依赖密钥，会扩大测试与验收面 | 遵守用户拍板的期次边界，仅建 `ai_call_log` 表与预留字段 |

### 6.3 依赖与前置条件

- 新增后端依赖（已安装并钉版）：`djangorestframework-simplejwt==5.5.1`、`bcrypt==4.3.0`（传递依赖 `pyjwt`）。
- 本机 MySQL 8.4（库 `studybuddy`）可连通，`root` 具备建测试库权限。
- `backend/.env` 已有数据库配置，无需改动（`.env.example` 补充 JWT/AI 注释模板）。

## 7. 风险与应对

| 风险 | 触发条件 | 影响 | 应对 |
| --- | --- | --- | --- |
| `AUTH_USER_MODEL` 切换导致迁移冲突 | 旧库已有 `auth` 迁移记录 | migrate 报错 | 新 `users` app 迁移只建自己的表（无对 auth_user 依赖），实测迁移；旧 `auth_user` 表保留 |
| Django Admin 自定义 User 登录失败 | AbstractBaseUser 缺 is_staff/has_perm | 管理员进不了 Admin 上架公共内容 | 在 `User` 上实现 `is_staff` 属性（role==admin）与 `has_perm`/`has_module_perms`/`is_superuser`，不额外加表 |
| POST 路由末尾带 `/` 触发 301 导致 body 丢失 | APPEND_SLASH 默认行为 | 前端请求失败 | v1 路由严格按文档不带尾斜杠注册，并在联调文档显著标注 |
| 大文件上传被中间件提前截断 | Django DATA_UPLOAD_MAX_MEMORY_SIZE | 返回非预期 400 | 调整 `DATA_UPLOAD_MAX_MEMORY_SIZE` / `FILE_UPLOAD_MAX_MEMORY_SIZE` 适配 20MB 文件上传校验，确保 41301 由业务校验抛出 |
| 列表数据量大 | 无分页全量返回 | 响应慢 | 高频列表支持可选分页参数或合理上限并在文档说明 |

## 8. 验证方式

1. `cd backend && ./.venv/Scripts/python.exe manage.py makemigrations` / `migrate`：24 张新表全部落库，`SHOW TABLES` 核对。
2. `./.venv/Scripts/python.exe manage.py seed_base`（连跑两次验证幂等）。
3. `./.venv/Scripts/python.exe manage.py test`：一期各 app 单测 + 原 `core` 测试全部通过。
4. 启动服务用 curl 实测 AC-01~AC-15（一期项）可复现请求。
5. `python skills/spec-dev-sop/scripts/sop.py audit --diff` 无 blocker。

## 9. 工作量拆分

| # | 任务 | 预估 | 依赖 |
| --- | --- | --- | --- |
| 1 | apps 骨架、models、common 层、settings/urls、迁移 | 已完成设计，编码 1 批 | - |
| 2 | users / stages / courses 业务 | 1 批 | 1 |
| 3 | tasks / vocab / exams / analytics / seed_base / Admin | 1 批 | 1、2 |
| 4 | 九类单测、迁移实测、审计、联调文档 | 1 批 | 2、3 |

## 10. 跳过记录

- 2026-12-27 跳过「需求方案独立确认」与「开发文档独立确认」两道串行门禁（合并为一次性连续推进）。
  - 用户原话（门禁方式提问的回答）：`已完成了`；并在范围确认中明确选 `仅一期 P0 闭环`、老接口与历史表选 `后期确认，写出一个评估文档` / `不确定`。
  - 跳过原因：上游《需求规格说明书 V1.1》与《代码开发文档 V1.0》已定稿到代码级，用户确认按方案直接完成后端开发。
  - 风险：若存在文档未覆盖的隐性口味，可能需要在编码后微调；已通过把关键契约（响应结构、分页、补充接口）完整写入《开发文档》与《接口与联调文档》降低风险。
