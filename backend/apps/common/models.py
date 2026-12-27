"""公共审计日志模型。"""
from django.db import models


class SysLog(models.Model):
    """sys_log 操作审计表：只追加不修改。"""

    user_id = models.BigIntegerField(null=True, blank=True)
    action = models.CharField("操作类型", max_length=64)
    target_type = models.CharField("目标类型", max_length=64, default="", blank=True)
    target_id = models.BigIntegerField(null=True, blank=True)
    ip = models.CharField("来源 IP", max_length=64, default="", blank=True)
    request_id = models.CharField("请求 ID", max_length=64, default="", blank=True)
    detail = models.JSONField("摘要", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "sys_log"
        verbose_name = "操作日志"
        verbose_name_plural = "操作日志"
        indexes = [
            models.Index(fields=["request_id"], name="idx_syslog_request_id"),
            models.Index(fields=["user_id", "created_at"], name="idx_syslog_user_time"),
            models.Index(fields=["action", "created_at"], name="idx_syslog_action_time"),
            models.Index(fields=["action", "ip", "created_at"], name="idx_syslog_action_ip_time"),
        ]

    @classmethod
    def record(
        cls,
        request,
        action: str,
        target_type: str = "",
        target_id: int | None = None,
        ip: str | None = None,
        **detail,
    ) -> None:
        """记录关键写操作审计日志；ip 未显式传入时取直连 REMOTE_ADDR。"""
        user = getattr(request, "user", None)
        uid = getattr(user, "id", None) if user is not None and getattr(user, "is_authenticated", False) else None
        resolved_ip = ip if ip is not None else (request.META.get("REMOTE_ADDR", "") or "")
        cls.objects.create(
            user_id=uid,
            action=action[:64],
            target_type=target_type[:64],
            target_id=target_id,
            ip=resolved_ip[:64],
            request_id=(getattr(request, "request_id", "") or "")[:64],
            detail=detail or None,
        )
