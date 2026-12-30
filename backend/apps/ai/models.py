"""AI 调用日志与用户 BYOK 密钥配置模型。"""
from django.db import models


class AiCallLog(models.Model):
    """ai_call_log：只追加，不存完整 prompt 正文。"""

    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="user_id", db_index=False,
    )
    stage = models.ForeignKey(
        "stages.Stage", on_delete=models.PROTECT, related_name="+", db_column="stage_id", null=True, blank=True, db_index=False,
    )
    biz_type = models.CharField(
        "业务类型",
        max_length=16,
        choices=[
            ("explain", "讲课件"),
            ("qa", "答疑"),
            ("essay_grade", "主观题评阅"),
            ("gen_quiz", "AI 出题"),
        ],
    )
    provider = models.CharField("供应商", max_length=32, default="deepseek")
    model = models.CharField("模型", max_length=64, blank=True, default="")
    prompt_tokens = models.PositiveIntegerField(default=0)
    completion_tokens = models.PositiveIntegerField(default=0)
    latency_ms = models.PositiveIntegerField(default=0)
    status = models.CharField(
        "状态",
        max_length=16,
        choices=[("pending", "调用中"), ("success", "成功"), ("timeout", "超时"), ("error", "错误"), ("limited", "超限")],
    )
    error_code = models.CharField("业务码", max_length=32, null=True, blank=True)
    request_id = models.CharField("请求 ID", max_length=64, default="", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ai_call_log"
        verbose_name = "AI 调用日志"
        verbose_name_plural = "AI 调用日志"
        indexes = [
            models.Index(fields=["user", "status", "created_at"], name="idx_ai_quota"),
            models.Index(fields=["user", "biz_type", "status", "created_at"], name="idx_user_biz_status_time"),
            models.Index(fields=["request_id"], name="idx_ai_request_id"),
            models.Index(fields=["stage", "created_at"], name="idx_stage_time"),
        ]


class UserAiConfig(models.Model):
    """user_ai_config 用户 AI 密钥配置（BYOK）：1 人 1 条；api_key_cipher 为空串表示默认未接入。"""

    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="user_id", db_index=False,
    )
    provider = models.CharField("供应商", max_length=32, default="deepseek")
    model = models.CharField("模型", max_length=64, default="deepseek-chat")
    api_key_cipher = models.TextField("密钥密文", blank=True, default="")
    key_mask = models.CharField("密钥掩码", max_length=32, blank=True, default="")
    is_enabled = models.BooleanField("启用", default=True)
    verify_status = models.CharField(
        "验证状态",
        max_length=16,
        choices=[("untested", "待测试"), ("ok", "可用"), ("failed", "验证失败")],
        default="untested",
    )
    last_verified_at = models.DateTimeField("最近验证时间", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "user_ai_config"
        verbose_name = "用户 AI 配置"
        verbose_name_plural = "用户 AI 配置"
        constraints = [
            models.UniqueConstraint(fields=["user"], name="uk_ai_cfg_user"),
        ]

    def __str__(self) -> str:
        return f"user_ai_config#{self.user_id}"
