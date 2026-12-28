"""仅供本机预览使用，使用独立的数据文件与上传目录。"""
from .settings import *  # noqa: F403

PREVIEW_DIR = BASE_DIR / ".preview"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": PREVIEW_DIR / "db.sqlite3"}}
MEDIA_ROOT = PREVIEW_DIR / "media"
MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
DEBUG = True
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
LOGGING["handlers"]["console"]["level"] = "WARNING"
