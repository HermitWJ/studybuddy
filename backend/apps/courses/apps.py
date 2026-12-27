"""courses 应用配置。"""
from django.apps import AppConfig


class CoursesConfig(AppConfig):
    """courses 应用配置类。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.courses"
    label = "courses"
