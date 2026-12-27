"""任务域 Admin 注册。"""
from django.contrib import admin

from .models import FocusSession, Subtask, Task


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("id", "user_id", "stage_id", "title", "priority", "due_date", "status")
    list_filter = ("status", "priority")


@admin.register(Subtask)
class SubtaskAdmin(admin.ModelAdmin):
    list_display = ("id", "task_id", "title", "is_done", "sort_no")


@admin.register(FocusSession)
class FocusSessionAdmin(admin.ModelAdmin):
    list_display = ("id", "user_id", "stage_id", "task_id", "start_time", "duration_min", "status")
    list_filter = ("status",)
