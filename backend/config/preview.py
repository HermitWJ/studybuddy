"""仅供本机预览使用，使用独立的数据文件与上传目录。"""
import os

from .settings import *  # noqa: F403

PREVIEW_DIR = BASE_DIR / ".preview"
# SQLite 没有行级锁。写事务开始时就申请写锁，避免两个读事务同时升级死锁。
# 并发测试也使用独立的文件库，共享内存库的表锁不会等待 busy timeout。
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": PREVIEW_DIR / "db.sqlite3",
        "OPTIONS": {"transaction_mode": "IMMEDIATE"},
        "TEST": {"NAME": str(PREVIEW_DIR / f"test_{os.getpid()}.sqlite3")},
    }
}
MEDIA_ROOT = PREVIEW_DIR / "media"
MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
DEBUG = True
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
LOGGING["handlers"]["console"]["level"] = "WARNING"
