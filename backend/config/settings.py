"""Django 全局配置。"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(key: str, default: bool = False) -> bool:
    return os.getenv(key, str(default)).lower() in ("1", "true", "yes", "on")


SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "django-insecure-dev-only-key-change-me")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "*").split(",") if h.strip()]

AUTH_USER_MODEL = "users.User"
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
MEDIA_ROOT = BASE_DIR / "media"
MEDIA_ROOT.mkdir(exist_ok=True)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # 第三方
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt",
    # 本地脚手架示例（保留兼容旧首页）
    "core",
    # 按域拆分的正式业务应用
    "apps.common",
    "apps.users",
    "apps.stages",
    "apps.courses",
    "apps.tasks",
    "apps.vocab",
    "apps.exams",
    "apps.ai",
    "apps.analytics",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.common.middleware.RequestIdMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------- 数据库 MySQL
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.getenv("DB_NAME", "studybuddy"),
        "USER": os.getenv("DB_USER", "root"),
        "PASSWORD": os.getenv("DB_PASSWORD", ""),
        "HOST": os.getenv("DB_HOST", "127.0.0.1"),
        "PORT": os.getenv("DB_PORT", "3306"),
        "OPTIONS": {
            "charset": "utf8mb4",
            "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
        },
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ---------------------------------------------------------------- 国际化
LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------- 静态与媒体
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
DATA_UPLOAD_MAX_MEMORY_SIZE = 25 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
SECURE_CONTENT_TYPE_NOSNIFF = True
# 仅当直连来源属于受信任反向代理时才采纳 X-Real-IP / X-Forwarded-For
TRUSTED_PROXY_IPS = [
    ip.strip() for ip in os.getenv("TRUSTED_PROXY_IPS", "127.0.0.1,::1").split(",") if ip.strip()
]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------- 跨域
CORS_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS

# ---------------------------------------------------------------- 密码哈希与 DRF
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.BCryptPasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.common.auth.StudyPathJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
    "EXCEPTION_HANDLER": "apps.common.handler.custom_exception_handler",
    # 旧脚手架 core 接口沿用 DRF 原生 {count, results} 分页，新业务列表接口显式返回 ok(list)
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    # 允许接口使用 ?format=csv 业务参数（如报告导出），不被 DRF 内容协商截胡
    "FORMAT_QUERY_PARAM": None,
    "URL_FORMAT_OVERRIDE": None,
    "PAGE_SIZE": 20,
    "DATETIME_FORMAT": "%Y-%m-%d %H:%M:%S",
}

from datetime import timedelta  # noqa: E402

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=2),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# ---------------------------------------------------------------- AI 助学（二期 · BYOK · 多供应商白名单）
# 平台不存公共 Key；用户 Key 加密存于 user_ai_config，地址与模型只来自本白名单
AI_ENABLED = env_bool("AI_ENABLED", True)

AI_PROVIDERS = {
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com",
        "models": ["deepseek-chat"],
        "default_model": "deepseek-chat",
        "key_regex": r"^sk-[A-Za-z0-9_-]{16,128}$",
        "key_hint": "sk-...",
        "console_url": "https://platform.deepseek.com/api_keys",
        "extra_body": {},
        "free_tier_note": "官方新注册账号自动赠送体验额度（以控制台「额度中心」实际发放为准）",
    },
    "qwen": {
        "label": "通义千问（阿里云百炼）",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "models": ["qwen-plus", "qwen-flash"],
        "default_model": "qwen-plus",
        "key_regex": r"^sk-[A-Za-z0-9_-]{16,128}$",
        "key_hint": "sk-...",
        "console_url": "https://bailian.console.aliyun.com/",
        "extra_body": {"enable_thinking": False},
        "free_tier_note": "百炼新用户可按模型领取限时免费额度（注意地域以控制台为准）",
    },
    "doubao": {
        "label": "豆包（火山方舟）",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "models": ["doubao-seed-2-2-turbo-261215"],
        "default_model": "doubao-seed-2-2-turbo-261215",
        "key_regex": r"^[A-Za-z0-9._-]{16,128}$",
        "key_hint": "方舟 API Key（UUID 形态）",
        "console_url": "https://console.volcengine.com/ark",
        "extra_body": {"thinking": {"type": "disabled"}},
        "free_tier_note": "方舟每日协作奖励/新客资源包活动以火山引擎控制台为准，需先在控制台开通模型",
    },
    "zhipu": {
        "label": "智谱（免费模型）",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "models": ["glm-4-flash", "glm-4.7-flash"],
        "default_model": "glm-4-flash",
        "key_regex": r"^[A-Za-z0-9._-]{16,128}$",
        "key_hint": "智谱 API Key（含英文句点）",
        "console_url": "https://open.bigmodel.cn/",
        "extra_body": {},
        "free_tier_note": "GLM Flash 为官方长期免费模型，自行注册并创建 API Key 即可免费使用",
    },
}

AI_FREE_GUIDE = [
    {
        "title": "智谱 GLM 免费模型（长期 0 元）",
        "description": "国内直连、官方长期免费的 GLM Flash 模型。注册并登录后在控制台创建 API Key，回到本向导选择「智谱（免费模型）」粘贴即可。",
        "url": "https://open.bigmodel.cn/",
        "provider": "zhipu",
    },
    {
        "title": "DeepSeek 官方新户体验赠额",
        "description": "默认推荐供应商。在 DeepSeek 开放平台注册账号（新户体验赠额以官方当前活动为准）后创建 API Key，选择「DeepSeek」粘贴使用。",
        "url": "https://platform.deepseek.com/api_keys",
        "provider": "deepseek",
    },
]

AI_DAILY_QUOTA = int(os.getenv("AI_DAILY_QUOTA", "30"))
AI_MAX_INPUT_CHARS = 4000
AI_MAX_OUTPUT_TOKENS = int(os.getenv("AI_MAX_OUTPUT_TOKENS", "1024"))
AI_ESSAY_MAX_TOKENS = 512
AI_CONNECT_TIMEOUT = 5.0
AI_READ_TIMEOUT = float(os.getenv("AI_READ_TIMEOUT", "30"))
AI_STREAM_TOTAL_TIMEOUT = 120.0
AI_KEY_ENCRYPTION_SECRET = os.getenv("AI_KEY_ENCRYPTION_SECRET", "")
AI_GEN_MAX_INPUT_CHARS = 12000
AI_GEN_MAX_OUTPUT_TOKENS = 3072
LIBREOFFICE_PATH = os.getenv("LIBREOFFICE_PATH", "")

# ---------------------------------------------------------------- 日志
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "[{levelname}] {asctime} {name}: {message}", "style": "{"},
        "json": {"()": "apps.common.middleware.JsonLogFormatter"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
        "app_file": {
            "class": "apps.common.middleware.SafeTimedRotatingFileHandler",
            "filename": str(LOG_DIR / "app.log"),
            "when": "midnight",
            "backupCount": 14,
            "encoding": "utf-8",
            "formatter": "json",
        },
        "error_file": {
            "class": "apps.common.middleware.SafeTimedRotatingFileHandler",
            "filename": str(LOG_DIR / "error.log"),
            "when": "midnight",
            "backupCount": 14,
            "encoding": "utf-8",
            "level": "ERROR",
            "formatter": "json",
        },
    },
    "loggers": {
        "studypath": {"handlers": ["console", "app_file", "error_file"], "level": "INFO", "propagate": False},
    },
    "root": {"handlers": ["console", "app_file", "error_file"], "level": "INFO"},
}
