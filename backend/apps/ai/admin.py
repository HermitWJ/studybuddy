"""AI 日志 Admin（只读查看）。"""
from django.contrib import admin

from .models import AiCallLog


@admin.register(AiCallLog)
class AiCallLogAdmin(admin.ModelAdmin):
    list_display = ("id", "user_id", "biz_type", "status", "model", "latency_ms", "created_at")
    list_filter = ("status", "biz_type")
    readonly_fields = (
        "user_id", "stage_id", "biz_type", "model", "prompt_tokens",
        "completion_tokens", "latency_ms", "status", "error_code", "request_id", "created_at",
    )

    def has_delete_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
