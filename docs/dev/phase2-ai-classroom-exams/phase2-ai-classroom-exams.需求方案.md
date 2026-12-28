# phase2-ai-classroom-exams · 开发方案

> 状态：已确认　|　创建：2026-12-28　|　确认人：用户　|　确认时间：2026-12-28

<!-- 门禁：本状态改为「状态：已确认」后才允许进入开发文档编写与编码阶段。 -->

## 0. 批次说明

本需求整体分两批小步快跑（2026-12-28 用户确认「分两批小步快跑（推荐）」）：

- **第一批（本文档交付范围）**：二期 AI 接入底座（参考《学程StudyPath_AI接入方案.html》V1.1，BYOK + 服务端白名单 + Fernet 加密 + Django 代理 + SSE 流式）+ 新用户默认 DeepSeek 配置引导 + 课件 AI 讲解 / 知识点总结 + 题目多轮 AI 答疑与主观题 AI 评阅 + 词书两项升级（生词本生成我的词书、公共词书全学段可用及管理员批量上传）。
- **第二批（后续单独立项方案，本次不做）**：课表 `.xls` 导入（等用户提供真实 `.xls` 样例后定制解析）；PPT 转图片在线展示 + 批注（打字笔记 + 荧光标注）+ **批注导出到带批注的 PDF 供学生查阅**；自建多本错题本与手动归档错题；AI 根据课表 / 课件 / 提示词自动生题库（届时放宽 HTML 方案 0.4 节“AI 自动出题不做”的排除项）。

## 1. 需求与目标

### 1.1 一句话目标

让学生无需平台代付 Key，即可通过内置向导接入免费额度或自备 API Key 的 AI 助手，在课件页获得讲解/知识点总结、在题目页获得多轮答疑与主观题评阅；同时让学生能一键把生词本转成词书、让管理员上传的公共词书对所有学段用户立即可见可用。

### 1.2 场景与动机

| 用户/角色 | 场景 | 现在的做法（痛点） | 解决后 |
| --- | --- | --- | --- |
| 新注册用户 | 想用 AI 学习，不想研究复杂配置 | 后端无 AI 路由，点啥都没反应（40402），无配置入口 | 注册自动建好默认 DeepSeek 配置行；界面有 AI 状态入口与免费领 Key 指引，填 Key 测试通过即能用 |
| 学生 | 看课件想听讲解、要知识点总结 | PDF 只能浏览器原生预览，无 AI 入口，无知识点总结 | 资料行/预览处点「AI 讲解 / 知识点总结」，自动提取当前 PDF 页文字流式输出（无文本层可粘贴） |
| 学生 | 做题后对错题追问、简答题想批改 | 错题只能看解析；简答题恒 0 分只能自评，`ai_score/ai_feedback` 永远是空 | 题目卡片/错题本点「问 AI 这道题」多轮追问；简答题点「AI 评阅」出建议分与评语 |
| 学生 | 想把生词本整理成自己的词书集中背 | 生词本只是查询视图，不能另存为词书 | 生词本页一键生成「我的词书」，原词书不动 |
| 管理员 | 上传词书让所有学生都能用 | 只能进 Django Admin 单条加词、默认草稿、上架后还限同学段可见 | 管理员在前端或 Admin 上传公共词书并批量导词，默认上架且**全学段**可见可学 |

### 1.3 验收标准

| # | 场景 | 输入/操作 | 期望结果 |
| --- | --- | --- | --- |
| 1 | 新用户默认配置（不用平台公共池） | 注册新账号并查 `user_ai_config` 与 `GET /api/v1/ai/config` | 库中自动有 1 行默认 `deepseek/deepseek-chat` 配置，`api_key_cipher` 为空（无平台 Key）；接口 `configured=false` 且返回 `free_guide` 免费额度指引 |
| 2 | Key 加密保存与掩码回显 | 向导保存合法 Key（如 `sk-` + 32 位） | 200；库中 `api_key_cipher` 为 Fernet 密文（不含明文），`key_mask` 为 `sk-••••••••后4位`；GET/PUT 响应 JSON 不含明文与密文，库中不落 `base_url` |
| 3 | 白名单与模型校验 | `PUT /ai/config` 传 `provider="openai"` 或 `model` 不在该供应商白名单 | 400 / 40001，`field_errors` 指向对应字段，原配置不被覆盖，响应不含输入的 Key |
| 4 | 默认用户首次点 AI 提醒自行接入 | 注册后未填 Key 直接调 `POST /ai/explain` | 503 / 50302，上游客户端零调用；前端自动弹出接入向导并展示免费领 Key 指引（含 DeepSeek 官方新户赠额、智谱 GLM 免费模型渠道说明） |
| 5 | 测试连接结果回写 | Mock 上游 `test_key` 成功 / 失败（401/402/404/超时） | HTTP 200 信封 + `data.ok` true/false 与对应 `reason`；成功 `verify_status=ok`，失败 `verify_status=failed`；上游 4xx 绝不映射成平台 401（不踢登录） |
| 6 | 课件流式讲解与知识点总结 | 上传含文本 PDF 课件 → 点「AI 讲解」→ 选「解释」或「知识点总结」 | 浏览器自动提取当前页文本（无文本层提示粘贴），SSE 逐字输出 `event: delta` 并以 `event: done` 结束；`ai_call_log` 恰好 1 条 `success` 且 `provider/model` 正确，支持「复制结果」 |
| 7 | 课件不可见 / 越权 | 对他人私有 `resource_id` 调 `/ai/explain` | 404 / 40401（开流前 JSON 信封），不请求上游、不写 `ai_call_log` |
| 8 | 题目多轮答疑 | 对一道可见题连续问两轮 | 服务端按 `question_id` 查库拼装题干/答案，前端不能传 `system`；SSE 流式回复；`messages` 最多 6 条、总长 ≤ 4000 字，历史不落库 |
| 9 | 主观题 AI 评阅 | 简答题作答并交卷 → 点「AI 评阅」 | 200 返回 `ai_score`（裁剪在 `[0, max_score]`）与 `ai_feedback`；`answer_record.ai_score/ai_feedback` 更新，`score_got` 与试卷总分不变；前端展示建议分卡片；未交卷/空作答返回 40001 |
| 10 | 平台日限额 | 当日已有 `AI_DAILY_QUOTA`（默认 30）条 success 日志 | 第 31 次调用 429 / 42902，新增 1 条 `limited` 日志，上游不被调用；失败/超时不扣次数 |
| 11 | 三/四家供应商切换 | 向导分别选 DeepSeek / 千问 / 豆包 / 智谱免费模型，填对应格式 Key 保存 | 同一用户始终只有 1 行 `user_ai_config`；切换后 `verify_status` 归 `untested`；豆包 UUID 形态 Key 可通过，千问/DeepSeek 非 `sk-` 开头被拒；成功调用 `ai_call_log.provider` 与实际一致 |
| 12 | 停用 / 删除 Key | 向导中停用再调 AI，再删除 | 停用后调 AI 返回 50302「已停用」，启用无需重填 Key；删除后 `user_ai_config` 行删除（或清空 Key 回默认未配置态，见 6.1 约定），历史 `ai_call_log` 保留 |
| 13 | 生词本生成我的词书 | 用户有 5 个 `unknown/fuzzy` 单词，点「生成我的词书」填书名 | 201 新建本人 `custom` 词书，自动复制这 5 个单词（拼写/释义/音标/例句）；原词书与 `UserWord` 不变；生词为空时 40001；前端生成后切到「我的词书」并可见 |
| 14 | 公共词书全学段可见可用 | 管理员上传公共词书（含批量词表）→ 学段为 `high` 和 `college` 的用户分别拉列表、看词、复习 | 管理员上传后默认 `status=1` 上架，所有学段用户 `scope=all/public` 都能看到，`book_words`/`review_queue`/`review_word` 均不再受 `edu_level` 限制；普通用户不能改删（40302） |
| 15 | 权限与安全 | 普通用户调管理员公共词书上传接口；`UserAiConfig` 是否注册到 Django Admin | 普通用户调管理员接口 40301；`UserAiConfig` 未注册到 Admin；日志/响应不含明文 Key 与完整 prompt |

## 2. 范围

### 2.1 本次要做（第一批）

- [ ] 后端 AI 底座：按 HTML 方案落地 `apps/ai` 的 `exceptions.py / crypto.py / client.py / prompts.py / quota.py / services.py / serializers.py / views.py / urls.py`（适配本项目路径、异常、信封与 `SysLog.record` 约定）。
- [ ] 供应商白名单 `AI_PROVIDERS`：保留 HTML 的 **DeepSeek / 通义千问 / 豆包** 三家，**新增第 4 家「智谱（GLM 免费模型）」**（正规长期免费模型 `glm-4-flash`，Key 仍需用户到智谱控制台免费注册领取，平台不存公共 Key）。默认供应商仍为 `deepseek`。
- [ ] 新用户默认 DeepSeek 配置行：`users/services.py` 注册事务内创建空 Key 的默认 `UserAiConfig`；存量已注册但无配置行的用户在首次 `GET /ai/config` 时懒创建同默认行（保证所有人体验一致）。无平台公共 Key 池。
- [ ] 配置接口 5 个（GET/PUT/PATCH/DELETE `/ai/config`、`POST /ai/config/test`）+ 业务接口 3 个（SSE `/ai/explain`、SSE `/ai/qa`、JSON `/ai/essay-grade`）；`explain` 的 `mode` 在 HTML 的 `explain / translate / summary` 之外扩展 **`knowledge`（知识点总结）**，不新增第 9 个 URL。
- [ ] `ai_call_log.biz_type` 枚举增加 `summary` 或沿用 `explain`：统一 `knowledge`/`summary` 模式仍记 `biz_type="explain"`（保持原表 `max_length=16` 与 HTML 口径，用 `prompts` 模板区分知识点总结），**不改 `biz_type` 枚举、只给 `ai_call_log` 加 `provider` 列**（严格贴合 HTML 迁移口径）。
- [ ] 前端 AI 全套：`api/ai.js`、`api/aiStream.js`（fetch + ReadableStream 解 SSE）、`stores/ai.js`、`components/ai/AiSetupWizard.vue`（四步向导，第 2 步展示「免费额度渠道指引」）、`AiExplainPanel.vue`（讲解/翻译/总结要点/知识点总结 + 复制结果）、`AiQaPanel.vue`（多轮对话抽屉）；`App.vue` 挂全局向导与状态芯片；`Profile.vue` 加 AI 助手设置入口；`Classroom.vue` 接课件讲解/知识点总结（前端引入 `pdfjs-dist` 仅提取当前 PDF 页文本）；`Paper.vue` 与 `Exams.vue`（错题本）接「问 AI 这道题」与简答题「AI 评阅」、展示 `ai_score/ai_feedback`。
- [ ] 前端 `api/request.js` **增量小改不覆盖**：保留现有 `api / mediaUrl / notify / warn / confirmAction / uploadData / signOut` 导出与 token 自动续期逻辑；仅给 `api` 方法补可选 `config` 参数（支持单独 `timeout` 和 `silentCodes` 让 `50302` 交给 AI 面板内联提示/弹向导，不重复弹全局 Toast）。
- [ ] 配置与依赖：`requirements.txt` 钉版本加 `httpx`、`cryptography`（管理员词表解析用 `openpyxl`）；`settings.py` 移除旧 `AI_API_KEY / AI_BASE_URL / AI_MODEL / AI_TIMEOUT` 预留项，新增 `AI_PROVIDERS` 等配置，`AI_ENABLED` 默认 `True`；`.env.example` 与本地 `.env` 同步 `AI_ENABLED=True`（本地真实 `.env` 不入库提交）。
- [ ] 词书升级：`POST /api/v1/word-books` 支持 `from_wrong_book` + 可选 `source_book_id`；`Vocabulary.vue` 生词本 Tab 加「生成我的词书」入口；公共词书可见性与学习校验去掉 `edu_level` 限制；新增管理员上传公共词书接口（multipart `.xlsx`/`.csv` 词表 + 标题/简介，默认 `owner_id=NULL, source="public", status=1` 上架，批量写入单词）并在前端「词海拾贝」页给管理员显示「上传公共词书」按钮；Django Admin `WordBookAdmin` 同样支持批量词表导入且新建默认上架。
- [ ] 更新旧测试中「`/api/v1/ai/explain` 返回 40402」的过时断言（`backend/apps/analytics/tests.py:85` 附近）为二期正确预期。

### 2.2 明确不做（非目标）

- 不做平台公共 Key 池、不在 `.env` 放共享模型 Key 分发给所有用户（用户明确否决）。
- 不做课表 `.xls` 导入（第二批，等用户提供真实样例）。
- 不做 PPT 图片化在线展示、打字笔记/荧光批注及批注导出 PDF（第二批）。
- 不做自建多本错题本、手动把错题加入指定错题本（第二批）。
- 不做 AI 自动出题 / 按课表与提示词生成题库（第二批）。
- 不让 AI 评阅分改动 `score_got` 或试卷总分；不做 Function Calling、联网搜索、文件整本上传给模型、Markdown/`v-html` 渲染 AI 输出、对话历史落库。
- 不放宽公共资料/公共题目的 `edu_level` 过滤（本次只放宽公共**词书**）。

### 2.3 待定事项

| 事项 | 影响 | 谁决定 | 最晚决定时间 |
| --- | --- | --- | --- |
| 第二批课表真实 `.xls` 样例文件 | 决定 `.xls` 解析映射规则（用户已答应稍后提供） | 用户 | 第一批验收后、第二批开工前 |
| 第二批 PPT 转图片实现细节（纯 Python 讲义卡片图 vs LibreOffice 转换） | 决定是否需要外部软件及版式还原度 | 用户 | 第二批方案阶段 |

## 3. 现状与影响面

| 层 | 涉及文件 | 改动方式（新增/修改/删除） | 会不会破坏现有行为 |
| --- | --- | --- | --- |
| 数据模型 | `backend/apps/ai/models.py` + `migrations/0002_*.py` | 新增 `UserAiConfig` 表；`ai_call_log` 加 `provider`（`varchar(32)` 默认 `'deepseek'`）列 | 不破坏；存量日志行自动填 `deepseek` |
| 接口 | `backend/apps/ai/urls.py`、`backend/config/urls.py` | 新增 8 个 `/api/v1/ai/*` 路由挂在 `api_route_not_found` 兜底之前 | 原 40402 路径变为正式接口（同步改旧测试断言） |
| 接口 | `backend/apps/vocab/urls_book.py`、`views.py`、`serializers.py`、`services.py` | 扩展 `POST /word-books` 可选字段；新增管理员公共词书导入接口 | 旧入参（仅 title/description）行为完全不变；公共词书跨学段可见属预期增强 |
| 业务逻辑 | `backend/apps/users/services.py` | `register` 事务内加默认 `UserAiConfig` 初始化（延迟 import 防循环依赖） | 注册返回结构不变；注册接口无额外外部网络调用（不联网测 Key） |
| 业务逻辑 | `backend/apps/ai/admin.py`、`backend/apps/vocab/admin.py`、`backend/apps/courses/...`（不动） | AI Admin 保持只读且**不注册** `UserAiConfig`；词书 Admin 支持批量导词与默认上架 | 原 Admin 数据不迁移、不删改 |
| 前端 | `frontend/src/api/request.js` | 增量支持 `api.xxx(url, data, config)` 与 `silentCodes`，保留全部现有导出 | 现有调用两参数签名不变，零破坏 |
| 前端页面/组件 | `App.vue`、`Profile.vue`、`Classroom.vue`、`Paper.vue`、`Exams.vue`、`Vocabulary.vue` + 新增 `api/ai*.js`、`stores/ai.js`、`components/ai/*.vue` | 增量插入 AI 按钮/抽屉/状态芯片与词书按钮 | 原有布局/操作保留；答题锁逻辑 `answering` 不动 |
| 配置/部署 | `backend/requirements.txt`、`config/settings.py`、`.env.example`、`.env`（本地不入库）、`frontend/package.json` | 后端加 `httpx / cryptography / openpyxl`（精确版本）；前端加 `pdfjs-dist`；`AI_ENABLED` 默认 True | 需执行 `pip install` / `npm install` 与 `migrate`（或 `bootstrap_migrate`）后生效 |

## 4. 接口契约

约定：全部前缀 `/api/v1`、无尾斜杠、需学程 JWT（`Authorization: Bearer <sp_token>`）；JSON 成功/错误均走 `{code, message, data, request_id, timestamp}` 信封；SSE 开流后 HTTP 固定 200。

| 方法 | 路径 | 入参 | 出参（`data` 字段，SSE 除外） | 错误码（业务码） | 权限 |
| --- | --- | --- | --- | --- | --- |
| GET | `/ai/config` | — | `server_enabled, configured, need_guide, provider, model, is_enabled, key_mask, verify_status, last_verified_at, quota{daily_limit,used_today,remaining}, providers[], free_guide[]` | 40101/40102/40104 | 登录用户本人 |
| PUT | `/ai/config` | `{api_key, provider?="deepseek", model?}` | 同上（`verify_status="untested"`, `is_enabled=true`） | 40001（Key 格式/非白名单 provider 或 model）；401xx | 本人 |
| PATCH | `/ai/config` | `{is_enabled: bool}` | 同上 | 40001；50302（尚未配置 Key） | 本人 |
| DELETE | `/ai/config` | — | `null`（幂等；物理删除该行，下次 GET/调用前不自动补空行，`configured=false`；仅**注册/存量初始化**补默认行） | 401xx | 本人 |
| POST | `/ai/config/test` | `{}` | `{ok, reason, message, latency_ms, verify_status}`（成功失败均 HTTP 200） | 50302（未开启/未配置 Key/已停用） | 本人 |
| SSE | `/ai/explain` | `{resource_id, page_no, mode: "explain"\|"translate"\|"summary"\|"knowledge", source_text(≤4000字)}` | SSE：`delta {text}` → `done {request_id,provider,model,usage,latency_ms}` 或 `error {code,message,reason,request_id}` | 开流前：40001 / 40401 / 42902 / 50302；开流后：`error` 帧（50401 / 50201） | 本人 + 资源按原 `public_or_owner_q` 可见 |
| SSE | `/ai/qa` | `{question_id, messages[{role: "user"\|"assistant", content≤2000}] (1~6条)}` | 同 SSE 帧结构 | 开流前：40001（角色不交替/末条非 user/超 4000 字）/ 40401 / 42902 / 50302 | 本人 + 题目按 `visible_questions_q` 可见 |
| POST | `/ai/essay-grade` | `{paper_id, question_id}` | `{paper_id, question_id, ai_score, ai_feedback, max_score, suggestion_only: true, request_id}` | 40001（未交卷/非简答/空作答）；40401；42902；50201；50302；50401 | 本人试卷（`user_id=request.user.id`） |
| POST | `/word-books`（扩展） | 原 `{title, description?, edu_level?}` 或新增 `{title, description?, from_wrong_book: true, source_book_id?}` | 201 词书 dict（含 `word_count`） | 40001（`from_wrong_book=true` 但生词本为空或超 500 上限截断） | 登录用户本人 |
| POST | `/admin/word-books/import`（新增，路径挂在 `/api/v1/` 下为 `/api/v1/word-books/import-public` 避免与 `<int:pk>` 冲突） | `multipart/form-data`：`file`（`.xlsx` 或 `.csv`）+ `title` + `description?` | 201 公共词书 dict（含 `word_count`、`created`、`skipped`） | 40001（表头/行格式错）；40301（非管理员）；41301（超 20MB）；41501（非 xlsx/csv） | **仅 `role=admin`** |

> 路由冲突注意：词书路由现有 `path("api/v1/word-books/<int:pk>", ...)`，Django `<int:pk>` 只匹配数字，因此 `path("api/v1/word-books/import-public", ...)` 放在同模块且不会被 `<int:pk>` 截胡；同时写单元测试验证 `/word-books/import-public` 不命中 `<int:pk>`。

## 5. 数据模型变更

| 表/模型 | 字段 | 类型 | 可空 | 默认值 | 历史数据处理 |
| --- | --- | --- | --- | --- | --- |
| `user_ai_config`（新表 `UserAiConfig`） | `id` | BIGINT PK | 否 | 自增 | 新表 |
| | `user_id` | BIGINT | 否 | — | 唯一约束 `uk_ai_cfg_user(user_id)`，1 人 1 行 |
| | `provider` | VARCHAR(32) | 否 | `'deepseek'` | 白名单 `deepseek/qwen/doubao/zhipu` |
| | `model` | VARCHAR(64) | 否 | `'deepseek-chat'` | 写入前校验属该 provider 白名单 |
| | `api_key_cipher` | TEXT | 否（空串表示未填 Key） | `''` | 存 Fernet 密文，**默认行存空串**表示「未接入，待用户自行填 Key」 |
| | `key_mask` | VARCHAR(32) | 否 | `''` | 前 3 后 4 掩码，不存完整 Key |
| | `is_enabled` | BOOLEAN | 否 | `True` | 用户级启用开关 |
| | `verify_status` | VARCHAR(16) | 否 | `'untested'` | `untested / ok / failed` |
| | `last_verified_at` | DATETIME(6) | 是 | `NULL` | 最近测试时间 |
| | `created_at` / `updated_at` | DATETIME(6) | 否 | `auto_now_add` / `auto_now` | — |
| `ai_call_log`（`AiCallLog`） | `provider` | VARCHAR(32) | 否 | `'deepseek'` | 迁移自动给存量日志行填 `'deepseek'`，索引保持原 3 个不动 |

## 6. 关键取舍

### 6.1 采用方案

- **默认 DeepSeek 接入（按用户决策「无公共 Key 池则提醒自行接入」）**：调研确认不存在安全合规、无需个人 Key 的公共免费 KEY 池（官方 DeepSeek 新户赠额、智谱 GLM 免费模型、百炼新人额度均要求各用户注册自己的账号领自己的 Key；公共泄露 Key 池违法且随时失效，GitHub Models 已于 2026-07-30 下线）。因此注册时只自动建**默认参数行（DeepSeek）但 `api_key_cipher` 为空**，不配任何平台 Key。`GET /ai/config` 对未填 Key 状态返回 `configured=false, need_guide=true` 及 `free_guide`（列出 DeepSeek 官方新户体验赠额领取入口、智谱 GLM-4-Flash 永久免费模型领取入口）。前端未就绪点 AI 时自动弹向导，向导第 2 步内嵌免费渠道卡片一键跳官方控制台领免费 Key，领回粘贴即可用。`DELETE /ai/config` 物理删除配置行（幂等，`configured=false`），不自动复活空行，避免用户主动删除后又冒出空配置。
- **配置行与表结构对齐 HTML 方案**：`user_ai_config` 字段与 HTML 完全一致（不加 `key_source` 列），用 `api_key_cipher == ''` 区分「尚未填 Key」，既满足「注册默认建好 DeepSeek 行」又不用改表结构。迁移只加 1 张表 + `ai_call_log.provider` 1 列。
- **白名单加第 4 家智谱免费档**：用户说「有免费渠道则接入」。智谱 `glm-4-flash` 是官方长期标价 0 元的 OpenAI 兼容模型，作为国内直连免费渠道放进 `AI_PROVIDERS`（`https://open.bigmodel.cn/api/paas/v4`，模型 `glm-4-flash` / `glm-4.7-flash` 以白名单可配置项为准，Key 正则放宽为通用 `^[A-Za-z0-9._-]{16,128}$` 以兼容智谱带 `.` 的 Key 格式）。所有 base_url 仍只来自服务端白名单，`follow_redirects=False`。
- **知识点总结复用 `/ai/explain`**：新增 `mode="knowledge"` 专用提示词（输出核心概念、定义/公式、易错点分点），共用 SSE、限额、可见性校验与 `ai_call_log`，避免为知识点单建路由与审计类型。
- **课件文本提取方式**：第一批前端引入 `pdfjs-dist` 仅做 `getTextContent()` 提取当前页文本传给后端（不上传整文件给模型），PDF 画面预览仍沿用现有 `<iframe>`；无文本层时展示粘贴框（符合 HTML 方案 3.6 与 AC-AI-04）。
- **词书生词复制语义**：因 `Word.book_id` 决定单词属于哪本词书，「从生词本生成词书」采用**复制单词快照**到新词书（最多 500 条，`bulk_create`），不动原 `UserWord` 记录；后续在新词书学习的是新 `word_id`，与原词学习进度互相独立（在界面文案注明「复制生词生成新词书」）。
- **公共词书全员可见只改词书域**：只改 `apps/vocab/services.py` 里公共词书的查询与 `get_visible_book` 校验去掉 `edu_level` 条件，**不改** `apps/common/visibility.py` 的全局 `public_or_owner_q`（避免公共题目和课件也跟着跨学段泄露）。

### 6.2 备选方案与放弃理由

| 备选 | 优点 | 缺点 | 为什么不用 |
| --- | --- | --- | --- |
| 平台公共 Key 池 / 复制平台 Key 到每行 | 用户注册后不用填任何 Key 立即能用 | 费用全由平台承担、Key 有盗刷与泄露风险、DeepSeek 无永久免费 API | 用户明确否决平台公共池 |
| 前端引入 pdf.js 连 PDF 预览也一起替换掉 | 批注/高亮坐标一步到位 | 第一批混进批注渲染改造，工作量与回归风险大 | 预览保持现有 iframe，pdfjs 第一批只抽文本，批注与渲染统一放第二批做 |
| 公共词书可见性改全局 `public_or_owner_q` | 代码少改一处 | 会把公共题目、课件也跨学段放开，破坏一期学段隔离验收测试 | 只局部改 `vocab` 词书可见性 |
| 前端 `request.js` 按 HTML 示例整文件替换 | 照抄示例省事 | 会删掉项目现有的 `mediaUrl / notify / uploadData / 自动刷新 token` 逻辑，直接搞坏现有页面 | 必须增量扩展，保留现有封装 |

### 6.3 依赖与前置条件

- 后端新增依赖（安装后用 `pip freeze` 核对精确版本写进 `requirements.txt`）：`httpx`、`cryptography`、`openpyxl`。第二批再按需加 `xlrd`（解析旧 `.xls`）与 `pymupdf`（写 PDF 批注/导出批注 PDF）。
- 前端新增依赖：`pdfjs-dist`（钉版本写进 `package.json`）。
- MySQL 本地库可连（`backend/.env` 已配置，前面查账号时已验证连通）；迁移执行 `manage.py migrate` 或 `python manage.py bootstrap_migrate`（开发文档阶段核对 `bootstrap_migrate` 对新增迁移的处理）。
- 真机验证 AI 效果需用户自备一把测试 Key（DeepSeek 官方新户赠额或智谱免费 Key），通过本系统页面或 curl 输入，不写进代码与测试。没有真 Key 时全部自动化单测用 Mock 上游客户端验证链路。

## 7. 风险与应对

| 风险 | 触发条件 | 影响 | 应对 |
| --- | --- | --- | --- |
| 上游 401 变平台 401 踢登录 | 用户填错 Key | 前端误判登录过期跳登录页 | 后端 `client.py` 上游 4xx 统一映射 502/50201+`reason`；单测断言 HTTP≠401 且响应无登出逻辑触发码 |
| `request.js` 全局报错 Toast 干扰 AI 内联提示 | 调 AI 返回 50302/50201 | 屏幕同时弹全局红条与面板错误卡 | `request.js` 支持 `silentCodes`，`api/ai.js` 配置后错误只在 AI 面板/向导内联展示（仅 401xx 走原登出流程） |
| SSE 被缓冲或异常裸抛 | 流式中上游断开 / 客户端关抽屉 | 前端转圈卡死或 WSGI 报错 | 预检全部放 `StreamingHttpResponse` 之前；生成器 `try/except` 兜底转 `event: error`；`finally` 恰好写 1 条日志；`GeneratorExit` 记 `CLIENT_ABORT` 后 `raise`；响应头 `X-Accel-Buffering: no` |
| 明文 Key 泄露 | `__dict__` 输出 / 日志打印 / DEBUG 错误页 | 用户 Key 被盗刷 | `write_only=True`；服务层白名单字段拼 dict；`save_config` 捕获非业务异常转固定 `50002`；不注册 Admin；日志只记 `rid/provider/model/tokens/latency/status` |
| 供应商模型 ID 过时或 Key 正则不符 | 豆包/智谱具体模型名或 Key 格式变动 | 保存或调用报上游错 | 模型 ID 集中在 `settings.py` 白名单方便单点改；`AI_PROVIDERS` 中智谱 `extra_body` 留空避免不支持参数导致 400 |
| 生词复制产生大量新 `Word` | 生词本超过 500 词 | 一次建太多行 | 上限 500 条（与生词查询口径一致），超出截断并在响应 `word_count` 如实反映 |
| 智谱免费模型政策变化 | 官方下架 `glm-4-flash` 免费档 | 该选项调用报模型不可用 | 白名单配置化，改 `settings.py` 即可换模型；用户可随时切回 DeepSeek/千问/豆包 |

## 8. 验证方式

1. 后端自动化：`backend/.venv/Scripts/python.exe manage.py test apps.ai apps.vocab apps.users apps.exams -v 2`（新增 AI 单测覆盖 HTML 方案 T-01~T-18 核心矩阵 + `knowledge` 模式 + 默认行注册/懒创建 + 管理员导入权限与文件校验 + 公共词书跨学段可见；词书旧测试与 exams 测试全绿）。
2. 迁移核对：在本地 `studybuddy` 库执行迁移后查 `SHOW CREATE TABLE user_ai_config` 与 `ai_call_log` 有 `provider` 列。
3. 前端构建与联调：`cd frontend && npm run build` 无报错；浏览器登录 `admin` 用「上传公共词书」传一份 `.xlsx` 词表 → 切 `student`（及高中测试账号）确认可见可学；`student` 生词本生成词书；课件页打开 PDF 点「AI 讲解 / 知识点总结」（配真 Key 走通 SSE）；交卷含简答题的试卷点「AI 评阅」与「问 AI」。
4. SOP 脚本：`python skills/spec-dev-sop/scripts/sop.py test` 与 `python skills/spec-dev-sop/scripts/sop.py audit --diff` 无 blocker。

## 9. 工作量拆分

| # | 任务 | 预估 | 依赖 |
| --- | --- | --- | --- |
| 1 | 安装后端依赖、`settings.py` `AI_PROVIDERS` 与 `AI_ENABLED` 配置、`UserAiConfig` + `provider` 列迁移并应用 | 0.5 天 | 无 |
| 2 | `crypto / exceptions / client / prompts / quota` 模块与单元自测 | 0.5 天 | #1 |
| 3 | `services / serializers / views / urls` + 挂载路由 + 注册默认配置钩子 + 更新旧 40402 测试 | 1 天 | #2 |
| 4 | 词书后端扩展（生词生成词书、公共跨学段、管理员批量导入接口与 Admin 支持） | 0.5 天 | 无（可与 #2 并行） |
| 5 | 前端 `request.js` 增量扩展、`api/ai*.js`、`stores/ai.js` | 0.5 天 | #3 契约冻结 |
| 6 | 前端 `AiSetupWizard / AiExplainPanel / AiQaPanel` 与 App/Profile/Classroom/Paper/Exams/Vocabulary 接入 | 1.5 天 | #5 |
| 7 | 单测补全（九类矩阵）、跑全量测试与 `sop.py audit --diff`、填测试记录与质量体检文档 | 0.5 天 | #3 #4 #6 |

## 10. 跳过记录

- 无（严格按 SOP 两道确认门禁执行：本需求方案确认 → 开发文档确认 → 编码）。
