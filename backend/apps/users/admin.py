"""用户域 Admin 注册。"""
from django.contrib import admin

from .models import User, UserSetting


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("id", "username", "nickname", "role", "edu_level", "is_active", "created_at")
    list_filter = ("role", "edu_level", "is_active")
    search_fields = ("username", "nickname")
    exclude = ("password",)
    readonly_fields = ("created_at", "updated_at", "last_login")


@admin.register(UserSetting)
class UserSettingAdmin(admin.ModelAdmin):
    list_display = ("id", "user_id", "weekly_goal_min", "remind_time", "notify_enabled")
