"""analytics 应用配置。"""
from django.apps import AppConfig


class AnalyticsConfig(AppConfig):
    """analytics 应用配置类。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.analytics"
    label = "analytics"
