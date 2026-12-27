"""公共应用配置。"""
from django.apps import AppConfig


class CommonConfig(AppConfig):
    """公共能力应用（审计日志与通用组件）。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.common"
    label = "common"
    verbose_name = "公共能力"
