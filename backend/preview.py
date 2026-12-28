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

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
DIST = FRONTEND / "dist"
ADDRESS = ("127.0.0.1", 5173)
URL = "http://127.0.0.1:5173/"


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
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.preview"
    try:
        server = ThreadedWSGIServer(ADDRESS, WSGIRequestHandler, allow_reuse_address=False)
    except OSError:
        with urlopen(URL, timeout=15) as response:
            if response.headers.get("X-StudyPath-Preview") != "1":
                raise RuntimeError("5173 端口已被其他程序占用，请关闭占用端口的程序再试。")
        show_page()
        return

    with server:
        print("正在准备学程，请稍候…", flush=True)
        build_frontend()
        application = get_wsgi_application()
        from config.urls import urlpatterns
        from apps.users.models import User

        call_command("migrate", interactive=False, verbosity=0)
        if not User.objects.exists():
            call_command("seed_base")

        def frontend(request, path="index.html"):
            response = serve(request, path, document_root=DIST)
            response["X-StudyPath-Preview"] = "1"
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
