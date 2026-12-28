# phase2-ai-classroom-exams · 质量体检

> 状态：已确认　|　创建：2026-12-28　|　确认人：技术负责人（SOP 质量门禁）　|　上游：[phase2-ai-classroom-exams.测试记录.md](phase2-ai-classroom-exams.测试记录.md)

## 1. 自动扫描

```text
$ python skills/spec-dev-sop/scripts/sop.py audit --diff
== 质量体检（本次改动，扫描 39 个文件）==
-- 冗余（2）
   [WARNING] backend/apps/ai/tests.py:199  6 行代码重复出现于 backend/apps/ai/tests.py:414，可提取公共函数
   [WARNING] frontend/src/components/ai/AiExplainPanel.vue:77  6 行代码重复出现于 frontend/src/components/ai/AiQaPanel.vue:64，可提取公共函数
-- 结构完整性（1）
   [INFO] frontend/package.json:1  package.json 声明的 @element-plus/icons-vue 未被 src 引用，确认是否可移除
汇总：blocker 0 / warning 2 / info 1
```

| 类别 | blocker | warning | info | 处理 |
| --- | --- | --- | --- | --- |
| 敏感信息 | 0 | 0 | 0 | 无需处理；`.env` 未出现在 git 变更列表中（已被 `.gitignore` 忽略）；测试夹具仅用 `sk-` + 重复占位字母的虚构 Key |
| 调试残留 | 0 | 0 | 0 | 无 `print` 调试残留、无注释掉的死代码；日志统一 `logging.getLogger("studypath")` |
| 冗余 | 0 | 2 | 0 | 2 处 6 行重复均为测试负载拼装与两个独立 SSE 面板的流式回调收尾（属可解释警告，见第 2、5 节）；扫描发现的超长函数 `chat_stream` 已拆分为 `_iter_sse_lines` 与 `_parse_chunk_events`，超 120 字符行已全部折行清零 |
| 结构完整性 | 0 | 0 | 1 | info 为既有依赖 `@element-plus/icons-vue` 未被直接 import 的历史提示，非本次引入；本次新增的 `httpx/cryptography/openpyxl/pdfjs-dist` 全部已在 `requirements.txt` / `package.json` 精确钉版 |
| 代码规范 | 0 | 0 | 0 | 无行尾空白、无缩进混用；本次新增 Python 代码行宽已全部 ≤120 |

## 2. 人工复核：冗余

| 检查点 | 结论 | 说明 |
| --- | --- | --- |
| 是否重复造轮子（已有工具函数未复用） | 合格 | 复用了既有的 `BusinessException` 层次、`ok/envelope` 响应、`SysLog.record`、`public_or_owner_q`、`visible_questions_q`、`get_current_stage`、Admin 的 `PublicContentAdminMixin`；未按 HTML 示例覆盖 `request.js`，而是增量扩展原有封装 |
| 相近逻辑是否应合并 | 合格 | 4 家 OpenAI 兼容供应商共用同一个 `ChatClient`（差异只在 `AI_PROVIDERS` 配置）；Admin 词表导入与 API 导入共用 `parse_word_file` / `import_words_into_book`；剩余 2 处 6 行形似代码不强行抽抽象（避免耦合两个独立面板或测试场景） |
| 是否为「以后可能用到」写了多余抽象 | 合格 | 未引入 Agent 框架、未做 Function Calling、未建对话历史表、未加 `key_source` 多余字段（空密文即未接入） |
| 是否有只调用一次的中间层 | 合格 | `_load_grade_context` 将 5 步评阅前置校验从 `grade_essay` 拆出，使主流程函数保持在 60 行内；其余辅助函数职责清晰 |
| 删除的代码是否留下无人引用的残骸 | 合格 | 移除的旧 `AI_BASE_URL/AI_API_KEY/AI_MODEL/AI_TIMEOUT` 已全局确认无引用；顺带清掉 `config/urls.py` 原有未使用的 `envelope` 导入 |

## 3. 人工复核：结构完整性

| 检查点 | 结论 | 说明 |
| --- | --- | --- |
| 新增文件是否接入路由/注册表/依赖注入 | 已接入 | `apps/ai/urls.py` 已挂载进 `config/urls.py` 且在兜底 404 之前；8 个 AI 路由与 `/word-books/import-public` 均用 `resolve()` 实测成功；静态路径放在 `<int:pk>` 之前 |
| 依赖声明与 import 是否一致 | 一致 | `requirements.txt` 精确声明并已在 `.venv` 装好 `httpx==0.28.1`、`cryptography==44.0.0`、`openpyxl==3.1.5`；前端 `pdfjs-dist: 6.5.438`；后端对三者采用按需导入，未安装时不拖累其他接口启动 |
| 常量/错误码/文案是否成体系 | 合格 | 复用既有 29 个业务码中的 AI 4 码，未新增业务码；`explain` 的 `knowledge` 模式复用 `biz_type="explain"` |
| 分层是否被破坏（视图里写 SQL 等） | 未破坏 | 视图薄层，数据库与规则在 `services.py`，`prompts.py` 纯函数，外部 HTTP 在 `client.py` |
| 与开发文档是否一致 | 一致 | 开发文档 #27 原写 `el-dialog`，实施改用与项目 `Modal.vue` 一致的原生 `<dialog>`（规避原生预览弹窗 top-layer 遮挡与 ElMessageBox 被遮挡），文档已同步更新；其余契约一致 |

## 4. 人工复核：敏感信息

| 检查点 | 结论 | 说明 |
| --- | --- | --- |
| 日志是否打印手机号/身份证/密码/token | 无 | AI 日志只记 `uid/biz/rid/status/provider/model`；`ai_call_log` 只存用量与状态摘要；明文 Key 只在单次请求局部变量出现，不在实例上缓存 |
| 异常堆栈是否会暴露给前端 | 不暴露 | 业务异常走全局信封；`save_config` 捕获通用异常转固定文案 50002；SSE 生成器内兜底为 `event: error`；解密失败转 50201 `KEY_UNREADABLE` |
| 测试数据/夹具是否含真实个人信息 | 无 | 全部虚构用户名与占位 Key |
| `.env` 是否被提交、是否有 `.env.example` | 安全 | `git status --short` 无 `backend/.env`；`.env.example` 为不含 Key 的 BYOK 模板 |
| 前端构建产物是否含内部地址与密钥 | 安全 | 前端只请求同源 `/api/v1/ai/*`，模型 `base_url` 只在后端；`npm run build` 产物不含模型 Key |

## 5. 遗留问题与豁免

| 问题 | 严重度 | 为什么这次不修 | 谁跟进 / 何时修 |
| --- | --- | --- | --- |
| 自动扫描 2 处 6 行重复 warning（测试讲解负载、两个面板的 `onDone/onError` 收尾） | warning（低） | 两个独立面板各自只有 4 行状态收尾相似，抽工厂闭包反而降低可读性；测试字面量重复有利于单测自解释 | 后续若增加第三个流式面板再统一抽 composable |
| 豆包默认模型 ID `doubao-seed-2-2-turbo-261215` 沿用 HTML 方案，需用户火山方舟账号实际开通 | 外部依赖（低） | 白名单集中在 `settings.AI_PROVIDERS` 可一处改；上游 404 已映射为 `MODEL_UNAVAILABLE` 提示 | 用户使用豆包时按控制台模型 ID 调整 |
| 真实 Key 端到端出字联调未纳入自动测试 | 外部依赖（低） | 遵守「测试不使用真实 Key」安全规范 | 用户按下方手工路径在页面验收 |

## 6. 结论

- 质量门禁结论：**可提交**（无 blocker，2 处 warning 已给出豁免理由）。
- 本次未执行 `git commit/push`（团队流程要求提交信息先经你确认后再走 `team-git-commit`）。
- 本地手工验收路径（约 5 分钟）：
  1. 重启 PyCharm 后端 `runserver` 与前端 `npm run dev`（刷新浏览器）。
  2. 用 `student` 登录：顶栏出现灰色「AI 未接入」芯片 → 点击打开向导 → 第 2 步有「智谱 GLM 免费模型（长期 0 元）」与「DeepSeek 官方新户体验赠额」卡片，点「打开官网领 Key」跳官网领取 → 回到向导选对应供应商粘贴 Key → 「测试并保存」→ 芯片变绿。
  3. 随堂教室：上传一份带文字的 PDF → 资料行点「AI 讲解」或预览弹窗里点「AI 讲解 / AI 知识点总结」看逐字输出。
  4. 学测评估：练习卷交卷后简答题点「AI 评阅」看建议分与评语（总分不变），已交卷题目点「问 AI 这道题」多轮追问；错题本行点「问 AI」。
  5. 词书：生词本点「生成我的词书」；管理员 `admin` 登录后「词海拾贝」点「上传公共词书」传 `.xlsx/.csv`，用任意学段学生账号确认可见可学。

- [x] 可提交
- [ ] 需返工：
