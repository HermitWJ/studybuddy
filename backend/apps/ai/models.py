"""AI 调用日志模型（一期建表，二期启用）。"""
from django.db import models


class AiCallLog(models.Model):
    """ai_call_log：只追加，不存完整 prompt 正文。"""

    user_id = models.BigIntegerField()
    stage_id = models.BigIntegerField(null=True, blank=True)
    biz_type = models.CharField(
        "业务类型",
        max_length=16,
        choices=[("explain", "讲课件"), ("qa", "答疑"), ("essay_grade", "主观题评阅")],
    )
    model = models.CharField("模型", max_length=64, blank=True, default="")
    prompt_tokens = models.PositiveIntegerField(default=0)
    completion_tokens = models.PositiveIntegerField(default=0)
    latency_ms = models.PositiveIntegerField(default=0)
    status = models.CharField(
        "状态",
        max_length=16,
        choices=[("success", "成功"), ("timeout", "超时"), ("error", "错误"), ("limited", "超限")],
    )
    error_code = models.CharField("业务码", max_length=32, null=True, blank=True)
    request_id = models.CharField("请求 ID", max_length=64, default="", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ai_call_log"
        verbose_name = "AI 调用日志"
        verbose_name_plural = "AI 调用日志"
        indexes = [
            models.Index(fields=["user_id", "biz_type", "status", "created_at"], name="idx_user_biz_status_time"),
            models.Index(fields=["request_id"], name="idx_ai_request_id"),
            models.Index(fields=["stage_id", "created_at"], name="idx_stage_time"),
        ]
