"""看板聚合与月度 CSV 导出服务。"""
import csv
import io
import re
from datetime import datetime, time, timedelta

from django.db.models import Sum
from django.utils import timezone

from apps.common.exceptions import ValidationError
from apps.stages.models import CheckIn, Goal
from apps.stages.services import check_in_streak, get_current_stage
from apps.tasks.models import FocusSession, Task
from apps.vocab.models import UserWord

MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _today_start():
    today = timezone.localdate()
    return timezone.make_aware(datetime.combine(today, time.min))


def overview(user_id: int) -> dict:
    """按当前阶段聚合今日概览、本周专注、目标完成度与打卡状态；无当前阶段返回零值。"""
    today = timezone.localdate()
    week_start = today - timedelta(days=today.weekday())
    days = [(week_start + timedelta(days=i)).isoformat() for i in range(7)]
    focus_by_day = {d: 0 for d in days}
    today_todo = today_done = week_focus_min = 0
    stage_id = None
    goal_dict = {"target_score": 0, "weekly_minutes": 0, "vocab_goal": 0}

    stage = get_current_stage(user_id, required=False)
    if stage is not None:
        stage_id = stage.id
        start_dt = timezone.make_aware(datetime.combine(week_start, time.min))
        end_dt = _today_start() + timedelta(days=1)
        sessions = FocusSession.objects.filter(
            user_id=user_id,
            stage_id=stage.id,
            status="finished",
            start_time__gte=start_dt,
            start_time__lt=end_dt,
        )
        for row in sessions.values("start_time", "duration_min"):
            day = timezone.localtime(row["start_time"]).date().isoformat()
            focus_by_day[day] = focus_by_day.get(day, 0) + (row["duration_min"] or 0)
        week_focus_min = sum(focus_by_day.values())
        today_todo = Task.objects.filter(user_id=user_id, stage_id=stage.id, status=0).count()
        today_done = Task.objects.filter(
            user_id=user_id,
            stage_id=stage.id,
            status=1,
            completed_at__gte=_today_start(),
            completed_at__lt=_today_start() + timedelta(days=1),
        ).count()
        goal = Goal.objects.filter(stage_id=stage.id).first()
        if goal is not None:
            goal_dict = {
                "target_score": goal.target_score,
                "weekly_minutes": goal.weekly_minutes,
                "vocab_goal": goal.vocab_goal,
            }

    mastered_words = UserWord.objects.filter(user_id=user_id, mastery="clear").count()
    weekly_target = goal_dict["weekly_minutes"]
    vocab_target = goal_dict["vocab_goal"]
    return {
        "stage_id": stage_id,
        "today_todo": today_todo,
        "today_done": today_done,
        "today_focus_min": focus_by_day.get(today.isoformat(), 0),
        "week_focus_min": week_focus_min,
        "focus_by_day": focus_by_day,
        "mastered_words": mastered_words,
        "goal": goal_dict,
        "goal_progress": {
            "weekly_minutes_rate": round(min(1.0, week_focus_min / weekly_target), 4) if weekly_target > 0 else 0.0,
            "vocab_goal_rate": round(min(1.0, mastered_words / vocab_target), 4) if vocab_target > 0 else 0.0,
        },
        "checked_in_today": CheckIn.objects.filter(user_id=user_id, checkin_date=today).exists(),
        "streak": check_in_streak(user_id),
    }


def export_csv(user_id: int, month: str) -> str:
    """导出月度学习报告 CSV 字符串（不含 BOM，由视图用 utf-8-sig 编码写出）。"""
    if not month or not MONTH_PATTERN.fullmatch(month):
        raise ValidationError("month 参数格式须为 YYYY-MM，例如 2026-12")
    year, mon = int(month[:4]), int(month[5:7])
    if not 1000 <= year <= 9998:
        raise ValidationError("month 年份须在 1000~9998 之间")
    start = timezone.make_aware(datetime(year, mon, 1, 0, 0))
    end = timezone.make_aware(datetime(year + 1, 1, 1, 0, 0)) if mon == 12 else timezone.make_aware(
        datetime(year, mon + 1, 1, 0, 0)
    )
    sessions = FocusSession.objects.filter(
        user_id=user_id,
        status="finished",
        start_time__gte=start,
        start_time__lt=end,
    )
    by_day_min: dict[str, int] = {}
    by_day_cnt: dict[str, int] = {}
    for s in sessions.values("start_time", "duration_min"):
        d = timezone.localtime(s["start_time"]).date().isoformat()
        by_day_min[d] = by_day_min.get(d, 0) + (s["duration_min"] or 0)
        by_day_cnt[d] = by_day_cnt.get(d, 0) + 1

    tasks_by_day: dict[str, int] = {}
    done_tasks = Task.objects.filter(user_id=user_id, status=1, completed_at__gte=start, completed_at__lt=end)
    for t in done_tasks.values_list("completed_at", flat=True):
        d = timezone.localtime(t).date().isoformat()
        tasks_by_day[d] = tasks_by_day.get(d, 0) + 1

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["月份", "日期", "专注次数", "专注总时长(分钟)", "完成任务数"])
    all_days = sorted(set(by_day_min) | set(tasks_by_day))
    for d in all_days:
        writer.writerow([month, d, by_day_cnt.get(d, 0), by_day_min.get(d, 0), tasks_by_day.get(d, 0)])
    writer.writerow(
        [
            month,
            "合计",
            sessions.count(),
            sessions.aggregate(s=Sum("duration_min"))["s"] or 0,
            done_tasks.count(),
        ]
    )
    return buf.getvalue()
