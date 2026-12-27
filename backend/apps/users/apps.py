"""users 应用配置。"""
from django.apps import AppConfig


class UsersConfig(AppConfig):
    """users 应用配置类。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.users"
    label = "users"
