# phase2-batch2-classroom-assess · 开发文档

> 状态：已确认　|　创建：2026-12-28　|　确认人：用户　|　确认时间：2026-12-28
> 上游方案：[phase2-batch2-classroom-assess.需求方案.md](phase2-batch2-classroom-assess.需求方案.md)（已确认）

<!-- 门禁：本状态改为「状态：已确认」后才允许写业务代码。 -->

## 1. 文件级改动清单

| # | 文件路径 | 新增/修改/删除 | 职责 | 关键内容 |
| --- | --- | --- | --- | --- |
| 1 | `backend/requirements.txt` | 修改 | 声明第二批 4 个后端依赖 | 安装后按实际版本精确钉版：`xlrd==2.0.1`、`PyMuPDF==<安装版本>`、`python-pptx==<安装版本>`、`Pillow==<安装版本>` |
| 2 | `backend/apps/courses/models.py` | 修改 | 扩展 `ResourceNote` | 加 `user_id`（`default=0`）、`note_type`（`text`/`highlight` 默认 `text`）、`color`（默认 `#fde047`）、`rects`（JSONField `null=True`）、`from_ai`（默认 `False`）、`updated_at`（`auto_now=True`）；索引 `idx_note_user_res(user_id, resource_id, page_no)` |
| 3 | `backend/apps/courses/migrations/000X_resourcenote_user_fields.py` | 新增（`makemigrations` 生成） | 迁移 `resource_note` | 当前本地表 0 行，加列无历史包袱 |
| 4 | `backend/apps/courses/timetable_parser.py` | 新增 | 课表 `.xls` / `.xlsx` 解析（纯函数核心 + 薄文件读取） | 见第 3、4 节详细解析算法；把 Excel 读成二维字符串矩阵后纯函数解析，支持「学校大节网格格式」与「标准模板格式」自动识别；单测用纯矩阵测网格解析（脱敏样例数据）+ 真实 `.xlsx` 测读取入口 |
| 5 | `backend/apps/courses/services.py` | 修改 | 课表导入落库、资源课程名返回、资料可见性复用 | 新增 `import_schedule_rows(user_id, stage_id, rows)`、`import_schedule_file(user_id, stage_id, upload)`；`resource_to_dict` 增加 `course_name`；`visible_resource_or_404(user_id, edu_level, resource_id)` 供批注/页图/AI 共用 |
| 6 | `backend/apps/courses/courseware.py` | 新增 | 页图渲染、页文本提取与磁盘缓存、批注合成 PDF | `get_or_build_pages(resource)`、`get_page_text(resource, page_no)`、`get_resource_text(resource, max_chars)`、`build_annotated_pdf(resource, notes)`；PDF 用 PyMuPDF(`fitz`)，PPTX 无 LibreOffice 时用 `python-pptx`+`Pillow` 绘制讲义页图，有 `soffice`（PATH 或 `LIBREOFFICE_PATH`）则自动转 PDF 后渲染；源文件路径强制校验在 `MEDIA_ROOT` 内（防路径穿越） |
| 7 | `backend/apps/courses/serializers.py` | 修改 | 排课导入文件、批注入参校验 | `NoteCreateSerializer` / `NoteUpdateSerializer`（`note_type` 枚举、`content` ≤2000 字、`color` `#RRGGBB` 正则、`rects` 矩形数组每项 4 个 `[0,1]` 浮点数、`note_type=="highlight"` 时 `rects` 非空、总数 ≤20 个矩形/条） |
| 8 | `backend/apps/courses/views.py` + `urls_schedule.py` + `urls_resource.py` | 修改 | 课表导入/模板、页图/文本、批注 CRUD、批注 PDF 视图 | 批注放 `urls_resource.py`（`/resources/<pk>/notes`、`/resource-notes/<pk>` 静态与数字段无冲突）；`import-template` 与 `import` 放在 `urls_schedule.py` 的 `<int:pk>` 之前；导出 PDF 与模板下载用 Django `HttpResponse` 直接返回二进制（不经 DRF 渲染器改写）并带 RFC 5987 中文文件名头 |
| 9 | `backend/apps/exams/models.py` | 修改 | 错题本册与关联项模型 + 题目来源列 | 新增 `WrongCollection`（`db_table="wrong_collection"`，`uk_wc_user_title(user_id,title)`）与 `WrongCollectionItem`（`db_table="wrong_collection_item"`，`uk_wci_coll_q(collection_id,question_id)`、索引 `(user_id, question_id)`）；`Question` 加 `source`（`max_length=16`，choices `manual/ai`，默认 `manual`） |
| 10 | `backend/apps/exams/migrations/000X_...py` | 新增（`makemigrations` 生成） | 建两张错题本表 + `question.source` 列 | 存量题目 `source` 默认 `manual` |
| 11 | `backend/apps/exams/serializers.py` | 修改 | 错题本册入参、`source` 筛选、批量题目严格校验 | `WrongCollectionSerializer`（`title` 1~64 字、`description` ≤255 字）；`QuestionBatchItemSerializer`（严格规则：单选答案 1 字母且在 options 键内；多选答案逗号分隔字母全在键内且 ≥2 个；判断题 options 缺省补 `{"A":"正确","B":"错误"}` 且答案 A/B；填空/简答答案非空；`qtype` 合法枚举）——供批量入库与 AI 草稿过滤**共用一套校验** |
| 12 | `backend/apps/exams/wrong_collections.py` | 新增 | 错题本册业务服务 | 册 CRUD、批量加题（校验题目 `visible_questions_q` 可见，过滤不可见题计 `skipped`）、册内题目列表（含 `question` 详情、`is_mastered` 聚合）、移出题（幂等） |
| 13 | `backend/apps/exams/services.py` + `views.py` + `urls_wrong.py` + `urls_question.py` | 修改 | 视图与路由、题库 `source` 筛选与批量入库 | 新增 `batch_create_questions(user_id, edu_level, items)`（`@transaction.atomic` 全有或全无，强制 `owner_id=user_id, source="ai"` 或入参指定白名单 `manual/ai`、防伪造 `owner_id`）；`list_questions` 支持 `filters["source"]`；`create_question` 支持可选 `source="manual"` 参数；`question_to_dict` 返回 `source`；路由加 `/api/v1/wrong-collections...` 与 `/api/v1/questions/batch-create`（放 `<int:pk>` 之前） |
| 14 | `backend/apps/ai/models.py` + `migrations/000X_aicalllog_biz_choices.py` | 修改 + 新增迁移 | `AiCallLog.biz_type` choices 加 `("gen_quiz", "AI 出题")` | 长度 16 不变（`gen_quiz` 8 字符），仅 choices 元数据变更迁移，不改既有数据 |
| 15 | `backend/apps/ai/prompts.py` | 修改 | 课件片段答疑 + 出题提示词纯函数 | `build_resource_qa(*, course_name, resource_title, context_text, history)`（system 放课件片段与防注入声明，最近 6 条 user/assistant）；`build_generate_questions(*, context_text, course_name, prompt, qtypes, count, difficulty)`（要求只输出 JSON 数组、字段格式明确、不编造上下文外无依据的超纲题） |
| 16 | `backend/apps/ai/serializers.py` | 修改 | `/ai/qa` 二选一与出题入参校验 | `QaSerializer`：`question_id` 与 `resource_id` 均改为 `required=False`，`context_text` 可选 `max_length=4000`；`validate` 强制恰好传其中一个（都传或都不传 → 40001）；`GenerateQuestionsSerializer`（`course_ids≤10`、`resource_ids≤20`、`prompt≤1000`、`qtypes` 子集、`count` 1~15 默认 5、`difficulty` 枚举默认 `medium`；至少一项有效上下文——`course_ids/resource_ids/prompt` 不能全空） |
| 17 | `backend/apps/ai/quiz.py`（新增） + `services.py`（扩展 `_prepare` 支持自定义 max_tokens） | 新增 + 修改 | AI 出题预览生成与上下文拼装 | `generate_questions(user, params)`：查可见课程/课件 → 后端 `courseware.get_resource_text` 抽正文（拼课程课表星期时间摘要）截断到 `AI_GEN_MAX_INPUT_CHARS=12000` → `_prepare(user.id, "gen_quiz", rid)`（注意 `biz_type="gen_quiz"` ≤16 字符）→ `get_client(...).chat(..., max_tokens=settings.AI_GEN_MAX_OUTPUT_TOKENS)`（事务外！）→ 提取 JSON 数组 → 逐条用 `QuestionBatchItemSerializer` 校验，不合格剔除 → 记一条 `ai_call_log`（成功/超时/失败状态与 `_write_log` 一致）→ 返回 `{drafts, dropped_count, context_chars}`（不入题库）。`_prepare` 不变；`prepare_qa` 增加课件分支（`resource_id` 时校验 `Resource` `public_or_owner_q` 可见，从后端 `courseware` 缓存或 `context_text` 取片段文本拼 `build_resource_qa`，`biz_type` 仍记 `qa`） |
| 18 | `backend/apps/ai/views.py` + `urls.py` | 修改 | 新增 `/ai/generate-questions` 视图路由 | 复用 `_sse_response` 之外的普通 `ok` 信封；`ai_qa` 复用 `QaSerializer` 校验 |
| 19 | `backend/.env.example` / `backend/.env`（本地） | 修改 | 可选 LibreOffice 路径与出题上限说明 | 注释项 `LIBREOFFICE_PATH=`（空则自动找 PATH），其余放 `settings.py` 常量 |
| 20 | `frontend/src/utils/weeks.js`（新增） | 新增 | 周次表达式解析纯 JS 函数 | `parseWeekSet(expr)` 支持 `"1,3-12"` → Set；`formatWeekRange(item)` 优先显示 `item.weeks` 否则 `week_start–week_end` |
| 21 | `frontend/src/components/CourseReader.vue`（新增） | 新增 | 统一 PDF/PPT 页图阅读器 + 批注 + AI 课件答疑 + 导出批注 PDF | 详见第 2.2 节交互细节；所有 API 走封装；AI 答疑抽屉内置（基于多轮 `streamAi('qa', {resource_id, context_text, messages})`），AI 消息带「存为本页笔记」按钮 |
| 22 | `frontend/src/views/Classroom.vue` | 修改 | 课程表加「导入课表」、资料预览切换为 `CourseReader`、显示课程名、周次筛选支持 `weeks` 精确集合 | 导入弹窗选 `.xls/.xlsx` 与目标阶段（默认 `app.current.id`），展示导入报告；课表卡片周次文字用 `formatWeekRange(l)`、按周过滤用 `parseWeekSet(l.weeks)` |
| 23 | `frontend/src/components/Exams.vue` | 修改 | 错题本册切换与归档；题库 AI 生成入口与 `source` 筛选 | 错题本顶部册选择（全部错题 / 各册 / 新建 / 重命名 / 删除）；全部错题行加「加入错题本」弹窗（多选册批量加入）；题库工具栏加「AI 生成题库」按钮与弹窗（课程多选 + 课件多选 + 提示词 + 题量题型 → 生成草稿预览列表可编辑勾选 → 确认调 `/questions/batch-create` 入库），列表筛选加「AI 生成 / 手动」下拉 |
| 24 | `frontend/src/components/Paper.vue` | 修改 | 一键 AI 评阅全部简答题 + 简答错题加入错题本 | 交卷结果横幅在存在简答题时显示「一键 AI 评阅简答题」按钮（顺序调 `gradeEssay` 更新每题 `ai_score/ai_feedback`，显示进度 `评阅中 i/n`，单题失败记入汇总提示不中断）；每道简答题卡加「加入错题本」按钮（弹窗多选册调 `POST /wrong-collections/<id>/items {question_ids:[qid]}`） |
| 25 | 测试文件：`apps/courses/tests.py`、`apps/exams/tests.py`、`apps/ai/tests.py`（追加） | 修改 | 第二批九类矩阵测试 | 详见第 9 节 |

## 2. 关键流程

### 2.1 课表样例解析算法（`timetable_parser.py` 精确规则）

基于对用户真实样例 `学生个人课表_*.xls`（10 行 × 8 列、Sheet1）的实测结构：

1. **读文件成二维字符串矩阵** `read_sheet_matrix(upload) -> list[list[str]]`：
   - 后缀 `.xls`：用 `xlrd.open_workbook(file_contents=raw)` 取第一张非空 sheet，按 `cell.ctype` 把数字转整数字符串、文本去 `\r` 保留 `\n`；**合并单元格展开**：遍历 `sh.merged_cells`（rlo,rhi,clo,chi），把左上值填进覆盖区域所有格子（便于表头识别）。
   - 后缀 `.xlsx`：用 `openpyxl.load_workbook(io.BytesIO(raw), data_only=True)` 读第一张 sheet，合并单元格范围（`ws.merged_cells.ranges`）同样把左上角值展开填充到覆盖格。
   - 校验文件 ≤10MB、行数 ≤200、列数 ≤40。
2. **格式自动识别** `parse_timetable_matrix(grid) -> tuple[str|None, list[dict], list[dict]]`（返回 `(term_text, candidates, parse_errors)`，`term_text` 为表头中学年学期文本如 `"2025-2026-1"`，`parse_errors` 为单行解析失败明细 `[{row, weekday, reason}]`）：
   - **分支 A：标准模板（列式）**——前 8 行内某行包含 `"课程名称"`（或 `"课程名"`）与 `"星期"`：按该行的列头索引映射列：`课程名称`（必填）、`教师`、`星期`（支持 `周一/星期一/1/一` → 1~7）、`开始时间`、`结束时间`（`HH:MM` 或 Excel 小数时间转 HH:MM）、`周次起`（默认 1）、`周次止`（默认 16）、`周次`（可选原样字符串如 `"1,3-12"`）、`地点`。每行产出 1 个候选 dict。
   - **分支 B：学校「星期 × 大节」网格（样例格式）**：
     - 找表头行：前 10 行中包含 ≥3 个匹配 `星期[一二三四五六日天]|周[一二三四五六日天]` 单元格的行；提取 `weekday_cols: dict[col_idx, int]`（周一=1…周日=7）。
     - 提取学年学期：表头行之前文本里正则 `学年学期[：:]\s*([0-9\-]+)` 或 `\d{4}-\d{4}-\d` 提取写入 `term_text`（只作展示提示，不自动切换用户阶段）。
     - 遍历表头之后的行 `r`：取 `band_label = grid[r][0]`（第 0 列时间/节次标签），用正则 `(\d{1,2}:\d{2})\s*[-–—~]\s*(\d{1,2}:\d{2})` 提取 `(start_hhmm, end_hhmm)`；提取不到时间的非空标签行跳过（如底部 r09 备注行 col0 为空，自然跳过）。
     - 对每个 `(c, weekday)` 遍历 `weekday_cols`：单元格文本 `cell` 去空白后为空则跳过；**按空行切分课程块**：`blocks = re.split(r"\n\s*\n", cell.strip())`（实测一格内多个课程块之间有空行）。
     - 每个 block 内切行 `lines = [ln.strip() for ln in block.splitlines() if ln.strip()]`：
       - 找周次行索引 `wi`：正则 `r"^([\d,\-]+)\s*\(\s*\[?周\]?\s*\)(?:\[([\d\-]+)节\])?$"`（兼容 `1,3-12([周])[01-02节]`、`1([周])`）；找不到周次行则尝试 `[周]` 宽松匹配或抛「行格式无法识别」把该块记为错误明细（不中断整表）。
       - 周次表达式 `wexpr = lines[wi]` 中冒号前/括号前的 `1,3-12` 部分：解析为整数集合 `wset`（函数 `parse_week_set(expr) -> set[int]`，支持逗号分隔与 `-` 区间、忽略中文逗号统一替换为英文逗号；元素范围限制 `1~60`）。`week_start = min(wset)`，`week_end = max(wset)`，`weeks = canonical_weeks(wset)`（压缩连续区间为 `"1,3-12"` 格式，≤64 字符）。
       - 周次行之前的行 `pre = lines[:wi]`：若 `len(pre) >= 2`，`teacher = pre[-1][:64]`，`course_name = "".join(pre[:-1])[:100]`（这样 `体育3` + `(乒乓球20)` 合成 `体育3(乒乓球20)`，`大学物理(下)` 保持原名）；若 `len(pre) == 1`，`course_name = pre[0][:100]`、`teacher = ""`；若 `pre` 为空抛格式错误。
       - 周次行之后的行 `post = lines[wi+1:]`：非空行用 `" "` 连接成 `location`（≤100 字）。
       - 产出候选 `{course_name, teacher, weekday, start_time, end_time, week_start, week_end, weeks, location, _wset}`。
3. **合并同组候选（纯函数内合并）**：把 `course_name + teacher + weekday + start_time + end_time + location` 相同的多条候选合并成一条，`_wset` 取并集后重算 `week_start / week_end / weeks`（例如样例里概率论 `2([周])` 和 `3([周])` 两个块自动合并成 `weeks="2,3"` 一条；体育 5 个互不相交周次块合并为 `weeks="2-9,12,14-16"` 一条或少数几条，干净清爽）。
4. **单次解析候选上限 200 条**：超过返回 40001「单次最多解析导入 200 条排课」。

### 2.2 课表导入落库流程（`services.import_schedule_rows`）

```
入口校验：upload 扩展名 .xls/.xlsx（41501），大小 ≤10MB（41301）→ 读矩阵 + 纯函数解析（ValueError → ValidationError 40001）
stage = 指定 stage_id 或 get_current_stage(user_id, required=False)
  - stage 为 None → ValidationError("请先创建或选择学习阶段")（40001）
  - stage.user_id != user_id → NotFoundError("目标阶段不存在")（40401，防 IDOR 探测）
  - stage.status == "archived" → UnprocessableError("已归档阶段不可导入课表")（42201）

@transaction.atomic（内嵌 savepoint 包裹每一行插入，单行冲突只回滚 savepoint）：
  BEGIN
    锁 Stage 行 select_for_update 防并发导入
    预查本阶段已有 Course（按 name 建索引 map）与已有 ScheduleItem
    预查本阶段所有已有排课及同批已插入排课的 (weekday, start_time, end_time, week_set)
    对每条候选 row（按解析顺序）：
      1) course_name 为空 → failed+1，errors 追加原因，continue
      2) 在已有课程 map 找 course_name；找不到则创建 Course(stage_id, name, teacher, color 默认色) 计入 courses_created（幂等：同名复用不新建）
      3) 判重：若已有排课存在 course_id、weekday、start_time、end_time 相同且周次集合完全相同 → skipped_duplicate+1，continue
      4) 判冲突：若已有排课存在 weekday 相同、时间段重叠且【真实周次集合】交集非空（旧数据 weeks 为空时展开 range(week_start, week_end+1)）→ skipped_conflict+1，errors 写明与哪门课冲突，continue（课程若刚自动创建但一条没导入则清理掉空壳新课程，避免留下无用课程）
      5) 创建 ScheduleItem（写 weeks、week_start、week_end、location 等）→ created+1
  COMMIT
返回汇总报告 dict（含 term_text、stage_id、created、courses_created、skipped_duplicate、skipped_conflict、failed、errors 前 50 条）
```

> 注意：原手动 `add_schedule` 与 `_check_schedule_conflict` 保持原逻辑不动（保护旧测试）；只有新导入流程用精确周次集合判冲突。前端周视图筛选同步改为有 `weeks` 时按展开周次集合判断，避免非连续周误显示。

### 2.3 课件页图、批注与导出 PDF 流程

1. **页图缓存目录**：`Path(settings.MEDIA_ROOT).resolve() / "courseware_pages" / str(resource.id)`。源文件路径 `media_root / resource.file_path.lstrip("/")` resolve 后校验 `is_relative_to(media_root)`（防 DB 脏数据路径穿越）。
2. **`get_or_build_pages(resource)`**：
   - 缓存签名 `sig = f"{resource.file_path}|{resource.file_size}|{resource.updated_at.isoformat()}"`；若目录下 `meta.json` 存在且 `meta["signature"] == sig` 且所有 `p{i}.png` 存在 → 直接返回缓存（读 `meta["texts"]` 供 `/text`）。
   - 未命中 → 加简单进程内锁（`threading.Lock` 模块级字典按 resource.id）双检缓存后生成到临时子目录再原子替换：
     - `.pdf`：`fitz.open(src)` → 每页 `page.get_pixmap(dpi=110)` 存 `p{n}.png`（限制最长边 ≤1600px），`text = page.get_text("text")`。
     - `.pptx`：若有 LibreOffice（`LIBREOFFICE_PATH` 或 `shutil.which("soffice")`）→ `subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", tmpdir, src], shell=False, timeout=120, check=True, capture_output=True)` 生成临时 PDF 再按上面 PDF 流程渲染与抽文本；无 LibreOffice → 纯 Python `_render_pptx_pages(src, out_dir)`：
       - `Presentation(src)`；`scale = 1280 / prs.slide_width`（EMU 像素缩放比）。
       - 白底画布（若有纯色背景取背景色）；按 `slide.shapes` 顺序遍历：图片 shape 用 `Image.open(io.BytesIO(shape.image.blob)).convert("RGBA")` 按 `(w*scale, h*scale)` 缩放粘贴；文本 shape 提取每段文字与字号（`run.font.size.pt` 缺省 18pt → 像素字号 `int(pt * 12700 * scale)`）与颜色，用 `ImageFont.truetype` 加载 Windows 中文字体（`msyh.ttc` / `simhei.ttf`）按文本框宽度像素级折行绘制；同时把该页所有 shape 文本拼成 `page_text`。
     - `.ppt`：无 LibreOffice 抛 `ValidationError("旧版 .ppt 格式需要 LibreOffice 转换；请先用 PowerPoint/WPS 另存为 .pptx 或 PDF 后重新上传（原文件仍可下载）")`（40001 语义明确，原下载不受影响）。
     - 其他扩展名：40001「该格式暂不支持页图预览，请下载查看」。
     - 写完页图后写 `meta.json`（`{"signature": sig, "page_count": n, "texts": texts}`），再把 `p*.png` 放入正式目录（或整目录先写 `.tmp_<pid>` 后 `os.replace`/rename 目录确保原子性）。
3. **批注 CRUD**：`POST/GET /resources/<pk>/notes` 先查资源满足 `public_or_owner_q`（否则 40401）；POST 强制 `user_id=request.user.id`、`resource_id=pk`（忽略前端伪造字段）；`PATCH/DELETE /resource-notes/<pk>` 用 `ResourceNote.objects.filter(pk=pk, user_id=request.user.id)` 查不到抛 40401（不泄露他人批注是否存在）。`content`：打字笔记存正文，`highlight` 存选中原文（可空字符串）。
4. **导出带批注 PDF `build_annotated_pdf(resource, notes)`**（纯内存 BytesIO 返回）：
   - 源为 `.pdf`：打开原 PDF 得到 `doc`（按批注页码逐页处理）；源为 `.pptx`：确保页图已缓存，新建 `fitz.open()`，对每页 `page = doc.new_page(width=img_w, height=img_h); page.insert_image(page.rect, filename=str(png_path))`（把讲义页图铺为 PDF 底图）。
   - 按 `page_no` 分组当前用户批注，对每一页处理：
     - `highlight`：把每条 `rect` 按页面宽高换算成 `fitz.Rect(x0,y0,x1,y1)`，调用 `annot = page.add_highlight_annot(rects)`，`annot.set_colors(stroke=rgb_tuple(color))`，`annot.update(opacity=0.38)`（生成标准 PDF Highlight 批注对象！）。
     - `text`：位置 `(x0, y0)`（默认取 `rects[0]` 的 x,y，缺省 `(0.03, 0.1)`）；把中文文本按页宽折行后用内置中文 CJK 字体 `page.insert_font(fontname="china-s")` / `fitz.Font("china-s")` 写入浅色底框文本块（`insert_textbox`，`fontsize` 按页宽比例如 `max(9, min(13, W/85))`），保证打开 PDF **直接肉眼可见文字**（不是藏在批注图标里）；另外再 `page.add_text_annot(fitz.Point(x0*W, y0*H), note.content)` 附一份完整 PDF 便签批注对象（含完整文本）。
   - `pdf_bytes = doc.tobytes(garbage=4, deflate=True)`，`doc.close()`，视图返回 `HttpResponse(pdf_bytes, content_type="application/pdf")`，头 `Content-Disposition: inline; filename*=UTF-8''{urllib.parse.quote(filename)}`，文件名 `<课件标题>_我的批注.pdf`。
   - **前端必须用 axios（`api.download`）携带 JWT 请求 Blob**，不能用普通 `<a href>`（接口要 JWT，`<a>` 不会带 `Authorization` 头）；拿到 Blob 后：①「预览批注 PDF」用 `URL.createObjectURL(new Blob([blob], {type:'application/pdf'}))` 弹窗 iframe 展示；②「下载批注 PDF」动态建 `<a download>` 触发浏览器保存。课表模板下载同理走 `api.download`。

### 2.4 阅读器交互细节（`CourseReader.vue`）

- Props：`resource`（含 `id/title/file_type/course_id/course_name/url`）；emit `close`。
- 内部状态：`pages`（页图列表）、`pageNo`（当前页）、`mode`（`browse` 浏览 / `highlight` 荧光 / `note` 打字笔记）、`color`（荧光色板黄 `#fde047` / 绿 `#86efac` / 粉 `#fbcfe8` / 蓝 `#93c5fd`）、`notes`（本人该资源全部批注数组，本地缓存翻页直接过滤 `page_no === pageNo`）、侧栏显示本页笔记列表。
- 渲染：主区 `<div class="page-wrap" ref="wrapRef" @mousedown="onDragStart" @mousemove="onDragMove" @mouseup="onDragEnd" @click="onPageClick">` 内放 `<img :src="currentUrl" @load="onImgLoad">` + 绝对定位覆盖层：
  - 荧光框：`v-for` 当前页 `highlight` 批注的每个 `rect` → `<div class="hl-box" style="left:x%;top:y%;width:w%;height:h%;background:color">`（`pointer-events: none` 或仅标签可点，`mix-blend-mode: multiply` 高亮通透）；点击侧栏列表里的某条批注可高亮闪烁或删除。
  - 打字便签标记：当前页 `text` 批注在 `(x, y)` 位置渲染一个小圆点/便签按钮（`pointer-events: auto`，`@click.stop` 弹出/定位到侧栏编辑框，可编辑内容/删除）。
- 荧光拖拽：`mode==='highlight'` 时 `mousedown` 记录相对 `wrapRef` 归一化起点，`mousemove` 更新实时预览框，`mouseup` 得归一化矩形（宽/高太小 `<0.005` 忽略防误触）；调 `POST /resources/<id>/notes {page_no, note_type:'highlight', content:'', color, rects:[rect]}`，成功把返回项 push 进 `notes`（多行连续涂抹支持继续画多条或选「框选区域加入已有高亮」——简化为每次拖拽生成一条独立荧光记录，侧栏可删，清晰简单）。
- 打字笔记：点击页面上某位置（仅 `mode==='note'` 触发，`@mousedown` 拖拽冲突用 `click` 与位移阈值区分）→ 在侧栏顶部弹出「新建笔记」输入框（带当前坐标）→ 点保存或按 Ctrl+Enter 提交 `POST notes`（`note_type:'text', content, rects:[[x,y,0.36,0.05]]`）；侧栏列表每条笔记支持行内编辑（textarea + 保存 PATCH）与删除（DELETE，前端就地移除，不用 ElMessageBox）。
- AI 面板：工具栏「AI 讲解 / 知识点总结 / AI 课件答疑」：
  - 讲解/总结：点击先 `GET /resources/<id>/text?page_no=` 取当前页文本，打开 `AiExplainPanel`（复用第一批组件，`loadText` 传后端 `/text` 接口函数，比前端 pdfjs 更稳），其结果支持复制（保存为批注在阅读器内手动粘贴或直接给 `AiExplainPanel` 新增可选 `saveNote` 回调 prop —— 最小侵入：给 `AiExplainPanel` 加可选 prop `onSaveNote: Function`，提供时多一个「存为笔记」按钮调用它保存当前 `answer`）。
  - AI 课件答疑：右侧内嵌多轮对话区（可直接复用/扩展 `AiQaPanel` 支持可选 `resourceId` 与 `contextText` props —— 当传 `resourceId` 时不传 `question_id` 改传 `{resource_id, context_text: 当前页文本, messages}`，每条 assistant 回答下显示「存为本页笔记」按钮 emit `save-note(text)`，由 `CourseReader` 接住调 `POST notes` 创建 `from_ai=True` 批注！）。改动集中在 `AiQaPanel` 扩展 props，逻辑统一不重复写聊天组件。

## 3. 数据结构与类型

- 批注对象 `NoteDict`：
  ```text
  { id, resource_id, page_no, note_type: "text"|"highlight", content, color,
    rects: [[x, y, w, h] (0~1 float)], is_key, from_ai, created_at, updated_at }
  ```
- 错题本册 `CollectionDict`：`{ id, title, description, question_count, created_at }`；册内题目项复用错题列表样式：`{ id: item_id, question_id, question: {...question_to_dict}, is_mastered (聚合自 WrongBook 若存在，默认 False), added_at }`。
- AI 出题预览 `GenerateQuestionsResult`：
  ```text
  { drafts: [{ qtype, stem, options, answer, analysis, difficulty, chapter, course_id }],
    dropped_count: int, context_chars: int }
  ```
- `Question` 序列化 `question_to_dict` 增加 `"source": q.source`（`"manual"` / `"ai"`）。

## 4. 新增/修改的函数签名

| 位置 | 签名 | 职责 | 抛出的异常 |
| --- | --- | --- | --- |
| `courses/timetable_parser.py` | `parse_week_set(expr: str) -> set[int]` / `canonical_weeks(wset: set[int]) -> str` | 解析 `"1,3-12"` 周次集合与反向压缩字符串（空集报错） | `ValueError`（非法字符或超出 1~60） |
| | `read_sheet_matrix(raw: bytes, ext: str) -> list[list[str]]` | `.xls`（xlrd）/`.xlsx`（openpyxl）读矩阵并展开合并单元格 | `ValidationError`（文件损坏/空 sheet/超限） |
| | `parse_timetable_matrix(grid: list[list[str]]) -> tuple[str \| None, list[dict], list[dict]]` | 纯函数识别标准模板或样例网格并返回 `(term_text, candidates, parse_errors)`（含合并同组周次块） | `ValidationError`（未识别到星期表头/候选为空/超 200 条） |
| `courses/services.py` | `import_schedule_file(user_id: int, stage_id: int \| None, upload) -> dict` / `_import_schedule_rows_atomic(user_id, stage, candidates, parse_errors) -> dict` | 文件校验、阶段权限与状态校验、自动建课/按精确周次集合去重/跨课程冲突检测与汇总报告（事务 + 逐行 savepoint，清理未引用新空壳课程） | `UnsupportedFileError / PayloadTooLargeError / ValidationError / NotFoundError / UnprocessableError` |
| | `visible_resource_or_404(user_id: int, edu_level: str, resource_id: int) -> Resource` | 按 `public_or_owner_q` 取资源，不可见 40401 | `NotFoundError` |
| | `course_name_map(course_ids) -> dict[int, str]` 或内联查询 | 给 `resource_to_dict` 批量补 `course_name`（列表避免 N+1 查询，在列表组装处批量 map） | — |
| `courses/courseware.py` | `get_or_build_pages(resource: Resource) -> dict` | 懒生成/读取页图缓存，返回 `{page_count, texts, urls:[...], cached: bool}` | `ValidationError`（格式不支持/损坏）；内部异常不泄露服务器绝对路径 |
| | `get_page_text(resource: Resource, page_no: int) -> str` | 取单页文本（先走缓存） | `ValidationError`（页码越界） |
| | `get_resource_text(resource: Resource, max_chars: int = 12000) -> str` | 拼接前若干页文本用于 AI 出题/答疑上下文并截断 | 同 `get_or_build_pages` |
| | `build_annotated_pdf(resource: Resource, notes: list[ResourceNote]) -> bytes` | 合成带高亮与中文打字批注的 PDF 字节流 | `ValidationError`（源不可合成 PDF） |
| `courses` 批注 service（放 `services.py`） | `create_note(user_id, resource, data) -> ResourceNote` / `update_note(user_id, pk, data) -> ResourceNote` / `delete_note(user_id, pk) -> None` / `list_notes(user_id, resource, page_no=None)` | 本人批注增删改查 | `ValidationError / NotFoundError` |
| `exams/wrong_collections.py` | `list_collections(user_id) -> list[dict]` / `create_collection(user_id, data) -> dict` / `update_collection(user_id, pk, data) -> dict` / `delete_collection(user_id, pk) -> None` | 错题本册 CRUD（重名检查抛 `ValidationError("错题本名称已存在")`） | `ValidationError / NotFoundError` |
| | `add_items_to_collection(user_id, edu_level, collection_id, question_ids) -> dict` / `remove_item_from_collection(user_id, collection_id, question_id) -> None` | 批量归档（可见性过滤、唯一约束防并发重复用 `get_or_create` 或捕获 IntegrityError 计 skipped）与移出 | `NotFoundError`（册非本人） |
| | `list_collection_questions(user_id, collection_id, is_mastered=None) -> list[dict]` | 册内题目详情列表（关联查询 `WrongBook.is_mastered` 附带掌握状态） | `NotFoundError` |
| `exams/services.py` | `batch_create_questions(user_id: int, edu_level: str, items: list[dict], source: str = "ai") -> list[dict]` | `@transaction.atomic` 整批校验+入库（`owner_id=user_id, source=source, status=1`） | `ValidationError / DRF ValidationError` |
| `ai/quiz.py` | `generate_questions(user, params: dict, request_id: str) -> dict` | 组装课程课表+课件上下文（截断到 `AI_GEN_MAX_INPUT_CHARS`）、调 `get_client.chat`、用 `QuestionBatchItemSerializer` 过滤草稿、记 `ai_call_log`（biz_type `gen_quiz`） | `ValidationError / NotFoundError / Ai*`（预检错误） |
| `ai/prompts.py` | `build_resource_qa(*, course_name, resource_title, context_text, history) -> list[dict]` / `build_generate_questions(*, context_text, course_name, prompt, qtypes, count, difficulty) -> list[dict]` | 纯函数提示词构建 | 无 |

## 5. 错误处理

| 失败分支 | HTTP/业务码 | 日志级别与内容 | 用户看到什么 |
| --- | --- | --- | --- |
| 上传非 `.xls/.xlsx` 或文件 >10MB / 20MB | 41501 / 41301 | warning（rid，不记原文件名中的敏感个人信息，记扩展名与大小） | 「仅支持 .xls / .xlsx 课表文件」「文件大小不能超过 10MB」 |
| `.xls` 损坏、未识别到星期表头、无有效课程块 | 400 / 40001 | warning（解析器错误摘要） | 「无法识别的课表格式，请下载标准模板或检查文件」 |
| 导入目标阶段非本人 / 已归档 | 40401 / 42201 | warning | 不泄露他人阶段存在性；已归档提示不可写入 |
| 导入部分行冲突 / 重复 / 格式异常 | HTTP 201 或 200 整体成功（导入报告区分） | info 汇总（created/skipped 计数） | 报告弹窗列出「成功 N 条、自动建课 M 门、重复跳过 X 条、冲突跳过 Y 条、失败 Z 条」及逐条原因 |
| 资源不可见时访问页图/文本/批注/导出 PDF | 404 / 40401 | warning | 「资源不存在或不可见」 |
| 旧 `.ppt` 无 LibreOffice 调 `/pages` | 400 / 40001 | info | 阅读器内展示「请另存为 .pptx 或 PDF」提示与原文件下载按钮 |
| 导出 PDF 源文件损坏或缺页图 | 422 / 42201 或 400 / 40001 | warning（含 rid） | 「原文件解析失败，请尝试下载原课件」 |
| 批注参数非法（highlight 无 rects、坐标不在 0~1、content 超 2000） | 400 / 40001（field_errors） | warning | 阅读器内联红字提示，草稿文字不清空 |
| 操作他人批注 / 错题本册 / 册外越权 | 404 / 40401 | warning | 资源不存在（不暴露他人私有数据） |
| 错题本重名 / 批量加题数超 100 / 批量建题超 30 | 400 / 40001 | warning | 「错题本名称已存在」「单次数量超限」 |
| AI 生成题：上下文全空、全部草稿非法（dropped 后 drafts 为空） | 前者 40001；后者 502 / 50201 `reason=BAD_OUTPUT` | warning（`ai_call_log` 记 error，不耗日额度） | 「AI 本次生成的题目格式不合格，请调整提示词重试」，不污染题库 |
| AI 生成题超时/上游失败/未配 Key | 50401 / 50201 / 50302 | 按第一批 `_write_log` 规则记 timeout/error，不计额度 | 复用既有 AI 提示与「去配置 AI」入口 |

## 6. 配置项

| 变量名 | 默认值 | 缺失时行为 | 写进 `.env.example` |
| --- | --- | --- | --- |
| `LIBREOFFICE_PATH` | `""`（settings 常量 `os.getenv("LIBREOFFICE_PATH", "")`） | 自动 `shutil.which("soffice")`；找不到则走纯 Python PPTX 讲义图，`.ppt` 提示转换格式 | 是（注释或空值） |

`settings.py` 常量（无需写 `.env`）：
- `AI_GEN_MAX_INPUT_CHARS = 12000`、`AI_GEN_MAX_OUTPUT_TOKENS = 3072`（出题专用输入输出预算，不影响讲解的 4000/1024）。
- `TIMETABLE_MAX_BYTES = 10 * 1024 * 1024`（课表 10MB 上限，写在 `timetable_parser.py` 常量）、`MAX_IMPORT_SCHEDULE_ROWS = 200`、`MAX_COURSEWARE_EDGE_PX = 1600`。

## 7. 数据迁移与兼容

1. 依赖安装：请用户在终端先跑以下命令（沙箱无法写 `.venv`）：
   `E:\Desktop\stella\studybuddy\backend\.venv\Scripts\python.exe -m pip install "xlrd==2.0.1" "PyMuPDF>=1.24,<2.0" "python-pptx>=1.0,<2.0" "Pillow>=10,<12" -i https://pypi.tuna.tsinghua.edu.cn/simple`
   编码第一步先核对实际安装版本写回 `requirements.txt`。
2. 迁移执行：`makemigrations courses exams ai`（预计 3 个迁移文件：courses 的 `resource_note` 扩展、exams 的错题本两表+`question.source`、ai 的 `biz_type` choices 元数据更新），随后 `python manage.py bootstrap_migrate` 应用到本地库；`resource_note` 当前 0 行，`user_id` 默认 0 只是兜底，业务代码永远写真实 `user.id`。
3. 老接口与数据兼容：
   - `/api/v1/wrong-book` 两个老路由、自动错题池 `WrongBook` 表和写入逻辑完全不动。
   - `add_schedule` 手动加课冲突规则不动；仅新导入走精确周次集合冲突。
   - `/ai/qa` 传 `question_id` 的旧调用完全不变；新课件分支只在传 `resource_id` 时触发（二选一校验）。
   - `resource_to_dict` 新增 `course_name` 字段为纯增量；`question_to_dict` 新增 `source` 为纯增量。
   - `AiQaPanel` 新增 props 均可选（`resourceId`、`contextText`、`showSaveNote`），第一批在 Paper/Exams 中的题目答疑用法零变化；`AiExplainPanel` 新增可选 `onSaveNote` prop，第一批用法零变化。

## 8. 回滚方案

- 页图缓存目录 `media/courseware_pages/` 是纯缓存，删除不影响原课件文件与数据库；回滚代码后直接删掉该目录即可清理磁盘。
- 若错题本功能异常：前端隐藏「错题本册」相关入口即可继续使用旧「全部错题」自动池；数据库回滚代码不影响旧 `WrongBook` 数据。需要回退表结构时执行 `migrate exams <上一个迁移>` 与 `migrate courses <上一个迁移>`（注意会删除新建错题本册、关联项、批注新增列中的数据，回滚前提醒用户）。
- AI 生成题批量入库的题目可用题库列表筛选「AI 生成」后由用户自行逐条删除；或后端提供按 `source=ai` 由用户本人确认删除（不做静默删题脚本）。

## 9. 单测计划

| 测试文件 | 覆盖的函数/流程 | 主要用例（九类矩阵） |
| --- | --- | --- |
| `backend/apps/courses/test_batch2.py`（独立新文件，保持旧 `tests.py` 不动） | `parse_week_set` / `canonical_weeks` / `parse_timetable_matrix` / `import_schedule_file` / 页图接口 / 批注 CRUD / 导出 PDF | 正常：按脱敏的样例矩阵（多课程块 `体育3(乒乓球20)`、不连续周 `1,3-12`、副标题合并）解析出预期课程与周次集合；标准模板 `.xlsx` 导入；PDF 课件页图生成（用 PyMuPDF 在测试里现造一个 2 页含中文文本的 PDF 存到测试 MEDIA_ROOT）与缓存命中；打字/荧光批注 CRUD；导出 PDF 用 `fitz.open(stream=..., filetype="pdf")` 重开验证页数、highlight annot 存在、提取文本含打字笔记中文。边界：周次 `1,1`、60 周、跨 60 报错、空块、拖拽 1px 忽略、rects 坐标 0 和 1 合法而 -0.01/1.1 报 40001。异常：伪造 `.xls` 损坏字节报 40001、损坏 PDF 报业务错、`.ppt` 无 soffice 报 40001。权限：越权改他人批注 40401、他人资源批注/页图/导出 40401、他人 `stage_id` 导入 40401、归档阶段 42201、非 xls/xlsx 41501。幂等与并发：同文件连导两次第二次 `created=0, skipped_duplicate>0`、不新建重复 Course；批注重复提交各自独立行。安全：伪造 `file_path="../../.env"` 的 Resource 页图请求被拦截（`is_relative_to` 校验）；响应不含服务器绝对磁盘路径。数据一致性：坏行导入不留下空壳新课程（验证清理逻辑）。兼容：原课程/资料/排课旧测试全过。 |
| `backend/apps/exams/test_batch2.py`（独立新文件 `WrongCollectionTests` / `QuestionBatchCreateTests`） | 错题本册 CRUD、批量加题/移出、`Question.source` 与批量入库 | 正常（建两本册、同一题同时进两本、移出一本另一本与自动池不受影响、册内列表含题干与 `is_mastered`、按 `question_ids` 用现有接口按册组卷成功）；边界（1 个题、100 题上限）；异常（含不可见题 id 被跳过计入 skipped、重名创建 40001）；权限（他人册读改删全 40401、非本人题不会通过可见性过滤混进错题本）；并发与幂等（重复批量加同一批题第二次 `added=0` 靠唯一约束不重复）；安全（伪造 `owner_id` 字段无效）；数据一致性（删除册后题目与自动池数据仍在、只删关联表行）；兼容（旧 `/wrong-book` 列表与 toggle-mastered 不变）。 |
| `backend/apps/ai/test_batch2.py`（独立新文件） | `/ai/qa` 课件分支、`/ai/generate-questions`、`/questions/batch-create` | 正常（传 `question_id` 老逻辑不变；传 `resource_id + context_text` 走课件 SSE 且 `biz_type="qa"`；Mock `chat` 返回 4 条草稿其中 1 条单选答案不在 options、1 条缺答案 → 200 返回 2 条合法草稿 `dropped_count=2` 且未入库，`ai_call_log` 记一条 `gen_quiz` success；前端调 `/questions/batch-create` 保存 2 条后入库为本人私有 `source="ai"` 且列表 `?source=ai` 能筛出）；边界（count=1 与 15、上下文截断长度上限 `context_chars<=12000`、1~30 条批量入库边界）；空值与类型（`question_id` 与 `resource_id` 都传或都不传 → 40001；`course_ids/resource_ids/prompt` 全空 → 40001；`qtypes` 空数组 → 40001）；异常（上游 `AiTimeoutError` → 50401 且日志 timeout 不耗额度；Mock `chat` 返回非 JSON → 50201 `BAD_OUTPUT` 且不写 `question` 表）；权限（他人私有 `resource_id` 用于出题或答疑 40401 且不调上游；匿名批量入库 401）；安全（批量入库强制 `owner_id=request.user.id`，忽略伪造 `owner_id/status`）；数据一致性（批量入库含 1 条非法题整批回滚 0 新增）；兼容（Paper 原交卷与 `essay-grade` 测试全过）。 |

前端验证：`npm run build` 通过；`weeks.js` 的 `parseWeekSet` 与 `formatWeekRange` 用 node 做纯函数断言（兼容 `"1,3-12"`、`"2,12"`、空串回退）。
