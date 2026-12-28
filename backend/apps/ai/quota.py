"""AI 每日限额：按 ai_call_log 当日 success 次数统计。"""
from datetime import datetime, time

from django.conf import settings
from django.utils import timezone

from .models import AiCallLog


def _today_start() -> datetime:
    """本地时区今天 00:00 对应的 aware datetime。"""
    return timezone.make_aware(datetime.combine(timezone.localdate(), time.min))


def used_today(user_id: int) -> int:
    """今日已成功调用次数（失败、超时不占额度）。"""
    return AiCallLog.objects.filter(user_id=user_id, status="success", created_at__gte=_today_start()).count()


def quota_dict(user_id: int) -> dict:
    """额度摘要。"""
    limit = settings.AI_DAILY_QUOTA
    used = used_today(user_id)
    return {"daily_limit": limit, "used_today": used, "remaining": max(limit - used, 0)}
