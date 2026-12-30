# StudyBuddy 前后端分离平台

Vue 3 (Vite) + Django REST Framework + MySQL 的基础工程，前后端各自独立启动，开箱可跑。

## 二期数据库升级

- [打开运行和恢复说明](docs/database/运行与恢复.md) · [模型、关系和字段](docs/database/数据模型核对.md) · [MySQL 结构快照](docs/database/表结构快照.sql) · [实测记录](docs/dev/db-integrity/db-integrity.测试记录.md)
- 正式业务代码在 `backend/apps/`。建表走 Django migrations，`core_task` 仅用于兼容旧示例。
- `backend/.env` 中 `STUDYPATH_DATABASE=mysql` 让双击入口连接本机 MySQL 并使用 5174。新克隆未配置时仍使用 5173 的独立 SQLite 预览。两者不会自动同步。
- 做实测时，双击本目录的 `双击打开学程.cmd`，用管理员账号打开 [本机 MySQL 实验室](http://127.0.0.1:5174/manage?view=lab)。确认页面显示“已连接 MySQL”，再选“数据库概况 → 读取结构”。若看到 SQLite 预览库，请检查启动目录、`backend/.env` 和旧标签页。切换端口后需要重新登录。
- 下文为原脚手架说明。二期接口优先查看 `backend/config/urls.py` 和各域 urls 文件。

## 目录结构

```
studybuddy/
├── backend/                 # Django 后端
│   ├── config/              # 全局配置（settings / urls / wsgi / asgi）
│   ├── core/                # 业务应用：健康检查 + 示例 Task CRUD
│   ├── .env                 # 本地环境变量（数据库密码等，不入库）
│   ├── .env.example         # 环境变量模板
│   ├── requirements.txt
│   └── manage.py
├── frontend/                # Vue 3 前端
│   ├── src/
│   │   ├── api/             # axios 实例与接口封装
│   │   ├── router/          # 路由
│   │   ├── stores/          # Pinia
│   │   └── views/           # 页面
│   └── vite.config.js       # 含 /api 开发代理
├── skills/                  # 团队 CodeBuddy 技能库（同步到 .codebuddy/skills/ 供 IDE 加载）
│   ├── README.md            # 技能管理规范：新增 / 修改 / 评审
│   ├── sync_skills.py       # 同步脚本：skills/ -> .codebuddy/skills/
│   └── team-git-commit/     # Git 提交规范技能：feat/<用户名>、rebase 最新 main、拦截推 main
└── README.md
```

## 环境版本

| 组件 | 版本 |
| --- | --- |
| Python | 3.11.10（`backend/.venv`，解释器位于 `C:\Users\Lenovo\AppData\Roaming\uv\python\cpython-3.11.10-windows-x86_64-none\python.exe`） |
| Django | 5.2 |
| MySQL | 8.4（库 `studybuddy`，utf8mb4） |
| Node.js | 24.x |
| Vue / Vite | 3.x / 8.x |

## 首次运行

```powershell
# 1) 后端环境变量（.env 不入库，需从模板复制后填入自己的数据库密码）
cd e:\Desktop\studybuddy\backend
Copy-Item .env.example .env

# 2) 安装依赖
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3) 建库 + 迁移（MySQL 中需先存在 studybuddy 库）
# 使用 bootstrap_migrate 同时兼容全新空库与已含旧脚手架 auth/admin 迁移的库（直接 migrate 也可用于全新库）
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS studybuddy DEFAULT CHARACTER SET utf8mb4;"
.\.venv\Scripts\python.exe manage.py bootstrap_migrate
```

前端只需 `npm install` 即可。

## 启动方式

### 1. 后端（http://127.0.0.1:8000）

```powershell
cd e:\Desktop\studybuddy\backend
.\.venv\Scripts\Activate.ps1        # 或直接使用 .\.venv\Scripts\python.exe
python manage.py runserver 127.0.0.1:8000
```

### 2. 前端（http://127.0.0.1:5173）

```powershell
cd e:\Desktop\studybuddy\frontend
npm run dev
```

浏览器打开 <http://127.0.0.1:5173> 即可，`/api` 请求会由 Vite 代理到后端，无跨域问题。

## 接口一览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health/` | 健康检查（含 MySQL 连接状态与版本） |
| GET | `/api/tasks/` | 任务列表（分页，20 条/页） |
| POST | `/api/tasks/` | 新增任务 `{"title": "..."}` |
| PATCH | `/api/tasks/{id}/` | 更新任务 |
| DELETE | `/api/tasks/{id}/` | 删除任务 |
| — | `/admin/` | Django 后台（需先建管理员） |

创建后台管理员：

```powershell
cd e:\Desktop\studybuddy\backend
.\.venv\Scripts\python.exe manage.py createsuperuser
```

## 数据库

已在本地 MySQL 中创建库 `studybuddy`（utf8mb4），并执行完全部迁移。
连接信息在 `backend/.env`：

```ini
DB_NAME=studybuddy
DB_USER=root
DB_PASSWORD=******
DB_HOST=127.0.0.1
DB_PORT=3306
```

模型改动后执行：

```powershell
.\.venv\Scripts\python.exe manage.py makemigrations
.\.venv\Scripts\python.exe manage.py bootstrap_migrate   # 或 manage.py migrate（旧脚手架库推荐前者）
```

## 镜像源（已配置）

| 工具 | 源 |
| --- | --- |
| npm | `https://registry.npmmirror.com` |
| pip | `https://pypi.tuna.tsinghua.edu.cn/simple`（写入 `%APPDATA%\pip\pip.ini`） |

## 生产构建

```powershell
cd e:\Desktop\studybuddy\frontend
npm run build          # 产物在 frontend/dist
```
