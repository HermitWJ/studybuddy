# 数据库加固开发说明
状态：按整体授权实施，已完成独立代码复核

|文件|责任|
|---|---|
|各域 models.py 和 migrations|原 ID 列保留，声明 FK、唯一性和 CHECK，历史卷题回填|
|courses、tasks、stages、exams 的 services.py 与 serializers.py|阶段隔离、关联删除、版本检查、周次与试题快照|
|ai/quota.py、services.py、quiz.py|短事务预占，调用后结算|
|common/admin.py、manage_api.py、lab.py|维护版本，管理员白名单实验|
|common/management/commands、preview.py、.env.example|历史导入、备份验证、启动模式|
|frontend/src/components/TaskList.vue、manage|提交版本、冲突反馈、双连接实验|
|各域测试及 frontend/tests|回归、权限、并发、备份|

流程。学生提交 → 序列化 → update_task(user_id, task_id, data) 在事务锁内核对 version → 保存并返回 Task。组卷冻结快照，交卷锁 paper 后写作答、错题、总分并一次提交。AI 在用户锁内预留，外部调用不持数据库锁。run_experiment(kind) 仅返回内建语句的匿名实测值。

|失败|响应与处理|
|---|---|
|越权或版本过期|403 或 409，保留原数据，提示刷新|
|业务参数错误|沿用已有校验异常和请求 ID|
|实验不可用|返回明确限制，不返回连接凭据或执行任意 SQL|
|迁移不兼容|停止发布，保留备份与原库|

使用 DB_NAME、DB_PORT、DB_HOST、DB_USER、DB_PASSWORD 及本地启动模式，保留 config.preview。回退时停止写入，先另存增量，再用改造前代码和匹配的 SQLite 副本或恢复到独立 MySQL 的备份，切换环境变量及 media。MySQL DDL 无跨步骤回滚保证，禁止直接覆盖原库。

## 设计取舍和实施边界

- 学生的课程、阶段、答卷、专注和批注经服务层写入。Django Admin 中个人学习记录仅供查看，公共内容允许按现有流程维护，个人所有者不能因删除用户变为 NULL。MySQL 直接删除受外键约束，课程解绑与批注级联由 Django 删除收集器在业务事务中执行。批注媒体在提交后清理，文件系统与数据库不构成同一个原子事务。
- 组卷的业务键为 (paper_id, question_id)，决定分值、题序和快照。一对多落实为子表外键，user_setting、goal 使用一对一，用户与单词通过 user_word 联系，试卷与题目通过 paper_question 联系，自建错题册与题目通过 wrong_collection_item 联系。日志的 target_id 根据 target_type 跨表解释，没有强行加单表外键。
- user_id → 用户属性，stage_id → user_id，course_id → stage_id。任务保留 user_id 和 stage_id 方便权限及阶段查询，复合外键限制错配。作答保留 user_id，但 paper_id → user_id 存在冗余，增加 (paper_id, user_id) 以及 (paper_id, question_id) 引用保证一致性。这些关系不能笼统宣称全部满足 BCNF。逐表最小依赖集需要依据实际语义另行论证。
- 用户偏好和 AI 配置与账号分表，降低不必要的读取。卷题快照冻结评分依据，保留 JSON 的试题选项和高亮坐标。调课按精确周次集合求交，暂未把 weeks 拆成独立周次表。当前数据量不足以支撑分区的额外复杂度，按用户和阶段过滤属于逻辑筛选，未实施水平分区。
- MySQL InnoDB 聚簇主键和 B+ 树二级索引配合使用。任务列表过滤用户、学期、状态并按期限排序，索引 idx_user_stage_status_due 覆盖这组前导条件。AI 配额按用户、状态和起始时间统计，使用 idx_ai_quota。联合索引兼顾等值、范围和顺序访问，未创建用户定义哈希索引。删除多余左前缀索引减少存储与写维护，频繁更新的字段避免逐个加索引。
- 当前阶段和未结束专注利用条件生成列及唯一约束实现每用户至多一条。提交试卷使用行锁，任务用版本号识别陈旧写入并在事务内锁行。管理员批量发布按记录校验版本，有一项冲突则整批回滚。旧客户端未提供版本时仍允许串行更新，无法识别打开页面时的陈旧内容。AI 在短事务中先预占，再在锁外调用服务。失败释放名额，进程异常退出时过期预占由下次请求清理。
- MySQL 单列外键由 Django 声明，13 条复合外键在 common/migrations/0005_consistent_pairs.py。SQLite 预览不执行这批 MySQL 专用 DDL。新增迁移不修改二期的历史迁移。变更复合外键列、索引、视图前必须同时核对该迁移和 backend/sql 下脚本。

## 维护入口

- 数据库结构与分组图见 [数据模型核对](../../database/数据模型核对.md) 和 [表结构快照](../../database/表结构快照.sql)。
- 原 SQLite 导入使用 common/management/commands/import_preview.py。备份和恢复验证使用 db_backup.py。操作方法见[运行与恢复](../../database/运行与恢复.md)。
- 运行 backend/sql/check_references.sql 可在 MySQL 中检查全部 62 条业务引用。本次返回空结果。新增外键后需同步更新这份检查清单。
- 管理接口在 common/manage_api.py，经 common/lab.py 执行固定任务。Vue 入口为 manage/Laboratory.vue 和 LiveLab.vue。kind 允许 schema、lost、dirty、repeat、phantom、index、recovery。实验使用同实例的专用 lab_sample 表和独立连接，共享业务服务器资源。实际全库恢复仅在另一实例上演练。
- 相比初始方案，额外收紧了旧后台个人记录写入，在 AI 日志增加 pending 状态替代再建一张日额度表。历史快照按升级时数据补齐，不能复原此前已经被覆盖的内容。

## 预览环境识别
沿用管理员仪表盘的权限校验和加载时机，返回 Django 的 database 厂商标识，不返回地址、库名或凭证。实验室只在本机的 SQLite 预览中提供跳转到 5174 的固定链接。远端部署提示使用相应服务，旧接口缺字段不推断连接类型，仍由实测接口校验。浏览器模拟始终可用。
