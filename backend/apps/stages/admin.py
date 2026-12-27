"""阶段域 Admin 注册。"""
from django.contrib import admin

from .models import CheckIn, Goal, Stage


@admin.register(Stage)
class StageAdmin(admin.ModelAdmin):
    list_display = ("id", "user_id", "name", "grade", "semester", "status", "is_current")
    list_filter = ("status", "is_current")


@admin.register(Goal)
class GoalAdmin(admin.ModelAdmin):
    list_display = ("id", "stage_id", "target_score", "weekly_minutes", "vocab_goal")


@admin.register(CheckIn)
class CheckInAdmin(admin.ModelAdmin):
    list_display = ("id", "user_id", "stage_id", "checkin_date", "minutes_snapshot")
