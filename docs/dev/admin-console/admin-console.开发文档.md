# 管理中心 · 开发文档

> 状态：待确认

- router/index.js、App.vue、Login.vue、Profile.vue 增加单层路由 /manage，通过查询参数切换面板，兼容 preview.py，管理布局不加载学生业务列表。
- manage/Console.vue 在身份确认后创建工作区，服务状态由健康接口读取。页面按概览统计、用户与资源、运行日志、实验中心拆分。数据通过 api/request.js 获取，提交成功后重新加载，失败显示错误，不回退到示例数据。
- 登录 POST /api/v1/auth/login 返回 user.role；GET /api/v1/users/me 返回 user，失败沿用原认证处理并允许重试。GET /api/health 返回 db、media_writable、disk_usage，超时显示未知状态。后台 /admin/ 为独立 Django 会话。
- 管理员 API 在 backend/apps/common/manage_api.py。以当前数据库中的账号权限为准，沿用现有模型与存储。当前不提供执行 SQL、备份或恢复真实库的入口。
- 不增加依赖和环境变量。回退时撤回本次管理路由、入口与独立目录，重新构建。

## 管理 API
统一前缀 /api/v1/manage。需要启用的管理员登录。未登录或停用返回 401，学生返回 403，参数错误返回 400，私有资源或不存在记录返回 404，编辑版本过期返回 409。

|方法及路径|输入|响应|
|---|---|---|
|GET /dashboard|无|账号、公共资源、最近日志与调用摘要、近 30 天注册及打卡趋势|
|PATCH /users/{id}|role、is_active、edu_level、version|更新后的账号，禁止自我降权或停用|
|POST /resources/{kind}|title、detail、edu_level、status，按类型提供 words 或 file|新增公共资源|
|PUT /resources/{kind}/{id}|同上，另需 version|更新后的公共资源|
|POST /publish|ids 和 status|状态实际变化的资源，任一项失败全部回滚|

kind 为 book、question、file，列表标识格式为 kind:id。新增题目为简答题。其他题型答案由 Django 后台管理。词条按拼写新增或更新，保留旧词条及其学习记录。已上传课件只编辑元数据，替换需新建，避免已有批注错位。
写入和审计在同一事务内，失败清理新上传文件。前端在本地分页筛选，数据量扩大时建议迁移至服务端分页。config.preview 使用 backend/.preview/db.sqlite3。切换配置不会自动迁移数据。
