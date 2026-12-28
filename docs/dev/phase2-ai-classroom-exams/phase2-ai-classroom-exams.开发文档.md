# phase2-ai-classroom-exams · 开发文档

> 状态：已确认　|　创建：2026-12-28　|　确认人：用户　|　确认时间：2026-12-28
> 上游方案：[phase2-ai-classroom-exams.需求方案.md](phase2-ai-classroom-exams.需求方案.md)（已确认）

<!-- 门禁：本状态改为「状态：已确认」后才允许写业务代码。 -->

## 1. 文件级改动清单

| # | 文件路径 | 新增/修改/删除 | 职责 | 关键内容 |
| --- | --- | --- | --- | --- |
| 1 | `backend/requirements.txt` | 修改 | 钉版本声明后端新依赖 | `httpx`、`cryptography`、`openpyxl`（安装后按 `pip freeze` 实际精确版本写入） |
| 2 | `backend/config/settings.py` | 修改 | BYOK 白名单与限额配置 | 删除旧 `AI_BASE_URL/AI_API_KEY/AI_MODEL/AI_TIMEOUT`；`AI_ENABLED` 默认 `True`；新增 `AI_PROVIDERS`（`deepseek/qwen/doubao/zhipu` 4 家）、`AI_DAILY_QUOTA=30`、`AI_MAX_INPUT_CHARS=4000`、`AI_MAX_OUTPUT_TOKENS=1024`、`AI_ESSAY_MAX_TOKENS=512`、`AI_CONNECT_TIMEOUT=5.0`、`AI_READ_TIMEOUT=30`、`AI_STREAM_TOTAL_TIMEOUT=120`、`AI_KEY_ENCRYPTION_SECRET` |
| 3 | `backend/.env.example` / `backend/.env`（本地，不入 git） | 修改 | 同步环境变量模板与本地开关 | 移除 4 个旧 AI 项，`AI_ENABLED=True`、`AI_DAILY_QUOTA=30`、可选 `AI_KEY_ENCRYPTION_SECRET=` |
| 4 | `backend/apps/ai/models.py` | 修改 | 配置模型与日志列 | 新增 `UserAiConfig`（`api_key_cipher` 默认 `""`）；`AiCallLog` 增加 `provider`（`max_length=32, default="deepseek"`） |
| 5 | `backend/apps/ai/migrations/0002_user_aiconfig_provider.py` | 新增（`makemigrations` 生成） | 建表 + 加列迁移 | 建 `user_ai_config`（`uk_ai_cfg_user` 唯一约束）、`ai_call_log` 加 `provider` 列；生成后执行 `bootstrap_migrate` 应用到本地库 |
| 6 | `backend/apps/ai/exceptions.py` | 新增 | 4 个 AI 业务异常 | `AiNotConfiguredError`(503/50302)、`AiUpstreamError`(502/50201)、`AiTimeoutError`(504/50401)、`AiQuotaExceededError`(429/42902)，均继承 `BusinessException` |
| 7 | `backend/apps/ai/crypto.py` | 新增 | Key 格式校验、Fernet 加解密、掩码 | `_fernet()`、`validate_key_format(api_key, provider)`、`encrypt_api_key`、`decrypt_api_key`（失败抛 `AiUpstreamError` `reason=KEY_UNREADABLE`）、`mask_api_key` |
| 8 | `backend/apps/ai/client.py` | 新增 | OpenAI 兼容客户端适配层 | `get_provider`、`list_providers`、`ChatClient`（`test_key / chat / chat_stream`）、`get_client(provider, model)`；httpx `follow_redirects=False`、connect 5s / read 30s；上游 4xx/5xx 映射 `_upstream_error` 为平台 502/50201 或 504/50401 |
| 9 | `backend/apps/ai/prompts.py` | 新增 | 纯函数提示词模板 | `EXPLAIN_SYSTEM / TRANSLATE_SYSTEM / SUMMARY_SYSTEM / KNOWLEDGE_SYSTEM / QA_SYSTEM / ESSAY_GRADE_SYSTEM`；`build_explain(mode, source_text)`（支持 `explain/translate/summary/knowledge`）、`build_qa(...)`、`build_essay_grade(...)`；总预算受 `AI_MAX_INPUT_CHARS` 约束，防注入声明 |
| 10 | `backend/apps/ai/quota.py` | 新增 | 今日成功次数统计 | `used_today(user_id)`、`quota_dict(user_id)`（统计 `ai_call_log.status='success'` 且本地时区今日零点起） |
| 11 | `backend/apps/ai/services.py` | 新增 | 配置 CRUD、测试连接、SSE 编排、评阅落库、审计与日志 | `get_config_dict / save_config / set_enabled / delete_config / test_config / _prepare / _write_log / sse / _stream_sse / prepare_explain / prepare_qa / _parse_grade_output / grade_essay`；AI 上游调用一律在数据库事务外 |
| 12 | `backend/apps/ai/serializers.py` | 新增 | 5 个入参序列化器 | `AiConfigSaveSerializer`、`AiConfigToggleSerializer`、`ExplainSerializer`（`mode` 含 `knowledge`）、`QaSerializer`（角色交替、末条 user、总长 ≤4000、≤6 条）、`EssayGradeSerializer` |
| 13 | `backend/apps/ai/views.py` / `backend/apps/ai/urls.py` | 新增 | 8 个接口视图与路由 | 薄视图调用 service 返回 `ok(...)` 或带 `Cache-Control: no-cache, no-transform`、`X-Accel-Buffering: no` 的 `StreamingHttpResponse`；`SysLog.record` 用关键字参数记录 `ai_config_save/toggle/delete/test` |
| 14 | `backend/config/urls.py` | 修改 | 挂载 `ai_urls` | 导入并展开在 `*report_urls` 之后、`re_path(r"^api/v1/", api_route_not_found)` 之前 |
| 15 | `backend/apps/ai/admin.py` | 保持不变（核实） | 只读 `AiCallLog` Admin | **不注册** `UserAiConfig`（管理员也看不到任何人的 Key 密文/掩码） |
| 16 | `backend/apps/users/services.py` | 修改 | 注册默认 AI 配置行 | `register` 内层事务中 `UserSetting.objects.create(...)` 之后创建默认 `UserAiConfig`（延迟 import `apps.ai.models.UserAiConfig`，`provider="deepseek", model="deepseek-chat", api_key_cipher="", key_mask=""`，无网络调用） |
| 17 | `backend/apps/vocab/serializers.py` | 修改 | 词书创建入参扩展 | 新增 `WordBookCreateSerializer(WordBookSerializer)` 增加 `from_wrong_book = BooleanField(required=False, default=False)`、`source_book_id = IntegerField(required=False, min_value=1, allow_null=True)`；`book_detail` 继续用原 `WordBookSerializer`（partial=True），不让更新接口混入生成参数；新增 `PublicWordBookImportSerializer`（`title, description`） |
| 18 | `backend/apps/vocab/services.py` | 修改 | 公共词书全学段可见、生词成书、批量解析与导词 | `visible_books_qs` 与 `get_visible_book` 对 `owner_id IS NULL` 公共词书去掉 `edu_level` 过滤；新增 `create_book_from_wrong(user_id, edu_level, title, description, source_book_id)`、`parse_word_file(file_obj, filename)`、`import_words_into_book(book_id, rows)`、`create_public_book_with_words(admin_user, title, description, file_obj, filename)` |
| 19 | `backend/apps/vocab/views.py` / `urls_book.py` | 修改 | 生词成书参数透传 + 管理员导入接口 | `books` POST 按 `from_wrong_book` 分流；新增 `import_public_book` 视图（非 admin 抛 `ForbiddenError` 40301）；`urls_book.py` 将 `path("api/v1/word-books/import-public", views.import_public_book)` **放在 `<int:pk>` 路径之前** |
| 20 | `backend/apps/vocab/admin.py` | 修改 | Admin 新建默认上架 + 批量词表导入 | 自定义 `WordBookAdminForm` 加非模型字段 `words_file`（选填 `.xlsx/.csv`），`save()` 后复用 `parse_word_file` 与 `import_words_into_book`；`get_changeform_initial_data` 默认 `status=STATUS_PUBLISHED` |
| 21 | `backend/apps/analytics/tests.py` | 修改 | 更新过时测试断言 | `test_二期AI与搜索接口一期未开放返回40402` 只保留 `/api/v1/search` 与 `/api/v1/reports/print`，`/api/v1/ai/explain` 移入 `apps/ai/tests.py` 断言 |
| 22 | `frontend/package.json` + `package-lock.json` | 修改 | 声明 pdf.js 依赖 | 安装 `pdfjs-dist` 并写入精确版本（仅用于抽 PDF 当前页文本） |
| 23 | `frontend/src/api/request.js` | 修改（增量） | 支持超时与静默业务码配置 | 内部 `request(method, url, data, params, blob=false, retry=true, config={})`；`api` 五个方法补可选 `config` 透传给 axios 及处理 `silentCodes`（静默码仍 reject 带 `{code, data}` 的 Error，只是不弹全局 `warn`）。保留所有现有导出与 token 续期逻辑不动 |
| 24 | `frontend/src/api/ai.js` | 新增 | AI 配置与评阅 REST 封装 | 全部走 `api`，带 `silentCodes: [50302, 50201, 42902, 50401]`；评阅 `timeout: 65000` |
| 25 | `frontend/src/api/aiStream.js` | 新增 | 唯一 SSE 消费入口 | `streamAi(path, body, {onDelta, onDone, onError, signal})` 用 `fetch` + `ReadableStream`；预检非 SSE 响应当 JSON 信封回调 `onError`（其中 40101/40102/40104 调 `signOut(true)`）；流内逐帧解析 `event:` + `data:`（`\r\n` 兼容、忽略注释心跳行），回调 `onDelta / onDone / onError` |
| 26 | `frontend/src/stores/ai.js` | 新增 | Pinia AI 状态机 | `config, state, ready, wizardVisible, wizardStep, pendingAction`；`fetchConfig / saveKey / testKey / setEnabled / removeKey / ensureReady(action) / resumePending()`；在 `App.vue` 登录态就绪后拉取一次 `fetchConfig()`（失败静默 catch，不影响主页加载） |
| 27 | `frontend/src/components/ai/AiSetupWizard.vue` | 新增 | 四步接入向导 + 免费渠道指引 + 停用/删除 | 与项目 `Modal.vue` 一致用原生 `<dialog>` + `showModal()`（处于浏览器 top-layer，不被课件预览弹窗遮挡，也不会被全局 ElMessageBox 层级问题影响；删除确认做成内联二次确认）+ 项目现有 `.tabs` 步骤条；第 1 步说明与知情勾选；第 2 步选白名单供应商（数据来自 `config.providers`），展示 `free_guide` 免费领 Key 渠道卡片（外链 `target="_blank" rel="noopener"`）；第 3 步选白名单模型、password 框填 Key、`PUT` 后 `POST test`，失败保留配置可重试；第 4 步完成展示掩码与剩余额度；底部在已配置时提供「停用/启用」与「删除 Key」（`confirmAction` 二次确认）。不使用原生 `<dialog>` 以免与项目自定义 `Modal.vue` 混淆（若项目全局样式对 `.el-dialog` 有冲突则微调 scoped 样式） |
| 28 | `frontend/src/components/ai/AiExplainPanel.vue` | 新增 | 课件讲解 / 翻译 / 总结要点 / 知识点总结抽屉 | 四种 `mode` 切换、当前页文本自动提取（props `text`）或手填粘贴、`AbortController` 停止生成、纯文本 `pre-wrap` 展示 + 「复制结果」按钮与「AI 生成内容仅供参考」声明；错误内联卡片 + 重试；50302 时自动弹向导并续做 |
| 29 | `frontend/src/components/ai/AiQaPanel.vue` | 新增 | 题目多轮答疑抽屉 | props 接收 `question` 摘要（仅展示用）与 `questionId`；本地保留最近 6 条 user/assistant 消息，首条默认问题可自动发送；`AbortController` 中断、纯文本 `pre-wrap`、清空对话按钮 |
| 30 | `frontend/src/App.vue` | 修改 | 全局向导挂载 + 顶栏 AI 状态芯片 | 非公开路由 header 的 `div.actions` 内加 AI 状态小按钮（灰「AI 未接入」/黄「待测试」/红「密钥失效」/绿「AI 已就绪」/暗「已停用」），点击 `aiStore.openWizard()`；挂载 `<AiSetupWizard />`；`app.ready` 后触发 `aiStore.fetchConfig().catch(()=>{})` |
| 31 | `frontend/src/views/Profile.vue` | 修改 | 个人档案 AI 设置入口 | 新增「AI 学习助手」卡片显示当前状态/供应商/模型/掩码/今日剩余次数与「打开 AI 接入向导」按钮 |
| 32 | `frontend/src/views/Classroom.vue` | 修改 | 课件 AI 讲解与知识点总结入口 + PDF 当前页文本提取 | 资料行对 PDF 增加「AI 讲解」按钮，预览弹窗工具栏也加「AI 讲解 / 知识点总结」；`pdfjs-dist`（`workerSrc` 用 `import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'` 设置）读取 Blob 当前第 `page_no` 页文本层（无文本层时提示粘贴）；打开 `AiExplainPanel` |
| 33 | `frontend/src/components/Paper.vue` | 修改 | 简答题 AI 评阅与展示、题目「问 AI」入口 | 已提交试卷简答题卡显示「AI 评阅」按钮（调用 `POST /ai/essay-grade`，本地 `gradeLoading` 防重复点击），展示已返回或新返回的 `ai_score / ai_feedback`「AI 建议分（仅供参考，不改总分）」卡片，并保留原参考答案自评说明；每道题加「问 AI」按钮打开 `AiQaPanel`（作答锁 `answering` 期间禁用 AI 按钮，避免打扰答题状态） |
| 34 | `frontend/src/components/Exams.vue` | 修改 | 错题本加「问 AI」入口 | 错题本每行加「问 AI」按钮打开 `AiQaPanel`（传该行 `question_id` 与题干摘要），挂在组件根部渲染 |
| 35 | `frontend/src/components/Vocabulary.vue` | 修改 | 生词生成词书入口 + 管理员上传公共词书 | 生词本模式工具栏加「生成我的词书」按钮 → Modal 输入书名/简介（提示复制前 500 个生词）→ `POST /word-books {title, description, from_wrong_book:true, source_book_id?}` → 切 `scope='mine'` 刷新；词书列表工具栏在 `app.user?.role === 'admin'`（与项目实际取用户角色方式对齐）时显示「上传公共词书」按钮 → 弹窗选 `.xlsx/.csv`、填书名简介 → multipart `POST /word-books/import-public` → 刷新列表 |
| 36 | 测试文件：`backend/apps/ai/tests.py`、`backend/apps/vocab/tests.py`（追加）、`backend/apps/users/tests.py`（追加） | 修改 | 覆盖九类测试矩阵 | 详见第 9 节 |

## 2. 关键流程

### 2.1 主流程时序与事务边界

```
1) 注册（users/services.register）
   BEGIN 事务
     create User → create UserSetting → create UserAiConfig(默认 deepseek, api_key_cipher="")
   COMMIT
   issue_tokens（不联网、不调模型）

2) 保存 Key（PUT /ai/config）
   Serializer 校验（provider/model 白名单 + Key 正则）──失败──> 40001（field_errors，不碰 DB）
   save_config：
     BEGIN 事务（仅 update_or_create 短事务，绝不在里面调外部网络）
       正则复核 → encrypt_api_key + mask_api_key → UserAiConfig.update_or_create
     COMMIT
   SysLog.record（只记掩码/provider/model）→ ok(get_config_dict)

3) 测试连接（POST /ai/config/test）
   开关与行存在/启用/有 Key 检查 ──失败──> 50302（未开启/未配置/已停用）
   decrypt_api_key → client.test_key(key)（httpx 同步短请求 max_tokens=1，不在任何事务内）
   UPDATE user_ai_config SET verify_status, last_verified_at（单条 update）
   SysLog.record → 200 信封 {ok, reason, message, latency_ms, verify_status}

4) 流式业务（POST /ai/explain 或 /ai/qa）
   【开流前，返回 StreamingHttpResponse 之前全部完成，失败走统一 JSON 信封】
   Serializer 校验 → service._prepare（AI_ENABLED → row 存在/启用/api_key_cipher 非空 → 今日 success 数 < 限额，超限写 limited 日志并抛 42902 → 解密 Key）
   → 资源/题目可见性查询（public_or_owner_q / visible_questions_q，不可见抛 40401，不写 ai_call_log）
   → prompts.build_* 生成 messages
   【开流后】StreamingHttpResponse(_stream_sse(...), content_type="text/event-stream; charset=utf-8")
   → client.chat_stream 逐块 yield：
       delta → yield event: delta
       usage → 暂存 usage
       done → yield event: done 后 break
       error → yield event: error 后 break
   → except GeneratorExit：记 status="error", error_code="CLIENT_ABORT" 并 raise（向上关闭）
   → except Exception：log.exception（不含 Key/prompt）→ yield event: error(50002)
   → finally：恰好调用一次 _write_log（status ∈ success/timeout/error，含 provider/model/tokens/latency）；若 reason ∈ KEY_INVALID/KEY_UNREADABLE 回写 verify_status="failed"

5) 主观题评阅（POST /ai/essay-grade，无 transaction.atomic 包住模型调用）
   预检 _prepare → 查 Paper（本人）→ 必须 status=="submitted" → PaperQuestion 行存在 → AnswerRecord 存在 → Question.qtype=="essay" → user_answer 非空
   → client.chat（不在事务内；超时/网络错误内部重试 1 次）→ _parse_grade_output 裁剪 score ∈ [0, pq.score]
   → AnswerRecord.objects.filter(pk=..., user_id=...).update(ai_score, ai_feedback)（单条 UPDATE，不改 score_got）
   → _write_log(status="success") → 200 返回建议分 dict

6) 生词生成词书（POST /word-books, from_wrong_book=true）
   BEGIN 事务
     查 UserWord(mastery in unknown/fuzzy, 可选 book_id 过滤) 取前 500 → 查对应 Word
     为空 → 抛 ValidationError 回滚（无残留空词书）
     create WordBook(owner_id=uid, source="custom", status=1) → bulk_create 新 Word 行复制拼写/释义/音标/例句
   COMMIT → 返回 book_to_dict(b, 实际词数, uid)（HTTP 201）

7) 管理员上传公共词书（POST /word-books/import-public 或 Admin 表单）
   权限：request.user.role == "admin" 否则 ForbiddenError(40301)
   文件大小 ≤ 20MB、扩展名 .xlsx/.csv 校验 → 解析+逐行 WordItemSerializer 校验（任何非法行直接 40001，不建半截词书）
   BEGIN 事务
     create WordBook(owner_id=None, created_by=admin.id, source="public", status=1) → 文件内按 spelling 去重 → bulk_create Word 行
   COMMIT → 201 返回公共词书 dict（附 word_count, created, skipped）
```

### 2.2 分支流程

| 条件 | 走向 | 返回/表现 |
| --- | --- | --- |
| `AI_ENABLED=False` | 业务/测试抛 `AiNotConfiguredError` | 503 / 50302「AI 助学暂未开启」；GET 配置仍返回 `server_enabled:false`（前端隐藏 AI 业务按钮，顶栏芯片提示未开启） |
| `UserAiConfig` 不存在或 `api_key_cipher == ""`（默认空行） | `get_config_dict` 统一返回未配置状态 | `configured=false, need_guide=true, provider="deepseek", model="deepseek-chat", key_mask="", verify_status="untested"`；调业务/测试返回 50302，前端弹向导第 2 步免费领 Key 指引 |
| 已配置但 `is_enabled=false` | `_prepare` / `test_config` 拒绝 | 50302「AI 助手已停用」；PATCH `is_enabled=true` 恢复 |
| 解密 `InvalidToken`（如换了 SECRET_KEY） | `decrypt_api_key` 捕获抛 `AiUpstreamError` `reason=KEY_UNREADABLE`，`_prepare` 标记 `verify_status=failed` | 502 / 50201 + `reason=KEY_UNREADABLE`；提示重新填写，不返回 500 调试页 |
| 用户取消流式（关抽屉 / 离开页面） | 前端 `AbortController.abort()` → 后端生成器收 `GeneratorExit` | 前端已收到文字保留；后端 `ai_call_log` 记 `status=error, error_code=CLIENT_ABORT`，不计入额度 |
| `explain` 的 `mode="knowledge"` | `prompts.build_explain` 选 `KNOWLEDGE_SYSTEM` | SSE 流式输出结构化知识点总结；`ai_call_log.biz_type` 仍记 `"explain"`（不扩枚举） |
| 生词本里词数 0 或 `source_book_id` 不可见 | `create_book_from_wrong` 校验 | 生词 0 → 40001「生词本暂无单词」；指定来源词书不可见 → 40401（复用 `get_visible_book`） |

## 3. 数据结构与类型

- `GET /ai/config` 的 `data`（与 HTML 5.2 对齐并加 `need_guide` 与 `free_guide`）：
  ```text
  {
    server_enabled: bool, configured: bool, need_guide: bool,
    provider: str, model: str, is_enabled: bool,
    key_mask: str, verify_status: "untested"|"ok"|"failed",
    last_verified_at: string|null,
    quota: { daily_limit: int, used_today: int, remaining: int },
    providers: [{ id, label, models: string[], default_model, key_hint, console_url, free_tier_note }],
    free_guide: [
      { title: "DeepSeek 官方新户体验赠额", description: "注册开放平台新账号自动发放体验 tokens（有效期以官方为准），创建 API Key 后在下一步粘贴", url: "https://platform.deepseek.com/api_keys" },
      { title: "智谱 GLM 免费模型（长期 0 元）", description: "在智谱开放平台注册并实名后创建 API Key，向导中选「智谱（免费模型）」使用免费模型", url: "https://open.bigmodel.cn/" }
    ]
  }
  ```
- `providers[]` 只含展示字段（`id, label, models, default_model, key_hint, console_url, free_tier_note`），**绝不返回** `base_url`、`key_regex`、`extra_body`。
- `UserAiConfig` 表字段与需求方案第 5 节一致；`WordBook`/`Word`/`AiCallLog` 其余结构不变。
- 前端 store 中 `ai.config` 存上述 `data` 对象（注意本项目 `request.js` 已拆信封，`api.get` 直接 resolve `data`）。

## 4. 新增/修改的函数签名

| 位置 | 签名 | 职责 | 抛出的异常 |
| --- | --- | --- | --- |
| `ai/crypto.py` | `_fernet() -> Fernet` | 由 `AI_KEY_ENCRYPTION_SECRET or SECRET_KEY` 派生 urlsafe base64 key | — |
| | `validate_key_format(api_key: str, provider: str = "deepseek") -> str` | 去空白后按 `AI_PROVIDERS[provider]["key_regex"]` 全匹配 | `ValueError`（固定文案不含输入） |
| | `encrypt_api_key(api_key: str) -> str` / `decrypt_api_key(cipher: str) -> str` / `mask_api_key(api_key: str) -> str` | Fernet 加解密与前 3 后 4 掩码（<12 位全掩码） | `decrypt` 抛 `AiUpstreamError(50201, reason="KEY_UNREADABLE")` |
| `ai/client.py` | `get_provider(provider: str) -> dict` / `list_providers() -> list[dict]` | 取服务端白名单并校验 https host / 返回脱敏清单 | `ImproperlyConfigured` |
| | `get_client(provider: str, model: str) -> ChatClient` | 每次新建无状态 `ChatClient` | `ImproperlyConfigured` |
| | `ChatClient.test_key(self, api_key: str) -> tuple[bool, str, int]` | `max_tokens=1` 最小对话测试，返回 `(ok, reason, latency_ms)` 不抛网络异常 | 仅配置类异常 |
| | `ChatClient.chat(self, api_key: str, messages: list[dict], *, max_tokens: int = 512, temperature: float = 0.3) -> tuple[str, dict]` | 非流式调用，超时/5xx/网络错重试 1 次，返回 `(content, usage)` | `AiTimeoutError` / `AiUpstreamError` |
| | `ChatClient.chat_stream(self, api_key: str, messages: list[dict], *, max_tokens: int = 1024, temperature: float = 0.3) -> Iterator[dict]` | 流式 yield `delta / usage / done / error`，只取 `delta.content`，120s 总时限 | 除 `GeneratorExit` 外不抛（内部兜底转 `error` 事件） |
| `ai/prompts.py` | `build_explain(mode: str, source_text: str) -> list[dict]` | `explain/translate/summary/knowledge` 四种 system 模板 | 无 |
| | `build_qa(*, stem, options, answer, analysis, user_answer: str, history: list[dict]) -> list[dict]` | system 放服务端题目材料 + user/assistant 历史（按字符预算倒序裁剪后翻回） | 无 |
| | `build_essay_grade(*, stem, ref_answer, analysis, user_answer: str, max_score: int) -> list[dict]` | 评阅提示词（全来自服务端查库字段） | 无 |
| `ai/quota.py` | `used_today(user_id: int) -> int` / `quota_dict(user_id: int) -> dict` | 按本地时区零点起 `status="success"` 计数 | — |
| `ai/services.py` | `get_config_dict(user_id: int) -> dict` | 白名单拼配置响应（无行时返回默认虚拟状态，GET 无副作用；`api_key_cipher` 空时 `configured=false`） | — |
| | `save_config(user_id: int, api_key: str, provider: str = "deepseek", model: str \| None = None) -> dict` | `@transaction.atomic` 内仅做正则复核、加密与 `update_or_create`（`is_enabled=True, verify_status="untested", last_verified_at=None`） | `ValidationError` / `ServiceError`(50002) |
| | `set_enabled(user_id: int, enabled: bool) -> dict` / `delete_config(user_id: int) -> None` | 启停切换 / 物理删除行（幂等） | `set_enabled` 未配置或空 Key 抛 `AiNotConfiguredError` |
| | `test_config(user_id: int) -> dict` | 解密 Key 调 `test_key` 并回写 `verify_status / last_verified_at` | `AiNotConfiguredError`（未开启/未配 Key/停用） |
| | `_prepare(user_id: int, biz_type: str, request_id: str) -> tuple[UserAiConfig, str, int \| None, int]` | 开流前/评阅前预检：开关→行→Key→启用→额度→解密；返回 `(row, key, stage_id, started_ms)` | `AiNotConfiguredError / AiQuotaExceededError / AiUpstreamError` |
| | `_write_log(*, user_id, stage_id, biz_type, request_id, started_ms, status, provider, model, error_code=None, usage=None) -> None` | 写 1 条 `ai_call_log`，失败 `log.exception` 不影响主流程 | 内部兜底不抛 |
| | `sse(event: str, data: dict) -> str` | 单行 JSON SSE 帧 | — |
| | `_stream_sse(*, user_id, stage_id, biz_type, request_id, started_ms, key, provider, model, messages, max_tokens) -> Iterator[str]` | SSE 转发 + `finally` 记账一次 + `GeneratorExit` 重抛 | 不向外抛业务/网络异常（`GeneratorExit` 除外） |
| | `prepare_explain(request, params: dict) -> Iterator[str]` / `prepare_qa(request, params: dict) -> Iterator[str]` | 可见性校验 + `_prepare` + 拼 messages + 返回 `_stream_sse` 生成器 | 开流前 `ValidationError / NotFoundError / _prepare` 异常 |
| | `_parse_grade_output(content: str, max_score: int) -> dict \| None` | 剥 ````json` 围栏、严格校验 dict/score 非 bool 数字/feedback 非空、裁剪 `[0, max_score]`、评语截 500 字 | 无（非法返回 `None`） |
| | `grade_essay(request, paper_id: int, question_id: int) -> dict` | 事务外调用评阅并 `update` 回写 `ai_score / ai_feedback` | `NotFoundError / ValidationError / Ai*Error` |
| `vocab/services.py` | `create_book_from_wrong(user_id: int, edu_level: str, title: str, description: str = "", source_book_id: int \| None = None) -> WordBook` | `@transaction.atomic` 复制生词为新个人词书（≤500） | `ValidationError`（无生词）/ `NotFoundError`（来源词书不可见） |
| | `parse_word_file(file_obj, filename: str) -> list[dict]` | 解析 `.xlsx`（openpyxl）或 `.csv`（utf-8-sig），跳过表头行、空行，每行经 `WordItemSerializer` 校验，列顺序 `拼写/释义/音标/例句`；单次 ≤ 2000 词 | `UnsupportedFileError`(41501) / `ValidationError`(40001) |
| | `import_words_into_book(book_id: int, rows: list[dict]) -> tuple[int, int]` | 按本词书已有 + 文件内 `spelling` 去重，`bulk_create` 返回 `(created, skipped)`（调用方控制事务） | — |
| | `create_public_book_with_words(admin_id: int, title: str, description: str, file_obj, filename: str) -> tuple[WordBook, int, int]` | 先解析校验文件，再 `@transaction.atomic` 建公共词书（`owner_id=None, source="public", status=1, edu_level="college"`）并导入 | `ValidationError / UnsupportedFileError / PayloadTooLargeError` |

## 5. 错误处理

| 失败分支 | HTTP/业务码 | 日志级别与内容 | 用户看到什么 |
| --- | --- | --- | --- |
| Key 格式错 / 非白名单 provider 或 model / QA 历史不交替或超长 / explain 文本超 4000 | 400 / 40001（DRF Serializer ValidationError 由全局 handler 转 `data.field_errors`） | warning（`drf_error` 摘要，不含 Key） | 向导/面板内联红字展示具体字段原因，不回显 Key |
| 未登录 / token 过期 / 账号禁用 | 401 / 40101, 40102, 40104 | warning | 走原有续期或登录跳转（**仅这三类 401xx**） |
| 普通用户调 `/word-books/import-public` 或改公共词书 | 403 / 40301（或 40302） | warning | 「无权限执行此操作」 |
| 他人私有资源/题目/词书、不存在的 ID | 404 / 40401（个人私有他人数据若按旧 `DataNotOwnedError` 则 40302，AI 接口统一按不可见 40401） | warning（rid） | 「内容不存在或不可见」 |
| 平台日限额满 | 429 / 42902（`ai_call_log` 记 1 条 `limited`） | info（`ai_call` 摘要） | 「今日 AI 调用已达上限（30 次），明日自动重置」 |
| 未开启 / 未配 Key / 空 Key 行 / 已停用 | 503 / 50302 | info（不记 Key） | 前端弹接入向导并展示免费领 Key 指引（或「已停用」提示启用） |
| 上游 401/403 / 402 / 429 / 404 / 400 | 502 / 50201 + `data.reason` = `KEY_INVALID / INSUFFICIENT_BALANCE / RATE_LIMITED / MODEL_UNAVAILABLE / BAD_REQUEST`；流式中为 SSE `error` 帧（HTTP 200） | warning（`ai_call` 摘要含 provider/status/reason，不含上游 body 与 Key） | 「密钥无效或已失效」「账户余额不足」等对应文案；`KEY_INVALID` 回写 `verify_status=failed`；不登出 |
| 上游超时 / 连接超时 / 流式超 120s | 504 / 50401（流式中为 SSE `error` 帧 `code=50401`） | warning（status=`timeout`） | 保留已生成文字，提示超时并提供「重试」 |
| 网络不可达 / 上游 5xx / 返回坏 JSON / 评阅 JSON 不可解析 | 502 / 50201 + `reason` = `UNREACHABLE / UPSTREAM_ERROR / BAD_RESPONSE / BAD_OUTPUT` | warning | 「AI 服务开小差了/结果异常，请稍后重试」，不影响业务数据 |
| 客户端断开流式 | HTTP 已开流；日志记 `status=error, error_code=CLIENT_ABORT` | info | 静默停止，已收到文字保留 |

## 6. 配置项

| 变量名 | 默认值 | 缺失时行为 | 写进 `.env.example` |
| --- | --- | --- | --- |
| `AI_ENABLED` | `True`（`settings.py` 与 `.env` / `.env.example` 一致） | 默认开启 AI 入口；设为 `False` 全局停用并返回 50302 | 是 |
| `AI_DAILY_QUOTA` | `30` | 默认每用户每天 30 次成功额度 | 是 |
| `AI_MAX_OUTPUT_TOKENS` | `1024` | 默认最大输出 tokens | 是 |
| `AI_READ_TIMEOUT` | `30`（秒） | 默认 30 秒读超时（相邻分片间隔） | 是 |
| `AI_KEY_ENCRYPTION_SECRET` | `""`（留空用 `DJANGO_SECRET_KEY` 派生 Fernet key） | 自动回退用 `SECRET_KEY`；一旦更换需保持固定，否则旧 Key 解不开 | 是（空值） |

`AI_PROVIDERS` 写在 `settings.py`（不放 `.env`）：

- `deepseek`：`base_url=https://api.deepseek.com`，`models=["deepseek-chat"]`，`default_model="deepseek-chat"`，`key_regex=r"^sk-[A-Za-z0-9_-]{16,128}$"`，`extra_body={}`。
- `qwen`：`label="通义千问（阿里云百炼）"`，`base_url=https://dashscope.aliyuncs.com/compatible-mode/v1`，`models=["qwen-plus","qwen-flash"]`，`default_model="qwen-plus"`，`key_regex` 同 DeepSeek，`extra_body={"enable_thinking": False}`。
- `doubao`：`label="豆包（火山方舟）"`，`base_url=https://ark.cn-beijing.volces.com/api/v3`，`models=["doubao-seed-2-2-turbo-261215"]`，`default_model` 同列表首项（模型 ID 以控制台为准，可在此改），`key_regex=r"^[A-Za-z0-9._-]{16,128}$"`，`key_hint="方舟 API Key（UUID 形态）"`，`extra_body={"thinking": {"type": "disabled"}}`。
- `zhipu`：`label="智谱（免费模型）"`，`base_url=https://open.bigmodel.cn/api/paas/v4`，`models=["glm-4-flash","glm-4.7-flash"]`，`default_model="glm-4-flash"`，`key_regex=r"^[A-Za-z0-9._-]{16,128}$"`（智谱 Key 含 `.`），`key_hint="智谱 API Key（含英文句点）"`，`console_url="https://open.bigmodel.cn/usercenter/proj-mgmt/apikeys"`，`extra_body={}`，`free_tier_note="GLM Flash 为官方长期免费模型，需自行注册领 Key"`。

## 7. 数据迁移与兼容

1. 依赖安装顺序：先在 `backend` 用 `.venv/Scripts/python.exe -m pip install "httpx" "cryptography" "openpyxl" -i https://pypi.tuna.tsinghua.edu.cn/simple` 安装并把精确版本写进 `requirements.txt`；前端 `npm install pdfjs-dist` 自动写入 `package.json`。
2. `python manage.py makemigrations ai` 生成 `0002_*` 迁移（含 `CreateModel UserAiConfig` 与 `AddField ai_call_log.provider`），执行 `python manage.py bootstrap_migrate` 应用到本地 `studybuddy` 库（该命令内部最终调 `call_command("migrate")`，幂等可重复执行）。迁移后在测试数据库自动建表，不碰历史业务行。
3. 老用户（注册时间早于本次上线、无 `user_ai_config` 行）：`GET /ai/config` 返回与默认行一致的未配置状态，点 AI 照常弹向导；保存 Key 时 `update_or_create` 自动建行。**无需对存量用户做批量回填脚本**（保持迁移轻量，GET 无副作用）。
4. 老接口与老前端兼容：`POST /word-books` 新增参数均为可选默认 `False`/`None`，旧调用方无感；`WordBookSerializer` 原类保留给 PATCH/PUT；`request.js` 的 `api` 方法签名只加末尾可选参数；`answer_record` 只新增写入已存在的 `ai_score/ai_feedback` 列，不动表结构。
5. 一期 `AI_BASE_URL / AI_API_KEY / AI_MODEL / AI_TIMEOUT` 从 `settings.py` 与 `.env.example` 移除（全仓代码无其他引用，已核实）；`.env` 本地文件同步清理并设 `AI_ENABLED=True`。

## 8. 回滚方案

- **紧急止血（10 秒内）**：`.env` 设 `AI_ENABLED=False` 并重启后端（前端芯片变灰、业务 AI 返回 50302 降级，讲课件预览、做题、交卷、自评、词书学习均不受影响）。
- **代码回滚**：回退本次涉及提交（未合并前用 `git checkout -- <本次文件>` 或还原分支），前端重跑 `npm run build`。
- **数据库回滚**：若需退掉本次迁移，先确认用户已填的 Key 不再需要（回滚会删 `user_ai_config` 表、用户需重填 Key），执行 `python manage.py migrate ai 0001`（自动删 `user_ai_config` 表与 `ai_call_log.provider` 列），历史 `ai_call_log` 行保留。
- **词书已导入数据**：回滚代码不会破坏已生成的个人词书或公共词书数据；若公共词书因跨学段放开出现误展示，只需在 Admin 下架（`status=2`）对应词书即可立即对学生隐藏。

## 9. 单测计划

| 测试文件 | 覆盖的函数/流程 | 主要用例（九类矩阵逐类标注） |
| --- | --- | --- |
| `backend/apps/ai/tests.py` | crypto、client 上游映射与流式解析、quota、services 配置 CRUD / test / explain（含 knowledge）/ qa / essay_grade、serializers、views | 正常路径（T-01~T-18 核心：加密往返、PUT 只回掩码且库为密文、test 成功/失败回写、explain SSE delta+done 与 success 日志含 provider、qa 上下文由服务端组装、essay 评阅成功回写 `ai_score` 且 `score_got` 不变）；边界值（Key 恰好 16/128 位、掩码、输入 4000/4001 字、QA 1 条与 6 条、评阅 score 超满分/负数裁剪、限额恰好第 N+1 次触发 42902 且写 limited 日志）；空值与类型（缺 api_key、model 空串取默认、score 为 bool/str 拒绝解析、messages 为空）；异常路径（上游 401/402/404/429/500 全映射 50201 绝不 401、超时 50401、SSE 中途 error 帧、客户端 `gen.close()` 记 `CLIENT_ABORT`、decrypt 失败 `KEY_UNREADABLE`）；权限（匿名 40101/40104、他人私有 resource 40401 且不请求上游、非本人试卷 essay-grade 40401、Admin 未注册 `UserAiConfig`）；并发与幂等（PUT 重复保存同行覆盖不增行、DELETE 两次均 200 幂等）；安全（白名单外 provider/model 40001、`base_url` 传参被忽略、响应/日志/sys_log 不含明文 Key 与密文、Key 正则不符不泄露输入）；数据一致性（评阅失败 `ai_score` 不变、无调用日志残留、删除配置后历史 `ai_call_log` 保留）；兼容（`AiCallLog` 默认 `provider` 为 `deepseek`） |
| `backend/apps/vocab/tests.py`（追加） | 生词生成词书、公共词书跨学段、批量词表解析与导入接口、Admin 导入逻辑 | 正常（生词 5 个生成新词书复制字段、Admin 传 `.xlsx` 与 `.csv` 创建公共词书且自动上架、多用户学段 `college/high/middle` 均可见可复习）；边界（生词恰好 500 截断、单次 2001 行拒绝、文件内重复 spelling 去重跳过）；空值与类型（`from_wrong_book=false` 走旧逻辑、空文件/只有表头/缺释义列报错）；异常（非法扩展名 `.exe` 41501、超 20MB 41301、某一行超长 spelling 整单回滚不建词书）；权限（普通学生调 import-public 40301、学生改公共词书 40302、公共词书下架后学生不可见）；并发与幂等（重复导入同文件到不同新书不冲突）；安全（CSV 公式注入字符原样存文本不执行、文件名路径穿越不影响服务端存储）；数据一致性（失败导入不产生孤儿 `Word`/`WordBook`）；兼容（旧 POST /word-books 与 PATCH /word-books 测试全绿） |
| `backend/apps/users/tests.py`（追加） | 注册默认 `user_ai_config` 行 | 新注册用户自动有 1 行 `provider=deepseek, model=deepseek-chat, api_key_cipher=""` 默认配置；存量手工创建无配置行用户 GET /ai/config 返回一致未配置状态且库里不硬塞 Key；重名注册失败事务整体回滚不留 UserAiConfig |
| 运行回归 | `apps.analytics`、`apps.exams`、`apps.stages` 等全量测试 | 更新 `analytics` 中 `/ai/explain` 40402 断言后，全量 `manage.py test` 全绿 |

前端验证：`npm run build` 构建通过；`node` 环境下单测 SSE 帧解析纯函数（若拆出纯函数 `parseSseBuffer` 可简单 node assert 验证跨分片 `\r\n` 与注释帧处理）。
