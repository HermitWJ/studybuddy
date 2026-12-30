"""AI 每日限额：按 ai_call_log 当日 success 次数统计。"""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from time import monotonic

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from apps.common.codes import BizCode
from .exceptions import AiQuotaExceededError

from .models import AiCallLog


def _today_start() -> datetime:
    """本地时区今天 00:00 对应的 aware datetime。"""
    return timezone.make_aware(datetime.combine(timezone.localdate(), time.min))


def used_today(user_id: int) -> int:
    """今日已成功调用次数（失败、超时不占额度）。"""
    return AiCallLog.objects.filter(user_id=user_id, status="success", created_at__gte=_today_start()).count()


@dataclass(frozen=True)
class Ticket:
    log_id: int
    started: float

    @property
    def latency(self):
        return max(0, int((monotonic() - self.started) * 1000))


@contextmanager
def settle(ticket):
    """终态由成功或失败处理器落库，未命中的异常路径兜底释放本次预占。"""
    try:
        yield
    finally:
        AiCallLog.objects.filter(pk=ticket.log_id, status="pending").update(
            status="error", error_code="INTERRUPTED", latency_ms=ticket.latency,
        )


def reserve(user_id, stage_id, config, biz_type, request_id):
    """用户行串行化名额判定。预占提交以后才发 HTTP 请求，额度按开始日核算。"""
    with transaction.atomic():
        get_user_model().objects.select_for_update().only("id").get(pk=user_id)
        logs = AiCallLog.objects.filter(user_id=user_id)
        cutoff = timezone.now() - timedelta(seconds=max(600, settings.AI_STREAM_TOTAL_TIMEOUT * 2))
        logs.filter(status="pending", created_at__lt=cutoff).update(status="error", error_code="EXPIRED")
        count = logs.filter(status__in=["pending", "success"], created_at__gte=_today_start()).count()
        allowed = count < settings.AI_DAILY_QUOTA
        row = logs.create(
            user_id=user_id, stage_id=stage_id, provider=config.provider, model=config.model,
            biz_type=biz_type, request_id=(request_id or "")[:64],
            status="pending" if allowed else "limited",
            error_code=None if allowed else str(BizCode.AI_QUOTA_EXCEEDED),
        )
    if not allowed:
        raise AiQuotaExceededError("今日 AI 额度已用完或有请求正在处理，请稍后再试")
    return Ticket(row.pk, monotonic())


def quota_dict(user_id: int) -> dict:
    limit = settings.AI_DAILY_QUOTA
    used = used_today(user_id)
    pending = AiCallLog.objects.filter(user_id=user_id, status="pending", created_at__gte=_today_start()).count()
    return {"daily_limit": limit, "used_today": used, "pending": pending, "remaining": max(limit - used - pending, 0)}
