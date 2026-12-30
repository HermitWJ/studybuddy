"""阶段、目标、打卡业务服务。"""
from datetime import date, datetime, time, timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.common.exceptions import (
    CheckinDuplicateError,
    DataNotOwnedError,
    NotFoundError,
    StageDuplicateError,
    ValidationError,
)
from apps.common.permissions import check_stage_writable, get_owned_object
from apps.tasks.models import FocusSession

from .models import CheckIn, Goal, Stage


def get_current_stage(user_id: int, required: bool = True) -> Stage | None:
    """取当前进行中的阶段（is_current=True 优先，否则取最近创建的活跃阶段）。"""
    stage = Stage.objects.filter(user_id=user_id, is_current=True, status="active").order_by("-id").first()
    if stage is None:
        stage = Stage.objects.filter(user_id=user_id, status="active").order_by("-id").first()
    if stage is None and required:
        raise NotFoundError("尚未创建学习阶段，请先创建阶段")
    return stage


def resolve_stage_id(user_id: int, stage_id: int | None = None, check_owner: bool = False) -> int | None:
    """解析目标 stage_id；未指定时取当前阶段（无当前阶段返回 None）。"""
    if stage_id is not None:
        try:
            sid = int(stage_id)
        except (TypeError, ValueError) as exc:
            raise ValidationError("stage_id 须为正整数") from exc
        if check_owner:
            st = Stage.objects.filter(pk=sid).first()
            if st is None:
                raise NotFoundError("学习阶段不存在")
            if st.user_id != user_id:
                raise DataNotOwnedError("无权访问他人阶段")
        return sid
    st = get_current_stage(user_id, required=False)
    return st.id if st is not None else None


@transaction.atomic
def create_stage(user_id: int, data: dict) -> Stage:
    """新建阶段：同学年+学期唯一；用户首个阶段自动设为当前（锁用户行防并发多个 is_current）。"""
    from django.contrib.auth import get_user_model

    get_user_model().objects.select_for_update().filter(pk=user_id).first()
    grade = str(data.get("grade", "")).strip()
    semester = str(data.get("semester", "")).strip()
    if Stage.objects.filter(user_id=user_id, grade=grade, semester=semester).exists():
        raise StageDuplicateError("该年级 + 学期阶段已存在")
    is_first = not Stage.objects.filter(user_id=user_id).exists()
    try:
        with transaction.atomic():
            make_current = is_first or bool(data.get("is_current", False))
            if make_current:
                Stage.objects.filter(user_id=user_id, is_current=True).update(is_current=False)
            stage = Stage.objects.create(
                user_id=user_id,
                grade=grade,
                semester=semester,
                edu_level=data.get("edu_level") or "college",
                name=str(data.get("name", "")).strip() or f"{grade}{semester}",
                first_monday=data["first_monday"],
                start_date=data.get("start_date"),
                end_date=data.get("end_date"),
                status="active",
                is_current=make_current,
            )
    except IntegrityError as exc:
        raise StageDuplicateError("该年级 + 学期阶段已存在") from exc
    return stage


@transaction.atomic
def activate_stage(user_id: int, stage_id: int) -> Stage:
    """切换当前阶段；已归档阶段不可激活（返回 42201）。"""
    from django.contrib.auth import get_user_model

    # 与 create_stage / start_focus 保持统一锁顺序：users 行 → stage 行
    get_user_model().objects.select_for_update().filter(pk=user_id).first()
    list(Stage.objects.select_for_update().filter(user_id=user_id).values_list("pk", flat=True))
    stage = get_owned_object(Stage, stage_id, user_id)
    check_stage_writable(stage)
    Stage.objects.filter(user_id=user_id, is_current=True).exclude(pk=stage.pk).update(is_current=False)
    stage.is_current = True
    stage.save(update_fields=["is_current", "updated_at"])
    return stage


@transaction.atomic
def archive_stage(user_id: int, stage_id: int) -> Stage:
    """归档阶段；若归档的是当前阶段则自动切到最近活跃阶段；未结束专注同事务自动结算，避免死锁。"""
    from django.contrib.auth import get_user_model

    # 与 start_focus 统一先锁用户行（users → stage → focus），串行化并发「归档 / 开始专注」
    get_user_model().objects.select_for_update().filter(pk=user_id).first()
    list(Stage.objects.select_for_update().filter(user_id=user_id).values_list("pk", flat=True))
    stage = get_owned_object(Stage, stage_id, user_id)
    was_current = stage.is_current
    stage.status = "archived"
    stage.is_current = False
    stage.save(update_fields=["status", "is_current", "updated_at"])

    # 归档后该阶段所有写操作返回 42201；先将进行中的专注结算清理，防止用户无法开始新专注：
    # running 按实际经过分钟计为 finished；paused 不把未知暂停时长计入学习时长，按 abandoned(0 分钟) 结算
    now = timezone.now()
    for s in FocusSession.objects.select_for_update().filter(
        user_id=user_id, stage_id=stage.id, status__in=["running", "paused"]
    ):
        s.end_time = now
        if s.status == "running":
            s.status = "finished"
            s.duration_min = max(0, int((now - s.start_time).total_seconds() // 60))
        else:
            s.status = "abandoned"
            s.duration_min = 0
        s.save(update_fields=["status", "end_time", "duration_min"])

    if was_current:
        fallback = (
            Stage.objects.filter(user_id=user_id, status="active")
            .order_by("-id")
            .first()
        )
        if fallback is not None:
            fallback.is_current = True
            fallback.save(update_fields=["is_current", "updated_at"])
    return stage


def get_goal(user_id: int, stage_id: int) -> Goal:
    """查询阶段目标（无记录返回默认零值实例，不落库）。"""
    stage = get_owned_object(Stage, stage_id, user_id)
    goal = Goal.objects.filter(stage_id=stage.id).first()
    return goal if goal is not None else Goal(stage_id=stage.id)


def set_goal(user_id: int, stage_id: int, data: dict) -> Goal:
    """更新阶段目标（upsert），归档阶段禁止修改。"""
    stage = get_owned_object(Stage, stage_id, user_id)
    check_stage_writable(stage)
    goal, _ = Goal.objects.update_or_create(
        stage_id=stage.id,
        defaults={
            "target_score": int(data.get("target_score", 0)),
            "weekly_minutes": int(data.get("weekly_minutes", 0)),
            "vocab_goal": int(data.get("vocab_goal", 0)),
        },
    )
    return goal


def _today_focus_minutes(user_id: int, stage_id: int, today: date) -> int:
    """计算用户指定阶段在今日已完成的专注分钟合计。"""
    start_dt = timezone.make_aware(datetime.combine(today, time.min))
    end_dt = start_dt + timedelta(days=1)
    return sum(
        s.duration_min
        for s in FocusSession.objects.filter(
            user_id=user_id,
            stage_id=stage_id,
            status="finished",
            start_time__gte=start_dt,
            start_time__lt=end_dt,
        )
    )


@transaction.atomic
def check_in(user_id: int, stage_id: int | None = None) -> tuple[CheckIn, dict]:
    """今日打卡：同学员同一天唯一，重复返回 40904，记录专注分钟快照。"""
    if stage_id is not None:
        stage = get_owned_object(Stage, stage_id, user_id)
    else:
        stage = get_current_stage(user_id)
    check_stage_writable(stage)
    today = timezone.localdate()
    if CheckIn.objects.filter(user_id=user_id, checkin_date=today).exists():
        raise CheckinDuplicateError("今日已打卡")
    minutes = _today_focus_minutes(user_id, stage.id, today)
    try:
        with transaction.atomic():
            record = CheckIn.objects.create(
                user_id=user_id,
                stage_id=stage.id,
                checkin_date=today,
                minutes_snapshot=minutes,
            )
    except IntegrityError as exc:
        raise CheckinDuplicateError("今日已打卡") from exc
    return record, check_in_streak(user_id)


def check_in_streak(user_id: int) -> dict:
    """计算当前连续、历史最长连续与累计打卡天数。"""
    dates = sorted(
        set(CheckIn.objects.filter(user_id=user_id).values_list("checkin_date", flat=True)),
        reverse=True,
    )
    if not dates:
        return {"current": 0, "longest": 0, "total": 0}
    desc_dates = sorted(dates, reverse=True)
    longest = run = 1
    for newer, older in zip(desc_dates, desc_dates[1:]):
        run = run + 1 if newer - older == timedelta(days=1) else 1
        longest = max(longest, run)
    today = timezone.localdate()
    current = 0
    if dates[0] in (today, today - timedelta(days=1)):
        current = 1
        for newer, older in zip(dates, dates[1:]):
            if newer - older == timedelta(days=1):
                current += 1
            else:
                break
    return {"current": current, "longest": longest, "total": len(dates)}


def checkin_calendar(user_id: int, month: str | None = None) -> dict:
    """按月返回打卡日期列表（YYYY-MM-DD）与连续统计。"""
    qs = CheckIn.objects.filter(user_id=user_id).order_by("checkin_date")
    if month:
        year, mon = month.split("-")
        qs = qs.filter(checkin_date__year=int(year), checkin_date__month=int(mon))
    today = timezone.localdate()
    return {
        "dates": [d.isoformat() for d in qs.values_list("checkin_date", flat=True)],
        "checked_today": CheckIn.objects.filter(user_id=user_id, checkin_date=today).exists(),
        "streak": check_in_streak(user_id),
    }
