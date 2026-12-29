# 学程学生端 · 开发文档

> 状态：已确认　|　日期：2026-12-29　|　用户确认方案

## 文件与流程
- App.vue、assets/theme.css、assets/main.css 统一材料、侧光、控件、导航、桌面布局和低动效回退。
- views/HomeView.vue 和 components/WeekAgenda.vue 读取现有 Pinia 的阶段、概览与课表。按北京时间日期计算周一到周日，点击仅改变本地选中日，跨天重置，阶段变更由父组件重建。
- utils/weeks.js 提供 teachingWeek(stage, date) 返回周数或空值，weekAgenda(stage, date, schedules) 返回七日课程，按星期和教学周过滤。courseCalendar 从 first_monday 起算，优先解析精确 weeks 集合，否则取 week_end。末日等于首周周一加上最后周数乘七减一天。没有排课时末日为空。lessonsForWeek(week, schedules) 直接按 inWeek 筛选，忽略旧阶段起止日期，未选择周次时返回完整排课。tests/agenda.test.js 回归。
- views/Classroom.vue 保留手动选周和无阶段引导，移除定位当周按钮。components/Exams.vue 加载期间清除旧题，用请求序号防止过期回写，失败允许重新读取。CourseReader.vue、ai/AiSetupWizard.vue 优化电脑端弹窗与批注区。
- 复用 api/request.js，读取请求到 Pinia 或组件。App.vue 新建阶段必选周一，Profile 显示已设置日期。WeekAgenda 通过 PUT 补录日期，保存成功后刷新当前阶段的显示。导入或删除排课后重新计算结束日，不写入旧的 end_date。
- 接口契约见同目录需求方案。apps/stages 的 CalendarSerializer 校验日期，StageSerializer 复用该校验。创建阶段时保存 first_monday，旧 start_date 与 end_date 独立保留。PUT 在事务内检查归属，锁定并复查归档状态，只更新 first_monday 与更新时间。
- config.preview 的 SQLite 事务采用 IMMEDIATE，申请写锁后再读取状态。并发测试使用按进程隔离的文件库，避免共享内存表锁立即失败。默认 MySQL 配置保持原样。

|失败|处理与展示|
|---|---|
|目标未设置、阶段日期不全|概览引导补录，随堂教室可直接按排课周次查看|
|网络或鉴权失败|沿用请求层刷新或提示，题目列表保留重试，不记录令牌或正文|
|不支持模糊、偏好减少动态|提高不透明度、关闭动效|

## 预览与回归兼容
- core/views.py 使用当前数据库的版本查询，health 返回实际 engine，保留原连接异常处理。
- apps/users/tests.py 使用 Django 外键元数据验证管理日志关联 users。apps/analytics/tests.py 检查引擎与版本。apps/courses/test_batch2.py 保留页面引用到批注验证结束，避免提前释放页面。
- apps/stages/tests.py 检查两个并发请求均成功，确认归档状态和专注记录，不通过捕获异常或跳过断言放宽要求。

## 发布与回退
无新增依赖。先备份目标库，在 backend 中使用目标环境运行 python manage.py migrate stages，应用 0002_stage_first_monday。预览环境加 --settings=config.preview。前后端同步发布，旧客户端未传周一会收到 400。使用原账号检查补录、切换阶段和跨周课程。
回退时同步恢复前后端版本，保留可空新列以避免丢失已录日期。若必须撤销迁移，先导出日期并备份，再回到 stages 0001。
