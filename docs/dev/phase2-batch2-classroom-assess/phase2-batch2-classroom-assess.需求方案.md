# phase2-batch2-classroom-assess · 开发方案

> 状态：已确认　|　创建：2026-12-28　|　确认人：用户　|　确认时间：2026-12-28

<!-- 门禁：本状态改为「状态：已确认」后才允许进入开发文档编写与编码阶段。 -->

## 1. 需求与目标

### 1.1 一句话目标

让学生能通过 `.xls` 文件一键导入学期理论课表、在网页里直接翻看 PPT 图片或 PDF 页图并做打字笔记/荧光标注（支持多轮 AI 课件答疑并把 AI 结果存成笔记、把全部批注导出成 PDF 查阅）；同时让学生拥有可自建多本的错题本、并让 AI 根据课表、课件与提示词生成自测题库（预览勾选后入库、答题后 AI 批改并把错题加入指定错题本）。

### 1.2 场景与动机

| 用户/角色 | 场景 | 现在的做法（痛点） | 解决后 |
| --- | --- | --- | --- |
| 学生 | 开学录入本学期理论课表 | 只能一行行手动「添加排课」，无 `.xls` 导入 | 选学校 `.xls` 课表文件一键导入，自动建课程、报冲突与跳过明细 |
| 学生 | 看 PPT / PDF 课件做笔记与荧光标注 | PPT 只能下载；PDF 只能浏览器原生 iframe 看，无任何批注 API | PPT 自动出图片页、PDF 出页图；支持荧光笔拖拽高亮与打字笔记，自动按本人保存；可导出带批注 PDF 查阅 |
| 学生 | 看课件卡壳想问 AI，想把 AI 解释留作笔记 | 第一批已有讲解/总结，但只能复制，不能多轮追问也不能直接落成批注 | 阅读器右侧直接多轮「AI 课件答疑」（流式），回答可一键「存为笔记」到当前页批注 |
| 学生 | 错题想按科目/章节分几本整理 | 只有单一自动错题池，不能自建多本或手动归题 | 可建多本命名错题本（如「高数期末」「数据结构链表」），错题可一键加入一本或多本、移出 |
| 学生 | 想按课表课程/课件自动出自测题并批改 | 只能手工一道道录题；AI 出题完全缺失 | 勾选课程/课件 + 输入提示词让 AI 出题，预览勾选入库；交卷可一键 AI 评阅全部简答题，错题可加入指定错题本 |

### 1.3 验收标准

| # | 场景 | 输入/操作 | 期望结果 |
| --- | --- | --- | --- |
| 1 | `.xls` 课表导入 | 用户上传其真实样例格式（或标准模板）的 `.xls` 课表文件 | 自动解析出课程与上课时间并导入当前活跃阶段：不存在的课程自动创建；重复导入同一份不产生重复排课；时间冲突或格式非法行跳过并在响应 `report` 明细列出原因；前端展示「成功 N 条、跳过 M 条」明细并刷新课表视图 |
| 2 | 课表导入归属与权限 | A 登录导入带 `stage_id` 属于 B 的阶段 / 已归档阶段 / 传 `.txt` 文件 | 非本人阶段或已归档返回 40302/42201/40401，伪造扩展名返回 41501，不写入任何课程或排课 |
| 3 | PPT/PDF 页图展示 | 上传 `.pdf` 或 `.pptx` 课件 → 打开阅读器调 `/resources/<pk>/pages` | 返回 `{page_count, pages:[{page_no, url}]}` 且 PNG 图片可直接访问显示；重复打开命中缓存不重复转换；关联的 `course_id` 与返回的 `course_name` 一致；旧 `.ppt` 无 LibreOffice 时给出明确友好提示仍保留下载 |
| 4 | 打字笔记与荧光标注 | 用户在第 2 页新增一条打字笔记（含位置）与一条黄色荧光标注 → 重新打开页面 → 另一用户 B 打开同一公共课件 | 本人重开能完整回显两条批注的位置、颜色与内容；`PATCH`/`DELETE` 可编辑删除；用户 B 只能看到自己的批注列表（看不到 A 的）；B 尝试改/删 A 的批注返回 40302/40401；对不可见资源批注返回 40401 |
| 5 | 导出带批注的 PDF | 学生对 PDF 课件（或 PPTX 课件）做好批注 → 调 `/resources/<pk>/annotated-pdf` | 返回 `application/pdf` 二进制文件（非 JSON 信封），PyMuPDF 重新打开该导出 PDF 验证：页数与课件页数一致，页面含高亮图形/文本批注对象，内容含用户打字笔记文字（PPTX 导出 PDF 以讲义页图铺底再叠加批注，打开即可见批注） |
| 6 | 课件多轮 AI 答疑与存为笔记 | 在课件阅读器 AI 面板连续问两轮关于当前页/选段的问题 → 点「存为笔记」 | 扩展后的 `/ai/qa`（`resource_id + source_text` 分支）流式逐字回复并携带最近对话上下文；「存为笔记」调批注创建接口在第 N 页生成一条 `text` 类型批注且 `from_ai=True`，刷新后仍在 |
| 7 | 自建多本错题本与归档 | 用户创建「高数错题」「线代错题」两本 → 把自动错题池的同一道题同时加入这两本，再从「高数错题」移出 | 两本各计入该题 1 次（同本重复添加幂等跳过）；从高数本移出后线代本仍在、自动错题池 `WrongBook` 原记录仍在；非本人错题本操作返回 40401/40302；删除某本只删归类不删题目 |
| 8 | AI 生成题库（预览确认） | 传 `course_ids`（关联课表课程与课件）+ `resource_ids` + `prompt="侧重第三章"`, `count=3` 调 `/ai/generate-questions` | 上游收到的 system/user 提示词包含服务端查库得到的课件正文与课程课表上下文；模型返回的 JSON 数组经服务端逐题校验后，默认 `save=false` 只返回草稿不入库；用户前端勾选确认后调 `POST /questions/batch-create` 入库为本人 `owner_id=user.id, source="ai", status=1` 题目 |
| 9 | AI 生成题库容错与安全 | Mock 模型返回部分非法题（单选答案不在 options 内、缺题干、多选答案格式错）+ 1 条合法题 | 接口 200，返回合法草稿并如实返回 `dropped_count`；非本人或不可见 `resource_ids` 返回 40401；未配 AI Key 返回 50302 且不调上游；生成消耗记入 `ai_call_log`（`biz_type="gen_quiz"`）并计入日额度 |
| 10 | AI 批改错题入本 | 交卷含多道简答题的试卷 → 前端点「一键 AI 评阅简答题」→ 对某题点「加入错题本」 | 顺序调用 `/ai/essay-grade` 逐题回显建议分与评语（单题失败不阻断其余）；点击加入所选错题本册后，查询该册题目列表包含此简答题 |

## 2. 范围

### 2.1 本次要做（第二批）

- [ ] **课表 `.xls` 导入**：后端解析依赖 `xlrd`（旧 `.xls`）+ 已有 `openpyxl`（`.xlsx`）；独立解析模块 `apps/courses/timetable_parser.py`（按用户提供的真实样例文件定制合并单元格/列头/网格映射，并保留标准模板支持）；`POST /api/v1/schedules/import` 与 `GET /api/v1/schedules/import-template`（模板下载）；自动匹配/创建当前阶段 `Course`，冲突与非法行跳过并汇总报告；前端 `Classroom.vue` 课程表加「导入课表」按钮与导入报告弹窗。
- [ ] **课件页图在线阅读（PDF + PPTX）**：新增 `apps/courses/courseware.py`（页图渲染与文本提取缓存模块，存于 `media/courseware_pages/<resource_id>/` 下 `p{n}.png` 与 `meta.json`，懒生成 + 文件缓存，**不给 `Resource` 表加列**）；`GET /api/v1/resources/<pk>/pages` 返回页图 URL 列表；`GET /api/v1/resources/<pk>/text?page_no=N` 返回当前页文本；PDF 用 PyMuPDF 渲染页图与抽文本，`.pptx` 默认用纯 Python（`python-pptx` + `Pillow`）按文本框/图片位置绘制讲义页图，若本机检测到 LibreOffice（可选配置 `LIBREOFFICE_PATH` 或 PATH 中 `soffice`）则自动升级为 LibreOffice 高保真转 PDF 再渲染页图。`.ppt` 旧二进制格式在未装 LibreOffice 时返回明确业务提示并保留下载。
- [ ] **课件批注（打字笔记 + 荧光标注）**：扩展 `ResourceNote` 表结构（加 `user_id/note_type/color/rects/from_ai/updated_at` 与索引，当前表 0 行存量）；实现本人批注 CRUD 接口（资源可见性校验 + 坐标 `[0,1]` 校验）；前端升级 `Classroom.vue` 预览为统一「页图阅读器」组件 `CourseReader.vue`：翻页、页图自适应缩放、荧光笔选色拖拽高亮（支持跨行多矩形）、点击插打字便签与侧栏本页笔记列表、自动保存/编辑/删除；`resource_to_dict` 补 `course_name` 并在资料列表显示课程名（课件与课程关联展示补强）。
- [ ] **导出带批注 PDF**：`GET /api/v1/resources/<pk>/annotated-pdf` 用 PyMuPDF 实时把当前用户批注写入 PDF 返回下载/预览（PDF 原文件叠加高亮与文字批注；PPTX 用讲义页图铺底合成 PDF 后叠加批注），前端阅读器提供「导出带批注 PDF」下载按钮与「预览批注 PDF」功能。
- [ ] **课件多轮 AI 答疑 + AI 结果存批注**：扩展第一批已有 `POST /api/v1/ai/qa`：支持 `question_id`（原题目答疑，行为不变）或 `resource_id` + `context_text`（课件片段/整页答疑）二选一，校验资源可见性，复用 SSE 流式与额度；`prompts.py` 新增课件答疑模板；阅读器内嵌 AI 多轮对话抽屉（基于 `AiQaPanel` 扩展支持课件模式），AI 回答卡片带「存为本页笔记」按钮（调 `POST /resources/<pk>/notes` 写入 `text` 批注，`from_ai=True`）。
- [ ] **自建多本错题本**：新建 `WrongCollection`（错题本册）与 `WrongCollectionItem`（册内题目）两张表与 CRUD/归档接口；保留原 `WrongBook` 作为「全部错题（自动收集池）」与旧 `/api/v1/wrong-book` 接口完全不变；前端 `Exams.vue` 错题本 Tab 支持切换全部错题与各自建册、新建/重命名/删除册、把错题归档到一本或多本、从册内移出、按本内错题组卷重练（后端组卷或前端选题组卷复用既有 `POST /papers`）。
- [ ] **AI 生成题库与批改错题闭环**：`Question` 增加 `source` 列（`manual` 默认 / `ai` 生成）并支持题库列表 `source` 筛选；新增 `POST /api/v1/ai/generate-questions`（默认只返回校验后的预览草稿不入库）与 `POST /api/v1/questions/batch-create`（用户确认勾选后批量入本人私有题库）；`ai_call_log.biz_type` 枚举加 `gen_quiz`；`Exams.vue` 题库 Tab 加「AI 生成题库」入口（选课程/课件/提示词/题量 → 预览编辑勾选 → 确认入库）；`Paper.vue` 交卷后加「一键 AI 评阅简答题」与简答题卡「加入错题本」按钮。

### 2.2 明确不做（非目标）

- 不强制安装 LibreOffice / Microsoft Office（默认纯 Python 渲染；有 LibreOffice 自动增强）。旧二进制 `.ppt` 在无 LibreOffice 环境下不做原生解析（提示转 `.pptx` 或 PDF）。
- 不做复杂像素级 PPT 动画/ SmartArt 完整还原（纯 Python 讲义图以文字与内嵌图片可读为准）；有 LibreOffice 时可高保真。
- 不做整校所有教务系统通用课表智能识别（按用户提供的样例定制解析 + 标准模板兜底）。
- 不做公共共享批注（批注是每名学生私有的，学生之间互不可见，只有导出 PDF 可自己分享查阅）。
- 不改动自动错题池 `WrongBook` 表结构、不改变客观题判分与 `score_got` 总分口径；AI 生成题只入学生本人私有题库，不自动变成管理员公共题库。
- 不放宽题目/课件的学段隔离（仅第一批已确认放开的公共**词书**跨学段，本批不碰该规则）。

### 2.3 待定事项

| 事项 | 影响 | 谁决定 | 最晚决定时间 |
| --- | --- | --- | --- |
| **真实 `.xls` 课表样例文件路径** | 决定 `timetable_parser.py` 的单元格/列/周次解析映射规则；目前没有样例无法写死学校课表解析器（项目目录已搜索，暂未发现 `.xls`） | 用户 | 开发文档确认后、**课表解析编码前**必须提供（其他模块编码可先行） |
| PPT 纯 Python 讲义图的字体（中文黑体 `simhei.ttf` / 系统默认字体回退） | Windows 系统字体目录自带微软雅黑/黑体，Pillow 按路径加载即可，无需用户提供 | 技术负责人默认方案 | 开发文档直接写明，无需用户拍板 |

## 3. 现状与影响面

| 层 | 涉及文件 | 改动方式（新增/修改/删除） | 会不会破坏现有行为 |
| --- | --- | --- | --- |
| 数据模型 | `apps/courses/models.py` + 新迁移；`apps/exams/models.py` + 新迁移；`apps/ai/models.py`（仅 choices 微调） | `ResourceNote` 加字段与索引；新建 `WrongCollection` / `WrongCollectionItem`；`Question` 加 `source` 列；`AiCallLog.biz_type` choices 增加 `gen_quiz`（仅枚举文案，长度 16 不变） | 不破坏：`resource_note` 实测 0 行；`question.source` 默认 `manual`；旧 `WrongBook` 表完全不动 |
| 接口 | `apps/courses/views.py`、`serializers.py`、`services.py`、`urls_schedule.py`、`urls_resource.py`（或新增 `urls_note.py`）；`apps/exams/views.py`、`urls_wrong.py`（或新增 `urls_wrong_collection.py`）；`apps/ai/views.py`、`urls.py`、`services.py`、`serializers.py` | 新增课表导入/模板/资源页图/页文本/批注 CRUD/导出批注 PDF 路由；新增错题本册 6 组接口；`/ai/qa` 扩展二选一入参；新增 `/ai/generate-questions` 与 `/questions/batch-create` | 全部新路径均为无尾斜杠；`/questions/batch-create` 等静态段放在 `<int:pk>` 之前；旧接口路径与参数不变 |
| 业务逻辑 | `apps/courses/timetable_parser.py`（新增）、`apps/courses/courseware.py`（新增）、`apps/exams/services.py`（组卷支持错题本册可选参数）、`apps/ai/prompts.py` | 课表解析映射；PPTX/PDF 渲染与缓存；课件答疑与出题提示词；`from_collection_id` 可选参数支持按错题本册组卷 | 既有组卷（手动/随机/默认错题池）逻辑保持默认分支不变 |
| 前端页面/组件 | 新增 `frontend/src/components/CourseReader.vue`；修改 `Classroom.vue`、`Exams.vue`、`Paper.vue`、`api/request.js`（可选复用 `api.download`） | 统一阅读器（页图+批注+AI 答疑抽屉+导出 PDF）；课表导入弹窗；错题本册切换与归档；AI 生成题库弹窗与一键评阅 | 原资料上传/下载/编辑保留；原试卷作答锁逻辑保留 |
| 配置/部署 | `backend/requirements.txt` | 新增 `xlrd`、`PyMuPDF`、`python-pptx`、`Pillow` 精确版本 | 需用户在终端执行一次 pip install 命令（沙箱无法代写 `.venv`，本批一并提前给出） |

## 4. 接口契约

所有路径前缀 `/api/v1`、无尾斜杠，需学程 JWT；除标注二进制下载外均为统一 JSON 信封。

| 方法 | 路径 | 入参 | 出参（`data`） | 错误码 | 权限 |
| --- | --- | --- | --- | --- | --- |
| POST | `/schedules/import` | `multipart`：`file`（`.xls` 或 `.xlsx` ≤10MB）、`stage_id?`（缺省当前阶段） | `{stage_id, created, courses_created, skipped_duplicate, skipped_conflict, failed, errors:[{row, name, reason}]}` | 40001（空表/解析失败/超 500 条）；40301/40302（他人阶段）；40401（阶段不存在）；41501（非 xls/xlsx）；42201（阶段已归档）；41301（超大） | 阶段归属本人 |
| GET | `/schedules/import-template` | — | 二进制 `.xlsx` 下载（表头：课程名称/教师/星期/开始时间/结束时间/周次起/周次止/地点） | 401xx | 登录用户 |
| GET | `/resources/<pk>/pages` | — | `{page_count, file_type, cached: bool, pages:[{page_no, url}]}`；`.ppt` 无 LibreOffice 返回 40001 明确提示 | 40001（不支持转换的格式）、40401（资源不可见）、42201（源文件损坏无法解析） | 资源按原 `public_or_owner_q` 可见 |
| GET | `/resources/<pk>/text?page_no=N` | query `page_no`（默认 1） | `{resource_id, page_no, text}` | 40001（页码超出范围）/ 40401 | 同上 |
| GET | `/resources/<pk>/notes` | query `page_no?`（可选过滤页码） | 当前用户批注数组：`[{id, resource_id, page_no, note_type, content, color, rects, is_key, from_ai, created_at, updated_at}]` | 40401 | 只返回本人批注 |
| POST | `/resources/<pk>/notes` | `{page_no, note_type: "text"\|"highlight", content, color?, rects?: [[x,y,w,h],...], is_key?}` | 201 新建批注 dict | 40001（荧光批注缺 rects 或坐标越界/超长 content>2000）；40401 | 资源可见且归本人名下 |
| PATCH | `/resource-notes/<pk>` | `{content?, color?, rects?, is_key?}` | 批注 dict | 40001 / 40401（非本人或不存在） | 仅批注属主 |
| DELETE | `/resource-notes/<pk>` | — | `null` | 40401 | 仅批注属主 |
| GET | `/resources/<pk>/annotated-pdf` | — | 二进制 `application/pdf`（文件名 `<title>_批注.pdf`），内容为叠加当前用户全部批注后的 PDF | 40001（源文件不支持合成 PDF）/ 40401 | 资源可见；只合成自己的批注 |
| GET | `/wrong-collections` | — | 本人错题本数组：`[{id, title, description, question_count, created_at}]` | — | 本人 |
| POST | `/wrong-collections` | `{title(1~64), description?(≤255)}` | 201 错题本 dict（重名 40001 或 40901，统一用 40001「错题本名称已存在」） | 40001 | 本人 |
| PATCH | `/wrong-collections/<pk>` | `{title?, description?}` | 错题本 dict | 40001 / 40401 | 本人册 |
| DELETE | `/wrong-collections/<pk>` | — | `null`（级联删册内关联项，不删 `Question` 与 `WrongBook`） | 40401 | 本人册 |
| GET | `/wrong-collections/<pk>/questions` | query `is_mastered?`（可选） | 题目卡片数组（含 `question_id/stem/qtype/options/answer/analysis/added_at`，与错题列表风格一致） | 40401 | 本人册 |
| POST | `/wrong-collections/<pk>/items` | `{question_ids: int[] (1~100 个)}` | `{added: int, skipped: int}`（幂等跳过已在册内；不可见题目 id 跳过并计入 skipped 或拒绝？**取安全策略：过滤不可见题后入库，报告 skipped**） | 40001（数组空/超 100）/ 40401 | 本人册 + 题目对本人可见 |
| DELETE | `/wrong-collections/<pk>/items/<question_id>` | — | `null`（幂等；不存在也返回 200） | 40401（册非本人） | 本人册 |
| POST | `/ai/qa`（扩展） | 原 `{question_id, messages[]}` **或** `{resource_id, context_text?(≤4000), page_no?, messages[]}` | 原 SSE 帧协议不变 | 原错误码 + 40001（两者都没传或都传冲突/可见性 40401） | 题目或课件对本人可见 |
| POST | `/ai/generate-questions` | `{course_ids?: int[], resource_ids?: int[], course_id?: int, prompt?: string(≤1000), qtypes?: ["single","multiple","judge","blank","essay"], count?: int(默认5, 1~15), difficulty?: "easy"\|"medium"\|"hard"}` | 200 `{drafts: [题目草稿dict], dropped_count: int, context_chars: int}`（**默认不入库**） | 40001（上下文三件套全空或 qtypes 空）；40401（指定不可见课程/课件）；42902 / 50201 / 50302 / 50401 | 所选课程/课件须本人可见 |
| POST | `/questions/batch-create` | `{items: [单题dict] (1~30 个)}`（复用现有 `Question` 字段校验） | 201 `{created: int, questions: [...]}` | 40001（任一题不合法或超 30 题整批拒绝） | 全部入当前用户私有题库（忽略前端传 owner_id/status/source） |
| 复用 `POST /papers`（不改后端组卷接口） | 前端选中某错题本册后，直接取该册题目的 `question_ids` 调现有手动组卷 `{title, question_ids}` | 原手动组卷返回不变（每题分值按比例分摊总 100） | 原手动组卷错误码 | 本人可见题目 |

## 5. 数据模型变更

| 表/模型 | 字段 | 类型 | 可空 | 默认值 | 历史数据处理 |
| --- | --- | --- | --- | --- | --- |
| `resource_note`（`ResourceNote`） | 既有列 `resource_id, page_no, content, is_key, created_at` | 不变 | — | — | 当前表实测 **0 行**，无历史包袱 |
| | `user_id` | BIGINT | 否 | 迁移临时 default 0（表空不会写入） | 批注归属用户；加联合索引 `(user_id, resource_id, page_no)` 名 `idx_note_user_res` |
| | `note_type` | VARCHAR(16) | 否 | `'text'` | choices `text`（打字笔记）/`highlight`（荧光标注） |
| | `color` | VARCHAR(16) | 否 | `'#fde047'` | 荧光颜色或便签色 |
| | `rects` | JSON | 是 | `null` | 归一化坐标数组 `[[x,y,w,h], ...]`（相对页图宽高的 0~1 比例），打字便签用单矩形定位 |
| | `from_ai` | BOOLEAN | 否 | `False` | 标记是否由 AI 回答一键生成 |
| | `updated_at` | DATETIME(6) | 否 | `auto_now`（迁移生成 `preserve_default=False` 默认值） | — |
| `wrong_collection`（新 `WrongCollection`） | `id` / `user_id` / `title` / `description` / `created_at` / `updated_at` | 自增 PK / BIGINT / VARCHAR(64) / VARCHAR(255) / DATETIME | `title` 非空 | `description=''` | 唯一约束 `(user_id, title)` 名 `uk_wc_user_title` |
| `wrong_collection_item`（新 `WrongCollectionItem`） | `id` / `collection_id` / `user_id` / `question_id` / `created_at` | 自增 PK / BIGINT / BIGINT / BIGINT / DATETIME | 均非空 | — | 唯一约束 `(collection_id, question_id)` 名 `uk_wci_coll_q`；索引 `(user_id, question_id)`；遵循项目 BigInteger 软关联不加物理外键 |
| `question`（`Question`） | `source` | VARCHAR(16) | 否 | `'manual'` | choices `manual`（手动/一期导入）/ `ai`（AI 生成）；存量题目自动填 `manual` |
| `ai_call_log`（`AiCallLog`） | `biz_type` | VARCHAR(16) | 否 | 不变 | choices 增加 `('gen_quiz', 'AI 出题')`，字段长度 16 不变，既有行不受影响 |

## 6. 关键取舍

### 6.1 采用方案

- **页图阅读器统一 PDF 与 PPT，批注用归一化坐标存库、PyMuPDF 写回 PDF 导出**：
  - 预览不直接往浏览器里塞复杂 PDF 标注层，而是后端统一把每页渲染成 PNG（PDF 用 PyMuPDF 直接出图；PPTX 用纯 Python 讲义图或可选 LibreOffice 高保真出图），前端用 `<img>` + 绝对定位透明覆盖层画荧光框和笔记便签——实现简单、视觉稳定、荧光拖拽不依赖文本 DOM 选区（扫描版 PDF 也能荧光涂画！）。
  - `rects` 存 0~1 相对宽高比例，页面放大缩小或不同分辨率屏幕都不会错位。荧光 `content` 尽量同步存该行原文（调用后端页文本匹配近似覆盖文本，匹配不到就留空），方便复习和作为 AI 答疑上下文。
  - 导出 PDF 时：源是 PDF 就用 PyMuPDF 在原 PDF 页面上 `add_highlight_annot`/画半透明高亮矩形 + 插入打字文本（`insert_textbox`）生成真正的 PDF 批注层；源是 PPTX 就新建 PDF 页把讲义 PNG 铺底再叠加高亮与文字。两种来源导出的 PDF 用任意 PDF 阅读器打开都能看到批注，直接满足「批注必须在导出的 PDF 中，供学生查阅」。
- **页图与页文本缓存放文件系统 `meta.json`，不改 `Resource` 表**：首次请求 `/pages` 或 `/text` 时渲染全部页图并把 `{source_signature: 文件大小+修改时间, texts: [...]}` 存到 `media/courseware_pages/<resource_id>/meta.json`；后续访问直接读缓存；源文件替换（重新上传同 id 不常见，编辑仅改元数据不改文件）时通过大小/路径签名失效重建。缓存失败不写半成品（先写临时目录/先写文件再写 meta）。
- **课表导入「有效行入库 + 失败明细报告」，幂等去重**：一张 40 行的课表哪怕有 2 行冲突也不应整批导入失败。对完全相同的 `(course_id, weekday, start_time, end_time, week_start, week_end)` 已存在记录判定为重复跳过（保证重复导入同文件幂等）；与现有课表时间重叠（复用现有 `courses` 冲突检测逻辑）的判为 `skipped_conflict` 跳过并给原因。解析器 `timetable_parser.py` 单独隔离，拿到样例后只改映射函数不动接口和事务代码。
- **多本错题本用「册 + 关联项」两张新表，保留旧 `WrongBook` 自动池**：`WrongBook` 继续承担客观题答错自动入库与旧接口兼容，用户新建的多本册通过 `WrongCollectionItem` 关联 `question_id`（不加物理 FK，遵循项目约定），做到同一道题可进多本、移出册不影响自动池。
- **AI 出题「先预览草稿、确认再入库」**：AI 输出不稳定（幻觉、格式偏差、偶尔超纲），不直接写进题库。接口只返回经服务端规则过滤后的草稿 JSON 与剔除计数；用户在前端预览勾选/微调后调 `/questions/batch-create` 一次性事务入库为私有题（`source="ai"`），干净可控。
- **课件 AI 答疑复用 `/ai/qa` 二选一入参**：保留 `question_id` 老用法零回归，新增 `resource_id`（配可选 `context_text`）分支由后端校验课件可见性并拼装课件片段上下文，前端阅读器里直接得到多轮流式答疑，且 AI 回答一键写进当前页笔记。

### 6.2 备选方案与放弃理由

| 备选 | 优点 | 缺点 | 为什么不用 |
| --- | --- | --- | --- |
| 必须安装 LibreOffice 才能看 PPT | 转换版式最保真、可得到原样 PDF | 要求每位开发者/演示电脑装几百 MB 软件，部署与排错成本高；你本机当前也未安装 | 默认用纯 Python 讲义图零外部软件开箱即用；做成可选自动检测，以后装了 LibreOffice 自动切高保真 |
| 前端 pdf.js canvas 画 PDF 荧光，批注按像素坐标存 | 文本选区精确 | 扫描版 PDF 无文字层不能涂、DPR 缩放易错位、导出 PDF 时还要把像素再换算回 PDF pt | 统一页图 + 归一化比例坐标覆盖层，PDF 与 PPT 共用同一套交互与导出逻辑，扫描件也能涂 |
| 错题本把原 `WrongBook` 表加 `collection_id` 列 | 不加新表 | 同一道题无法同时属于多本错题本（`user_id+question_id` 唯一约束冲突），且破坏自动错题池 | 新建册 + 关联项两表，旧池保留，天然支持一题进多本 |
| AI 出题接口直接生成并写库 | 少一次前端确认调用 | 模型幻觉产生错题/格式错误直接污染题库，还要用户再去删 | 草稿预览确认后再批量入库 |

### 6.3 依赖与前置条件

- 后端新增依赖（编码阶段先请你在终端执行安装命令，我再钉精确版本进 `requirements.txt`；本次一次性把 4 个包给齐，避免中途再卡）：
  ```powershell
  E:\Desktop\stella\studybuddy\backend\.venv\Scripts\python.exe -m pip install "xlrd==2.0.1" "PyMuPDF>=1.24,<2.0" "python-pptx>=1.0,<2.0" "Pillow>=10,<12" -i https://pypi.tuna.tsinghua.edu.cn/simple
  ```
  （装好后按实际版本写精确 `==` 到 `requirements.txt`；沙箱无权代写 `.venv`。）
- 前端**无需新增依赖**（页图用普通 `<img>`，批注用 HTML/SVG 覆盖层，不再额外引预览库）。
- 用户提供真实 `.xls` 课表样例：放到项目根目录（例如 `E:\Desktop\stella\studybuddy\课表样例.xls`）并告知文件名。样例文件仅用于本地开发解析对照，**测试 fixture 在测试代码里按解析出的结构用 `xlrd`/代码构造或抽取脱敏测试数据，不把含真实姓名个人信息的大文件提交进 Git**（`.gitignore` 可加 `/*.xls` 临时忽略样例文件，保护隐私）。

## 7. 风险与应对

| 风险 | 触发条件 | 影响 | 应对 |
| --- | --- | --- | --- |
| 样例 `.xls` 合并单元格复杂导致解析错位 | 学校课表多级表头、跨行合并课程名与教室 | 课程或时间错位 | 编码前必须拿到样例先跑解析 dump 验证；合并单元格先按矩阵填充展开再按行列规则提取；导入报告列出每条解析结果供用户肉眼核对 |
| 中文文本在导出 PDF 里乱码/方框 | PyMuPDF `insert_textbox` 默认字体不含中文 | 导出的打字笔记中文变豆腐块 | 显式加载系统中文字体文件（Windows `C:\Windows\Fonts\msyh.ttc` 或 `simhei.ttf`，通过 `fitz.Font(fontfile=...)`）写入文字；找不到中文字体时回退记录并单测覆盖验证（单测环境 Windows 必有中文字体） |
| 大 PPTX/PDF 页图生成慢、占内存 | 课件 100+ 页、图片大 | 首次打开等待十几秒 | 限制页图最大边长（如 1600px，DPI 120）、懒加载 + 磁盘缓存；接口设置合理超时；失败清理临时页图不写 `meta.json` |
| 纯 Python PPTX 讲义图与原版式差异 | SmartArt、复杂母版背景、艺术字 | 排版观感与 PPT 软件不完全一致 | 文字与图片内容完整提取并按原坐标绘制保证可读性；界面提示「讲义图片预览（批注版）」并保留下载原 PPT 按钮；装了 LibreOffice 自动高保真 |
| 批注覆盖层拦截页面按钮或误触 | 便签图标与荧光框叠在一起 | 点不到下面的荧光或按钮 | 图层分层：荧光层 `pointer-events: none`，便签图标 `pointer-events: auto`；工具栏明确当前模式（浏览/荧光/笔记），切回「浏览」后覆盖层不拦截鼠标 |
| 模型出题 JSON 超长被截断或格式坏 | 一次要 15 道含解析的长题超过 `max_tokens` | JSON 解析失败全部丢弃 | 单次 `count` 上限 15（建议默认 5~8）、出题专用 `max_tokens`（如 3072）高于普通讲解；解析器支持截取 `[...]` 数组段与逐条容错（坏一条丢一条并计 `dropped_count`，全坏返回 50201 `BAD_OUTPUT` 让用户重试） |

## 8. 验证方式

1. 后端自动化：扩展 `apps/ai/tests.py`、`apps/courses/tests.py`（新建或追加）、`apps/exams/tests.py`，覆盖本方案第 1.3 节全部 10 条验收标准与九类测试矩阵；跑 `backend/.venv/Scripts/python.exe manage.py test` 全量绿，核心模块覆盖率 ≥80%。
2. 样例实测：用户提供真实 `.xls` 后先写一个只读解析 dump 脚本把前若干行解析结果打印出来给你核对，确认无误再入库；导入接口跑重复导入两次验证幂等不重复。
3. PDF 导出实证：单测里用 PyMuPDF 打开 `/annotated-pdf` 接口返回的字节流，断言页数、高亮 annot 数量和提取文本包含中文打字笔记内容（不能只断言 HTTP 200）。
4. 前端 `npm run build` 通过；在浏览器里用 `student` 实测上传 `.xls`、PPT/PDF 预览涂荧光打字、导出 PDF 打开核对、错题本多本归档、AI 出题预览入库、一键 AI 评阅（有真 Key 时）。
5. SOP `sop.py audit --diff` 无 blocker，四份文档齐全并收尾。

## 9. 工作量拆分

| # | 任务 | 预估 | 依赖 |
| --- | --- | --- | --- |
| 1 | 安装 `xlrd/PyMuPDF/python-pptx/Pillow` 并钉版本；`ResourceNote` 扩展、`WrongCollection/Item` 建表、`Question.source` 迁移并应用 | 0.5 天 | 用户执行一次 pip install |
| 2 | 课表导入：解析框架（先按标准模板写好）、样例解析器定制（等样例）、导入接口与报告、模板下载、前端导入弹窗 | 1 天 | 编码前拿到 `.xls` 样例 |
| 3 | 课件渲染缓存模块 `courseware.py` + `/pages`、`/text` 接口 + 前端 `CourseReader.vue` 页图阅读器 + `course_name` 关联展示 | 1 天 | #1 |
| 4 | 批注 CRUD 接口 + 阅读器荧光笔/打字便签交互 + `/annotated-pdf` 导出（含中文字体处理与字节级测试验证） | 1 天 | #3 |
| 5 | `/ai/qa` 扩展课件答疑 + 阅读器 AI 多轮答疑面板与「AI 结果存为笔记」 | 0.5 天 | #3 #4 |
| 6 | 多本错题本表/接口/前端册切换归档 + `from_collection_id` 组卷 | 1 天 | #1 |
| 7 | AI 生成题库（预览草稿 + 批量入库接口）+ `source` 筛选 + `Paper.vue` 一键评阅与简答错题入本 | 1 天 | #1、第一批 AI 底座 |
| 8 | 单测九类矩阵补全、覆盖率 ≥80%、`npm run build`、`sop.py audit`、文档收尾汇报 | 0.5 天 | #2~#7 |

## 10. 跳过记录

- 无（按 SOP 走方案确认 → 开发文档确认 → 编码两道门禁）。
