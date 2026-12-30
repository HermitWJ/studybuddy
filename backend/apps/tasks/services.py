"""任务与专注计时业务服务。"""
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from apps.common.exceptions import DataNotOwnedError, NotFoundError, ValidationError, VersionConflictError
from apps.common.permissions import check_stage_writable, get_owned_object
from apps.stages.models import Stage
from apps.stages.services import get_current_stage

from .models import FocusSession, Subtask, Task

MAX_DURATION_SKEW_MIN = 5


def _check_course_if_given(user_id: int, course_id, stage_id: int) -> int | None:
    if not course_id:
        return None
    from apps.courses.services import owner_course

    course = owner_course(user_id, int(course_id))
    if course.stage_id != stage_id:
        raise ValidationError("课程与任务必须属于同一学习阶段")
    return course.id


def _stage_writable_by_id(stage_id: int) -> None:
    check_stage_writable(Stage.objects.filter(pk=stage_id).first())


def task_to_dict(t: Task, course_name: str | None = None) -> dict:
    return {
        "id": t.id,
        "version": t.version,
        "stage_id": t.stage_id,
        "course_id": t.course_id,
        "course_name": course_name,
        "title": t.title,
        "description": t.description or "",
        "priority": t.priority,
        "due_date": t.due_date.isoformat() if t.due_date else None,
        "status": t.status,
        "completed_at": t.completed_at.isoformat() if t.completed_at else None,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }


def list_tasks(user_id: int, filters: dict) -> list[dict]:
    """按当前阶段（或 filters.stage_id）查询任务列表；无当前阶段返回空数组。"""
    if filters.get("stage_id"):
        stage_id = int(filters["stage_id"])
        _assert_stage_owned(user_id, stage_id)
    else:
        stage = get_current_stage(user_id, required=False)
        if stage is None:
            return []
        stage_id = stage.id
    qs = Task.objects.filter(user_id=user_id, stage_id=stage_id)
    if filters.get("status") is not None and filters.get("status") != "":
        qs = qs.filter(status=int(filters["status"]))
    if filters.get("course_id"):
        qs = qs.filter(course_id=int(filters["course_id"]))
    if filters.get("due_date"):
        qs = qs.filter(due_date=filters["due_date"])
    qs = qs.order_by("status", "due_date", "-id")[:500]
    from apps.courses.models import Course

    c_map = {c.id: c.name for c in Course.objects.filter(pk__in=[t.course_id for t in qs if t.course_id])}
    return [task_to_dict(t, c_map.get(t.course_id)) for t in qs]


def _assert_stage_owned(user_id: int, stage_id: int) -> None:
    from apps.common.exceptions import DataNotOwnedError

    stage = Stage.objects.filter(pk=stage_id).first()
    if stage is None:
        raise NotFoundError("学习阶段不存在")
    if stage.user_id != user_id:
        raise DataNotOwnedError("无权访问他人阶段")


@transaction.atomic
def create_task(user_id: int, data: dict) -> Task:
    stage = get_current_stage(user_id)
    check_stage_writable(stage)
    course_id = _check_course_if_given(user_id, data.get("course_id"), stage.id)
    return Task.objects.create(
        user_id=user_id,
        stage_id=stage.id,
        course_id=course_id,
        title=data["title"],
        description=data.get("description") or "",
        priority=data.get("priority") or "medium",
        due_date=data.get("due_date") or None,
        status=0,
    )


def _lock_task(user_id, task_id, version):
    task = Task.objects.select_for_update().filter(pk=task_id, user_id=user_id).first()
    if task is None:
        raise NotFoundError("任务不存在") if not Task.objects.filter(pk=task_id).exists() else DataNotOwnedError()
    _stage_writable_by_id(task.stage_id)
    if version is not None and task.version != version:
        raise VersionConflictError("此任务已被更新，请核对最新内容", data={"current": task_to_dict(task)})
    return task


@transaction.atomic
def update_task(user_id: int, task_id: int, data: dict) -> Task:
    task = _lock_task(user_id, task_id, data.get("version"))
    task.version += 1
    for field in ("title", "description", "priority", "due_date"):
        if field in data:
            setattr(task, field, data[field])
    if "course_id" in data:
        task.course_id = _check_course_if_given(user_id, data["course_id"], task.stage_id)
    task.save()
    return task


@transaction.atomic
def delete_task(user_id: int, task_id: int, version=None) -> None:
    task = _lock_task(user_id, task_id, version)
    Subtask.objects.filter(task_id=task.id).delete()
    task.delete()


@transaction.atomic
def toggle_task(user_id: int, task_id: int, version=None) -> Task:
    """勾选完成 / 取消完成。"""
    task = _lock_task(user_id, task_id, version)
    task.status = 0 if task.status else 1
    task.completed_at = timezone.now() if task.status else None
    task.version += 1
    task.save(update_fields=["version", "status", "completed_at", "updated_at"])
    return task


def focus_to_dict(s: FocusSession, task_title: str | None = None) -> dict:
    return {
        "id": s.id,
        "stage_id": s.stage_id,
        "task_id": s.task_id,
        "task_title": task_title,
        "start_time": timezone.localtime(s.start_time).strftime("%Y-%m-%d %H:%M:%S") if s.start_time else None,
        "end_time": timezone.localtime(s.end_time).strftime("%Y-%m-%d %H:%M:%S") if s.end_time else None,
        "duration_min": s.duration_min,
        "status": s.status,
    }


def _locked_owned_focus(user_id: int, session_id: int) -> FocusSession:
    """在事务内加行锁取本人专注记录，保持 40401 / 40302 语义与 get_owned_object 一致。"""
    s = FocusSession.objects.select_for_update().filter(pk=session_id).first()
    if s is None or s.user_id != user_id:
        if FocusSession.objects.filter(pk=session_id).exists():
            raise DataNotOwnedError("无权访问他人数据")
        raise NotFoundError("资源不存在")
    return s


@transaction.atomic
def start_focus(user_id: int, task_id: int | None = None) -> FocusSession:
    """开始专注：同一用户同时只允许一段未结束的专注（锁用户行串行化并发开始）。"""
    get_user_model().objects.select_for_update().filter(pk=user_id).first()
    stage = get_current_stage(user_id)
    check_stage_writable(stage)
    if task_id is not None:
        task = get_owned_object(Task, task_id, user_id)
        if task.stage_id != stage.id:
            raise ValidationError("只能开始当前阶段的任务")
        task_id = task.id
    if FocusSession.objects.filter(user_id=user_id, status__in=["running", "paused"]).exists():
        raise ValidationError("已有进行中的专注记录，请先结束或放弃后再开始")
    return FocusSession.objects.create(
        user_id=user_id,
        stage_id=stage.id,
        task_id=task_id,
        start_time=timezone.now(),
        status="running",
    )


@transaction.atomic
def pause_focus(user_id: int, session_id: int, action: str) -> FocusSession:
    """暂停（pause）或继续（resume）专注。"""
    s = _locked_owned_focus(user_id, session_id)
    _stage_writable_by_id(s.stage_id)
    if action == "pause" and s.status == "running":
        s.status = "paused"
    elif action == "resume" and s.status == "paused":
        s.status = "running"
    else:
        raise ValidationError("当前专注状态不支持该暂停/继续操作")
    s.save(update_fields=["status"])
    return s


@transaction.atomic
def finish_focus(
    user_id: int,
    session_id: int,
    paused_min: int = 0,
    duration_min: int | None = None,
    abandon: bool = False,
) -> FocusSession:
    """结束或放弃专注：有效时长不含暂停，结果做非负与上限夹紧。"""
    s = _locked_owned_focus(user_id, session_id)
    if s.status in ("finished", "abandoned"):
        raise ValidationError("该专注记录已结束，不可重复操作")
    _stage_writable_by_id(s.stage_id)
    now = timezone.now()
    elapsed_min = max(0, int((now - s.start_time).total_seconds() // 60))
    if abandon:
        s.duration_min = 0
        s.status = "abandoned"
    else:
        if duration_min is not None:
            s.duration_min = max(0, min(int(duration_min), max(elapsed_min + MAX_DURATION_SKEW_MIN, 1)))
        else:
            s.duration_min = max(0, elapsed_min - max(0, int(paused_min or 0)))
        s.status = "finished"
    s.end_time = now
    s.save(update_fields=["duration_min", "end_time", "status"])
    return s


def history_focus(user_id: int, filters: dict) -> list[dict]:
    """专注历史记录（默认已完成，支持按日期/状态/阶段过滤）。"""
    qs = FocusSession.objects.filter(user_id=user_id)
    if filters.get("stage_id"):
        qs = qs.filter(stage_id=int(filters["stage_id"]))
    else:
        stage = get_current_stage(user_id, required=False)
        if stage is not None:
            qs = qs.filter(stage_id=stage.id)
    status_filter = filters.get("status")
    if status_filter:
        qs = qs.filter(status=status_filter)
    else:
        qs = qs.filter(status="finished")
    if filters.get("date"):
        from datetime import date as date_cls, datetime, time as time_cls, timedelta

        try:
            target_day = date_cls.fromisoformat(str(filters["date"]))
        except ValueError as exc:
            raise ValidationError("date 参数格式须为 YYYY-MM-DD") from exc
        start_dt = timezone.make_aware(datetime.combine(target_day, time_cls.min))
        qs = qs.filter(start_time__gte=start_dt, start_time__lt=start_dt + timedelta(days=1))
    rows = list(qs.order_by("-start_time")[:200])
    task_map = {t.id: t.title for t in Task.objects.filter(pk__in=[s.task_id for s in rows if s.task_id])}
    return [focus_to_dict(s, task_map.get(s.task_id)) for s in rows]
