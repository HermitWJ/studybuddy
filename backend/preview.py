"""在同一个本地端口上提供 Vue 页面、Django 接口和预览数据。"""
import os
import subprocess
import sys
import webbrowser
from pathlib import Path
from urllib.request import urlopen

from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.core.management import call_command
from django.core.servers.basehttp import ThreadedWSGIServer, WSGIRequestHandler
from django.core.wsgi import get_wsgi_application
from django.urls import re_path
from django.views.static import serve
from dotenv import load_dotenv

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
DIST = FRONTEND / "dist"
load_dotenv(Path(__file__).resolve().with_name(".env"))
MODE = "sqlite" if "--sqlite" in sys.argv else os.getenv("STUDYPATH_DATABASE", "sqlite").lower()
if MODE not in {"mysql", "sqlite"}:
    raise RuntimeError("STUDYPATH_DATABASE 须为 mysql 或 sqlite")
ADDRESS = ("127.0.0.1", 5174 if MODE == "mysql" else 5173)
URL = f"http://127.0.0.1:{ADDRESS[1]}/"


def build_frontend():
    index = DIST / "index.html"
    sources = [FRONTEND / name for name in ("index.html", "vite.config.js", "package-lock.json")]
    for folder in ("src", "public"):
        sources.extend(path for path in (FRONTEND / folder).rglob("*") if path.is_file())
    if not index.exists() or any(path.stat().st_mtime > index.stat().st_mtime for path in sources):
        subprocess.run(["node", "node_modules/vite/bin/vite.js", "build"], cwd=FRONTEND, check=True)


def show_page():
    print(f"学程已启动　{URL}", flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(URL)


def main():
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings" if MODE == "mysql" else "config.preview"
    try:
        server = ThreadedWSGIServer(ADDRESS, WSGIRequestHandler, allow_reuse_address=False)
    except OSError:
        with urlopen(URL, timeout=15) as response:
            if response.headers.get("X-StudyPath-Database") != MODE:
                raise RuntimeError(f"{ADDRESS[1]} 已被其他程序或旧版本占用，请先核对运行窗口。")
        show_page()
        return

    with server:
        print("正在准备学程，请稍候…", flush=True)
        build_frontend()
        application = get_wsgi_application()
        from config.urls import urlpatterns
        from apps.users.models import User

        if MODE == "mysql":
            # MySQL 只核对迁移状态，不在启动时改表或写入示例账号。
            from django.db import connection
            from django.db.migrations.executor import MigrationExecutor

            executor = MigrationExecutor(connection)
            if executor.migration_plan(executor.loader.graph.leaf_nodes()):
                raise RuntimeError("MySQL 有待执行的迁移，请先备份再运行 manage.py migrate")
        else:
            call_command("migrate", interactive=False, verbosity=0)
            if not User.objects.exists():
                call_command("seed_base")
        print(f"当前数据库 {MODE}", flush=True)

        def frontend(request, path="index.html"):
            response = serve(request, path, document_root=DIST)
            response["X-StudyPath-Preview"] = "1"
            response["X-StudyPath-Database"] = MODE
            return response

        urlpatterns.extend([
            re_path(r"^(?P<path>assets/.+|alpine\.png|favicon\.svg)$", frontend),
            re_path(r"^[^./]*/?$", frontend),
        ])
        server.set_app(StaticFilesHandler(application))
        print("使用期间请保留此窗口，关闭窗口即可停止预览。")
        show_page()
        server.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
