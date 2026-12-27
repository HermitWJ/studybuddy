# studypath-backend · 测试记录

> 状态：已确认　|　创建：2026-12-27　|　上游：[studypath-backend.开发文档.md](studypath-backend.开发文档.md)

## 1. 用例矩阵

| 类别 | 用例 | 测试文件::函数（示例代表） | 结果 |
| --- | --- | --- | --- |
| 正常路径 | 注册→自动建设置；登录签发 token/refresh；刷新 token；名片设置更新；阶段/目标/课程/课表/任务/资料/词书/题目 CRUD 与打勾；组卷判分；看板与 CSV 导出 | `apps/users/tests.py::test_注册成功自动创建设置且密码为bcrypt哈希`、`apps/exams/tests.py::test_自动判分正确率错题本首次计数为1及重复交卷42202`、`apps/courses/tests.py::CourseCrudCoverageTests` | 通过 |
| 边界值 | 分页 page=0 / page_size=0/101 / 非整数；weekday=0/1/7/8；时间首尾相接不冲突、周次首尾相交冲突；密码最短 5 位拒绝；target_score=-1；复习队列 limit 边界；20MB 恰好等于阈值通过、+1 拒绝；周/日统计边界 | `apps/common/tests.py::test_上传白名单与20MB临界边界`、`apps/courses/tests.py::test_课表时间冲突检测AC03与边界相交规则` | 通过 |
| 空值与类型 | 注册 username=None / 缺字段；任务 title="   " / priority="urgent"；word review mastery=None / 非法枚举；blank 作答 None；goal 缺省默认 0；无当前阶段时 overview 返回全零 stage_id=None、列表返回 [] | `apps/users/tests.py::test_密码过短或缺字段返回40001含field_errors`、`apps/analytics/tests.py::test_看板聚合阶段隔离与零值边界` | 通过 |
| 异常路径 | 交卷中途写错题表抛 IntegrityError 整体回滚（50001）；登录失败超限 429；错误刷新令牌 40102；CSV 非法月份 40001；无效专注状态暂停/结束 40001 | `apps/exams/tests.py::test_交卷中途写错题表异常整体回滚AC08` | 通过 |
| 权限 | 未登录 401/40101；过期/伪造 token 401/40102；越权访问他人阶段/课程/任务/试卷/资料 403/40302；修改删除公共词书/题库/资料 403/40302；不存在记录 404/40401 | `apps/common/tests.py::test_未携带令牌返回40101`、`apps/courses/tests.py`、`apps/tasks/tests.py::test_越权访问他人任务返回40302` | 通过 |
| 并发与幂等 | 重复打卡 40904 且库中仅 1 行；ORM 撞 `uk_user_date` 抛 IntegrityError；重复组卷 id 去重保持顺序；重复交卷 42202；专注未结束再开始 40001；seed_base 连续执行两次数据不重复 | `apps/stages/tests.py::test_打卡唯一性与幂等重复打卡40904` | 通过 |
| 安全 | SQL 注入用户名/密码登录失败且 ORM 参数化安全；XSS 字符串以 application/json 纯文本返回；路径穿越文件名 `../../evil.pdf` 被 UUID 重命名且不越目录；.exe 拒绝 41501、超限 41301；响应不含 password_hash/密码/堆栈；角色字段 role 只读不可自行提权 | `apps/users/tests.py::test_SQL注入型用户名不会绕过登录`、`apps/courses/tests.py::test_资料上传安全路径重命名与删除权限`、`apps/tasks/tests.py::test_XSS脚本字符串作为纯文本JSON返回` | 通过 |
| 数据一致性 | AC-08 回滚后 answer_record=0、paper 仍为 draft 且 score=None；暂存草稿后交卷合并作答且不撞唯一约束；自建词书删除清理单词与关联学习记录；公共词书下架后 user_word 保留；课程删除课表级联删、资料解绑保留 | `apps/exams/tests.py::test_空白卷42203与草稿暂存合并且不触发唯一约束冲突` | 通过 |
| 兼容 | 旧 `core` 5 个测试原样通过（`/api/health/` 响应结构、`/api/tasks/` CRUD 与 `{count, results}` 分页）；一期未开放 AI/搜索/打印接口返回 404/40402 | `core/tests.py`（全部通过）、`apps/analytics/tests.py::test_旧脚手架健康检查保持兼容且匿名可用` | 通过 |

## 2. 权限与安全专项

| 检查点 | 是否覆盖 | 用例 | 备注 |
| --- | --- | --- | --- |
| 未登录访问返回 401 | 是 | `test_未携带令牌返回40101`、`test_学生直接访问公开接口登录保护` | 40101 |
| 无权限角色返回 403 | 是 | `IsAdminRole` 已定义供三期/Admin 接口使用；一期学生角色校验与公共只读 40301/40302 已覆盖 | 一期无自研 `/admin/contents` 页面接口（三期范围） |
| 越权访问他人资源（IDOR） | 是 | 阶段、课程、课表、任务、资料、试卷、专注（`get_owned_object` / `owner_course` / 显式 user_id 校验） | 均返回 403/40302 |
| token 过期 / 伪造 | 是 | `test_过期令牌返回40102`、`test_伪造签名令牌返回40102` | 均 401/40102 |
| 入参注入（SQL/命令/路径） | 是 | SQL 注入登录、路径穿越上传文件名、month/date 参数格式正则校验 | 全部 ORM 参数化 |
| 输出转义（XSS） | 是 | XSS 任务标题测试，JSON 响应 Content-Type 正确 | 前端需默认文本插值渲染、禁 v-html |
| 响应/日志不含敏感字段 | 是 | `UserProfileSerializer` 不含 password；测试断言不含 `password_hash`、原始密码、异常堆栈 | 日志不记录请求体/Authorization/password |

## 3. 未覆盖项与理由

| 未覆盖内容 | 原因 | 补偿手段 | 谁跟进 |
| --- | --- | --- | --- |
| 真实多线程同时请求同一试卷交卷的线程级压测 | 单测已用 `select_for_update()` 行锁 + 状态校验 + `uk_paper_question_answer` 唯一约束双保险，TestCase 单连接下已验证重复交卷 42202 | 可用 `ab` / JMeter 在验收环境做 50 并发压测（需求非功能验收项） | 联调阶段验收 |
| 真实第三方 AI 调用 | 一期明确不接 AI、不暴露 AI 接口 | `ai_call_log` 表已建并通过模型写入测试 | 二期负责人 |

## 4. 覆盖率

测试工具 `coverage`（仅在本地 venv 安装用于测量，未加入运行时 `requirements.txt`）：
统计范围：`--source=apps --omit="apps/*/migrations/*,apps/*/admin.py,apps/*/tests.py,apps/*/test_utils.py"`，行覆盖率 66 用例通过下实测结果如下（分支覆盖率未单独启用 coverage 分支模式统计，表中如实标注「未统计」）：

| 范围 | 行覆盖率 | 分支覆盖率 | 门槛 | 是否达标 |
| --- | --- | --- | --- | --- |
| 核心业务 `services.py`（7 个域） | analytics 97%、stages 92%、exams 90%、users 90%、tasks 87%、vocab 85%、courses 81%（单模块均 ≥80%） | 未统计（本次以行覆盖率为口径） | 80% | 是 |
| 全部纳入统计的核心逻辑（含视图/序列化/模型/common） | TOTAL 88%（2337 语句，覆盖 2061） | 未统计 | 80% | 是 |

## 5. 执行记录

```text
$ ./backend/.venv/Scripts/python.exe skills/spec-dev-sop/scripts/sop.py test
探测到 1 个测试入口：
   [django-test] E:\Desktop\stella\studybuddy\backend\.venv\Scripts\python.exe manage.py test  (cwd=E:\Desktop\stella\studybuddy\backend)

===== 运行 django-test =====
   django-test 通过

全部通过。继续 audit 做质量体检。

（Django 子进程输出：Found 66 test(s). / System check identified no issues (0 silenced). / Ran 66 tests in ~17s / OK / Destroying test database for alias 'default'...）

# 注：必须用项目虚拟环境 Python 运行 sop.py；直接用系统 Python 3.13 会因未安装 Django 而失败。

# 真实开发库冒烟补充验证（非测试库，外层事务回滚）：
- GET /api/health -> 200 {code:0, data:{db:true, media_writable:true}}
- student / Student@123456 登录成功；公共词书 2 本各 10 词、公共资料 URL /media/public/cet4_intro.txt 正常
- admin / Admin@123456 通过 Django Admin session 登录，GET /admin/ 返回 200
- 公共词书 Admin 下架(2)→上架(1) action 成功，sys_log 新增 2 条 content_offline / content_publish 审计记录
```

## 6. 结论

66 个单元测试全部通过（含旧脚手架 5 个测试），9 类用例矩阵逐项有结论，核心服务层覆盖率全部超过 80%，安全用例无跳过。测试结论：**通过（状态：已确认）**。
