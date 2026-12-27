"""ai 应用配置。"""
from django.apps import AppConfig


class AiConfig(AppConfig):
    """ai 应用配置类。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.ai"
    label = "ai"
