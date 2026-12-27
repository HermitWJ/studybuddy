"""课程、课表冲突、资料可见性与上传业务服务。"""
import logging
from datetime import time

from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q

from apps.common.exceptions import (
    DataNotOwnedError,
    NotFoundError,
    ScheduleConflictError,
    ValidationError,
)
from apps.common.permissions import check_stage_writable
from apps.common.validators import safe_filename, validate_upload
from apps.stages.models import Stage
from apps.stages.services import resolve_stage_id

from .models import Course, Resource, ScheduleItem

log = logging.getLogger("studypath")
DEFAULT_PAGE_LIMIT = 500


def _to_time(val) -> time:
    """兼容字符串与 time 对象的时间值。"""
    if isinstance(val, str):
        parts = val.split(":")
        return time(int(parts[0]), int(parts[1]), int(parts[2]) if len(parts) > 2 else 0)
    return val


def owner_stage(user_id: int, stage_id: int) -> Stage:
    """校验阶段存在且归属本人。"""
    stage = Stage.objects.filter(pk=stage_id).first()
    if stage is None:
        raise NotFoundError("学习阶段不存在")
    if stage.user_id != user_id:
        raise DataNotOwnedError("无权访问他人阶段")
    return stage


def owner_course(user_id: int, course_id: int) -> Course:
    """按 course -> stage.user_id 校验课程归属（无物理外键，显式校验）。"""
    course = Course.objects.filter(pk=course_id).first()
    if course is None:
        raise NotFoundError("课程不存在")
    if not Stage.objects.filter(pk=course.stage_id, user_id=user_id).exists():
        raise DataNotOwnedError("无权访问他人课程")
    return course


def assert_course_writable(user_id: int, course: Course) -> None:
    """校验课程所属阶段未归档。"""
    stage = Stage.objects.filter(pk=course.stage_id).first()
    check_stage_writable(stage)


def create_course(user_id: int, data: dict) -> Course:
    """创建课程（校验 stage 归属与未归档）。"""
    stage = owner_stage(user_id, int(data["stage_id"]))
    check_stage_writable(stage)
    return Course.objects.create(
        stage_id=stage.id,
        name=data["name"],
        teacher=data.get("teacher") or "",
        credit=data.get("credit") if data.get("credit") is not None else 0,
        color=data.get("color") or "#2563eb",
        progress=int(data.get("progress") or 0),
    )


@transaction.atomic
def update_course(user_id: int, course_id: int, data: dict) -> Course:
    course = owner_course(user_id, course_id)
    assert_course_writable(user_id, course)
    for field in ("name", "teacher", "credit", "color", "progress"):
        if field in data and data[field] is not None:
            setattr(course, field, data[field])
    course.save()
    return course


@transaction.atomic
def delete_course(user_id: int, course_id: int) -> None:
    """删除课程：课表级联删除；该课资料解绑到无课状态（保留文件记录不丢）。"""
    course = owner_course(user_id, course_id)
    assert_course_writable(user_id, course)
    ScheduleItem.objects.filter(course_id=course.id).delete()
    Resource.objects.filter(course_id=course.id, owner_id=user_id).update(course_id=None)
    course.delete()


def list_courses(user_id: int, stage_id: int | None = None) -> list[dict]:
    """列出某阶段课程及课表/资料计数（避免 N+1）。"""
    stage_id = resolve_stage_id(user_id, stage_id, check_owner=True)
    if stage_id is None:
        return []
    courses = list(Course.objects.filter(stage_id=stage_id).order_by("id"))
    c_ids = [c.id for c in courses]
    sched_counts: dict[int, int] = {}
    for cid in ScheduleItem.objects.filter(course_id__in=c_ids).values_list("course_id", flat=True):
        sched_counts[cid] = sched_counts.get(cid, 0) + 1
    res_counts: dict[int, int] = {}
    for cid in Resource.objects.filter(course_id__in=c_ids).values_list("course_id", flat=True):
        if cid is not None:
            res_counts[cid] = res_counts.get(cid, 0) + 1
    result = []
    for c in courses:
        d = course_to_dict(c)
        d["schedule_count"] = sched_counts.get(c.id, 0)
        d["resource_count"] = res_counts.get(c.id, 0)
        result.append(d)
    return result


def course_to_dict(c: Course) -> dict:
    return {
        "id": c.id,
        "stage_id": c.stage_id,
        "name": c.name,
        "teacher": c.teacher,
        "credit": float(c.credit) if c.credit is not None else 0.0,
        "color": c.color,
        "progress": c.progress,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


def _check_schedule_conflict(stage_id: int, data: dict) -> None:
    """同阶段内，星期、周次区间、时间段三者均重叠则报 40902。"""
    course_ids = list(Course.objects.filter(stage_id=stage_id).values_list("id", flat=True))
    weekday = int(data["weekday"])
    ws, we = int(data.get("week_start") or 1), int(data.get("week_end") or 16)
    start, end = _to_time(data["start_time"]), _to_time(data["end_time"])
    for item in ScheduleItem.objects.filter(course_id__in=course_ids, weekday=weekday):
        overlap_week = item.week_start <= we and ws <= item.week_end
        overlap_time = _to_time(item.start_time) < end and start < _to_time(item.end_time)
        if overlap_week and overlap_time:
            name = Course.objects.filter(pk=item.course_id).values_list("name", flat=True).first() or "其他课程"
            raise ScheduleConflictError(
                f"课表时间冲突：已存在「{name}」周{weekday} "
                f"{item.start_time.strftime('%H:%M')}-{item.end_time.strftime('%H:%M')}"
            )


@transaction.atomic
def add_schedule(user_id: int, data: dict) -> ScheduleItem:
    """新增课表条目并做冲突检测（锁阶段行，避免并发重叠条目同时通过冲突检查）。"""
    course = owner_course(user_id, int(data["course_id"]))
    Stage.objects.select_for_update().filter(pk=course.stage_id).first()
    assert_course_writable(user_id, course)
    _check_schedule_conflict(course.stage_id, data)
    return ScheduleItem.objects.create(
        course_id=course.id,
        weekday=int(data["weekday"]),
        start_time=data["start_time"],
        end_time=data["end_time"],
        week_start=int(data.get("week_start") or 1),
        week_end=int(data.get("week_end") or 16),
        weeks=data.get("weeks") or "",
        location=data.get("location") or "",
    )


def list_schedules(user_id: int, stage_id: int | None = None, weekday: int | None = None) -> list[dict]:
    """查询当前阶段（或指定阶段）课表，附带课程名与颜色。"""
    stage_id = resolve_stage_id(user_id, stage_id, check_owner=True)
    if stage_id is None:
        return []
    courses = {c.id: c for c in Course.objects.filter(stage_id=stage_id)}
    qs = ScheduleItem.objects.filter(course_id__in=list(courses.keys())).order_by("weekday", "start_time")
    if weekday is not None:
        qs = qs.filter(weekday=weekday)
    result = []
    for item in qs:
        course = courses.get(item.course_id)
        result.append(
            {
                "id": item.id,
                "course_id": item.course_id,
                "course_name": course.name if course else "",
                "color": course.color if course else "#2563eb",
                "teacher": course.teacher if course else "",
                "weekday": item.weekday,
                "start_time": item.start_time.strftime("%H:%M"),
                "end_time": item.end_time.strftime("%H:%M"),
                "week_start": item.week_start,
                "week_end": item.week_end,
                "weeks": item.weeks,
                "location": item.location,
            }
        )
    return result


@transaction.atomic
def delete_schedule(user_id: int, schedule_id: int) -> None:
    item = ScheduleItem.objects.filter(pk=schedule_id).first()
    if item is None:
        raise NotFoundError("课表条目不存在")
    course = owner_course(user_id, item.course_id)
    assert_course_writable(user_id, course)
    item.delete()


def visible_resources(user_id: int, edu_level: str, course_id: int | None = None, scope: str = "all") -> list[dict]:
    """公共资料区 + 本人资料列表。"""
    base_q = public_base_q(user_id, edu_level, scope)
    qs = Resource.objects.filter(base_q).order_by("-created_at")
    if course_id is not None:
        qs = qs.filter(course_id=course_id)
    return [resource_to_dict(r) for r in qs[:DEFAULT_PAGE_LIMIT]]


def public_base_q(user_id: int, edu_level: str, scope: str) -> Q:
    if scope == "public":
        return Q(owner_id__isnull=True, status=1, edu_level=edu_level)
    if scope == "mine":
        return Q(owner_id=user_id)
    from apps.common.visibility import public_or_owner_q

    return public_or_owner_q(user_id, edu_level)


def resource_to_dict(r: Resource) -> dict:
    path = r.file_path.lstrip("/")
    return {
        "id": r.id,
        "course_id": r.course_id,
        "title": r.title,
        "file_type": r.file_type,
        "file_size": r.file_size,
        "file_path": r.file_path,
        "url": r.file_path if r.file_path.startswith("http") else f"/media/{path}",
        "category": r.category,
        "edu_level": r.edu_level,
        "status": r.status,
        "public": r.owner_id is None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


def upload_resource(user_id: int, edu_level: str, upload, data: dict) -> Resource:
    """学生上传个人资料（立即可预览 status=1）。"""
    ext = validate_upload(upload)
    course_id = data.get("course_id") or None
    if course_id is not None:
        course = owner_course(user_id, int(course_id))
        assert_course_writable(user_id, course)
        course_id = int(course_id)
    stored_path = default_storage.save(f"resources/{safe_filename(upload)}", upload)
    title = (data.get("title") or upload.name or "未命名资料")[:150]
    return Resource.objects.create(
        course_id=course_id,
        owner_id=user_id,
        created_by=user_id,
        title=title,
        file_type=ext.lstrip("."),
        file_path=stored_path,
        file_size=upload.size,
        category=data.get("category") or "",
        edu_level=edu_level,
        status=1,
    )


def _assert_resource_origin_writable(user_id: int, resource: Resource) -> None:
    """资料当前挂在某课程下时，其所属阶段归档后同样只读。"""
    if resource.course_id is not None:
        orig_course = Course.objects.filter(pk=resource.course_id).first()
        if orig_course is not None:
            assert_course_writable(user_id, orig_course)


@transaction.atomic
def update_resource(user_id: int, pk: int, data: dict) -> Resource:
    """更新本人资料元信息；公共资料与他人资料返回 40302，归档阶段资料返回 42201。"""
    r = Resource.objects.filter(pk=pk).first()
    if r is None:
        raise NotFoundError("资料不存在")
    if r.owner_id is None or r.owner_id != user_id:
        raise DataNotOwnedError("公共资料或他人资料只读，不可修改或删除")
    _assert_resource_origin_writable(user_id, r)
    if "title" in data and str(data["title"]).strip():
        r.title = str(data["title"]).strip()[:150]
    if "category" in data:
        r.category = str(data["category"] or "")[:64]
    if "course_id" in data:
        cid = data["course_id"] or None
        if cid is not None:
            course = owner_course(user_id, int(cid))
            assert_course_writable(user_id, course)
            cid = int(cid)
        r.course_id = cid
    r.save()
    return r


def delete_resource(user_id: int, pk: int) -> None:
    r = Resource.objects.filter(pk=pk).first()
    if r is None:
        raise NotFoundError("资料不存在")
    if r.owner_id is None or r.owner_id != user_id:
        raise DataNotOwnedError("公共资料只读，不可修改或删除")
    _assert_resource_origin_writable(user_id, r)
    file_path = r.file_path
    r.delete()
    if file_path and not file_path.startswith("http"):
        try:
            default_storage.delete(file_path)
        except OSError as exc:
            log.warning("delete_resource_file_failed path=%s err=%s", file_path, exc)


def validate_resource_create_fields(data: dict) -> None:
    """预留字段格式校验入口。"""
    if data.get("title") is not None and len(str(data["title"])) > 150:
        raise ValidationError("资料标题不能超过 150 字")
