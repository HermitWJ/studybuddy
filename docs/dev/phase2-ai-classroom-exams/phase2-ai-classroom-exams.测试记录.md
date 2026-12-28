# phase2-ai-classroom-exams · 测试记录

> 状态：已确认　|　创建：2026-12-28　|　确认人：技术负责人（SOP 单测门禁）　|　上游：[phase2-ai-classroom-exams.开发文档.md](phase2-ai-classroom-exams.开发文档.md)

## 1. 用例矩阵

| 类别 | 用例 | 测试文件::函数 | 结果 |
| --- | --- | --- | --- |
| 正常路径 | Fernet 加解密往返、掩码、各供应商 Key 格式；PUT 保存 Key 只回掩码；讲解（explain/knowledge）与答疑 SSE delta+done；评阅成功写 `ai_score`；配置启停；生词成书；CSV/XLSX 公共词书上传默认上架；公共词书跨学段学习；注册自动建默认空 Key 行 | `apps/ai/tests.py::test_T01_*`、`test_T02_*`、`test_T09_*`、`test_T16_*`、`test_T14_*`、`test_PATCH启停*`、`test_注册自动创建*`；`apps/vocab/tests.py::VocabPhase2Tests` 各正常用例；`apps/users/tests.py::UserAiDefaultConfigTests` | 通过 |
| 边界值 | 限额恰好第 N+1 次触发 42902（只计 success 不计 error）；讲解文本 4000/4001 字与空串；QA 历史 1~6 条 / 7 条 / 总 4000 字边界；评阅分数 99 裁剪到满分、-3 裁剪到 0、7.6 四舍五入 8；生词最多 500 条截断；词表去重跳过重复拼写 | `test_T07_*`、`test_输入超长*`、`test_T12_*`、`test_T13_*`、`test_从生词本生成*`、`test_管理员上传CSV*`、`test_按来源词书筛选生词*` | 通过 |
| 空值与类型 | `api_key` 缺失/空、`model` 空串取默认；QA messages 空数组；评阅 score 为 bool 或字符串拒绝解析、feedback 缺失返回 None；空词表、只有表头、缺释义词表行报错；`source_book_id` 为 null 走全部生词 | `test_T03_*`、`test_T12_*`、`test_T13_*`、`test_未填Key行测试连接*`、`test_管理员上传XLSX词表及非支持格式与坏行回滚`、`test_按来源词书筛选生词*` | 通过 |
| 异常路径 | 上游 401/402/404/429/400/500 全映射 50201+对应 reason；超时 50401 且非流式重试 1 次；SSE 上游中途超时返回 HTTP 200 + `event: error`；SSE 客户端 `gen.close()` 记 `CLIENT_ABORT`；密文损坏返回 50201 `KEY_UNREADABLE` 而非 500；`test_key` 网络错误/超时/坏 JSON 返回 ok=False；解密失败标记 `verify_status=failed` | `test_T10_*`、`test_T11_*`、`test_上游Key失效SSE*`、`test_解密失败*`、`test_客户端test_key*`、`test_客户端chat*`、`test_客户端chat_stream*`、`test_T15_*` | 通过 |
| 权限 | 匿名访问 AI 配置 40101；非管理员调公共词书导入返回 40301；他人私有资源 explain / 他人私有词书 / 非本人试卷 essay-grade 返回 40401（或旧规则 40302）且上游不被调用；公共词书学生改删返回 40302；下架/草稿公共词书全学段不可见；`UserAiConfig` 未注册 Django Admin | `test_未登录访问AI配置*`、`test_T08_*`、`test_评阅未交卷非简答与空作答*`、`test_公共词书跨学段可见但不可改删`、`test_下架公共词书全学段不可见`、`test_普通用户上传公共词书返回40301`、`test_管理员配置表未注册到DjangoAdmin` | 通过 |
| 并发与幂等 | 重复 `PUT` 同一行覆盖不新增行（切换 4 家供应商行数恒为 1）；`DELETE` 两次均返回 200 幂等；重名注册冲突 40901 整体回滚不产生额外 `UserAiConfig`；原有词书并发复习测试 `ReviewWordConcurrencyTests` 回归通过 | `test_T17_*`、`test_PATCH启停与DELETE幂等*`、`UserAiDefaultConfigTests`、既有 `ReviewWordConcurrencyTests` | 通过 |
| 安全 | 白名单外 `provider/model` 返回 40001 且响应不回显输入 Key；前端传 `base_url` 被忽略仍用服务端白名单；非 https 上游地址抛 `ImproperlyConfigured`；QA 禁止客户端 `system` 角色；响应/`SysLog`/`ai_call_log` 不含明文 Key 与密文；`follow_redirects=False`；AI 输出前端纯文本 `{{ }}` + `pre-wrap` 无 `v-html`；词表错误整单回滚不建半截数据；CSV 按纯文本存储 | `test_T03_*`、`test_T02_*`、`test_前端传入base_url参数被忽略`、`test_客户端base_url非https拒绝配置`、`test_T12_*`、`test_T16_*`、`test_管理员上传XLSX词表及非支持格式与坏行回滚` | 通过 |
| 数据一致性 | 评阅成功只写 `ai_score/ai_feedback`，`score_got` 保持 0 不变；评阅超时/Key 失败不写 `ai_score`；SSE 每条调用恰好写一条日志（成功写 `success` 含 usage、超时写 `timeout`、断开写 `CLIENT_ABORT`）；删除 Key 后历史 `ai_call_log` 保留；生词生成词书不修改原 `Word` 与 `UserWord` | `test_T09_*`、`test_T10_*`、`test_T11_*`、`test_T14_*`、`test_T15_*`、`test_PATCH启停*`、`test_从生词本生成我的词书复制快照不动原学习记录` | 通过 |
| 兼容 | `POST /word-books` 不带新参数的旧请求行为不变；`PATCH /word-books/<id>` 保持旧 `WordBookSerializer` 语义；旧 `AiCallLog` 记录迁移后默认 `provider="deepseek"`；未安装 AI 包前 Django 服务与其他接口仍可正常启动运行（延迟 import）；`request.js` 原导出与两参数调用签名不变 | `test_旧创建参数不带from_wrong_book时行为不变`、`test_存量无配置行用户GET配置无副作用返回默认态`、`AiTableTests` 及旧测试全量回归 | 通过 |

## 2. 权限与安全专项

| 检查点 | 是否覆盖 | 用例 | 备注 |
| --- | --- | --- | --- |
| 未登录访问返回 401 | 已覆盖 | `test_未登录访问AI配置接口返回401`（断言 HTTP 401 且业务码 40101） | JWT 认证全局 `IsAuthenticated` |
| 无权限角色返回 403 | 已覆盖 | `test_普通用户上传公共词书返回40301`（403/40301）、`test_公共词书跨学段可见但不可改删`（40302） | 后端硬校验，不依赖前端隐藏按钮 |
| 越权访问他人资源（IDOR） | 已覆盖 | `test_T08_他人私有课件越权返回40401`、`test_评阅未交卷非简答与空作答返回40001或40401` | AI 调用均发生在越权拦截之后不会执行 |
| 入参注入（SQL/命令/路径） | 已覆盖 | ORM 参数化查询、白名单 provider/model 枚举校验；词表文件名只做后缀判断，服务端不存储用户原始路径 | 未引入 shell / SQL 拼接 |
| 输出转义（XSS） | 已覆盖（代码核查 + 构建） | 所有 AI 文本渲染使用 Vue `{{ }}` 插值 + `white-space: pre-wrap`，全仓未使用 `v-html` 渲染 AI 输出 | 提示词内嵌防注入声明且服务端裁剪 |
| 响应/日志不含敏感字段 | 已覆盖 | `test_T02_*` 断言响应 JSON 不含 `TEST_KEY`、`api_key_cipher`、`base_url`，`SysLog.detail` 序列化不含明文 Key；`test_T01_*` 断言密文不含 `sk-` | 单测通过 |

## 3. 未覆盖项与理由

| 未覆盖内容 | 原因 | 补偿手段 | 谁跟进 |
| --- | --- | --- | --- |
| 真实模型供应商端到端真 Key 调用（真实 DeepSeek/千问/豆包/智谱 API 流式出字） | 按方案与 SOP 规范，测试代码不保存、不使用真实 Key，不访问外网 | 上游 HTTP 协议、状态码映射、SSE 分片解析均已用 Mock 单测覆盖；本地 8000 真实后端 HTTP 冒烟（登录、GET 配置）已跑通；留用户在页面向导粘贴自己领取的免费/自备 Key 做一次真机验收（见第 5 节手工步骤） | 用户（页面操作约 5 分钟） |

## 4. 覆盖率

使用 `.venv` 内已有的 `coverage` 对全量 141 个测试执行统计（`--source` 覆盖 `apps.ai` 及本次修改的 vocab/users 核心模块）：

| 范围 | 行覆盖率 | 分支覆盖率 | 门槛 | 是否达标 |
| --- | --- | --- | --- | --- |
| `apps/ai/client.py` | 93% | 未单独统计 | 80% | 是 |
| `apps/ai/crypto.py` | 91% | 未单独统计 | 80% | 是 |
| `apps/ai/services.py` | 89% | 未单独统计 | 80% | 是 |
| `apps/ai/quota.py` | 100% | 未单独统计 | 80% | 是 |
| `apps/ai/prompts.py` | 94% | 未单独统计 | 80% | 是 |
| `apps/ai/views.py` | 100% | 未单独统计 | 80% | 是 |
| `apps/vocab/services.py`（含原有复习等代码） | 86% | 未单独统计 | 80% | 是 |
| `apps/vocab/views.py` | 96% | 未单独统计 | 80% | 是 |
| `apps/users/services.py` | 90% | 未单独统计 | 80% | 是 |
| 上述核心文件合计 | **91%**（957 语句仅 88 未覆盖） | — | 80% | **达标** |

## 5. 执行记录

说明：`sop.py test --dry-run` 探测到的是系统解释器 `C:\Users\Lenovo\AppData\Local\Programs\Python\Python313\python.exe`（非项目虚拟环境），因此按项目约定统一使用 `backend/.venv/Scripts/python.exe` 执行测试：

```text
$ 包版本核对（用户在终端安装后）
httpx==0.28.1 / cryptography==44.0.0 / openpyxl==3.1.5

$ backend/.venv/Scripts/python.exe manage.py test -v 1   （cwd=backend，全量回归）
Ran 141 tests in 116.235s
OK

$ backend/.venv/Scripts/python.exe -m coverage run --source=apps.ai,... manage.py test -v 1
Ran 141 tests — OK
核心文件合计覆盖率 91%（覆盖后已删除 backend/.coverage 临时文件）

$ cd frontend && npm run build
✓ built in 1.74s

$ node（抽取前端 aiStream.js 中 drainSseFrames 纯函数做 CRLF 与跨分片断言）
SSE parser node assertions passed

$ 本地 8000 端口运行中后端冒烟（student/Student@123456 登录 → GET /api/v1/ai/config）
HTTP 200：configured=False, need_guide=True, provider=deepseek, providers=4, free_guide=2；
响应不含 base_url 与 api_key_cipher。

$ EXPLAIN SELECT COUNT(*) FROM ai_call_log WHERE user_id=1 AND status='success' AND created_at >= CURDATE();
type=ref, key=idx_user_biz_status_time, Extra='Using where; Using index'（覆盖索引计数，不回表）
```

## 6. 结论

- 141 个后端测试全部通过（含本次新增用例与全部一期回归测试），前端生产构建通过，核心代码覆盖率 91%，全部满足门禁要求。
- 状态：已确认。
