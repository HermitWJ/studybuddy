"""课程、课表冲突、资料可见性与上传业务服务。"""
import logging
from datetime import time

from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q

from apps.common.exceptions import (
    DataNotOwnedError,
    NotFoundError,
    PayloadTooLargeError,
    ScheduleConflictError,
    UnprocessableError,
    UnsupportedFileError,
    ValidationError,
)
from apps.common.permissions import check_stage_writable
from apps.common.validators import safe_filename, validate_upload
from apps.common.visibility import public_or_owner_q
from apps.stages.models import Stage
from apps.stages.services import get_current_stage, resolve_stage_id

from .models import Course, Resource, ResourceNote, ScheduleItem
from .timetable_parser import (
    canonical_weeks,
    item_week_set,
    parse_timetable_matrix,
    read_sheet_matrix,
)

log = logging.getLogger("studypath")
DEFAULT_PAGE_LIMIT = 500
TIMETABLE_MAX_BYTES = 10 * 1024 * 1024
DEFAULT_COURSE_COLOR = "#6998C3"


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


def owner_course(user_id: int, course_id: int, *, lock=False) -> Course:
    """外键检查存在性，归属校验仍由应用执行。"""
    qs = Course.objects.select_for_update() if lock else Course.objects
    course = qs.filter(pk=course_id).first()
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
    course = owner_course(user_id, course_id, lock=True)
    assert_course_writable(user_id, course)
    for field in ("name", "teacher", "credit", "color", "progress"):
        if field in data and data[field] is not None:
            setattr(course, field, data[field])
    course.save(update_fields=["name", "teacher", "credit", "color", "progress", "updated_at"])
    return course


@transaction.atomic
def delete_course(user_id: int, course_id: int) -> None:
    """删除课程：课表级联删除；该课资料解绑到无课状态（保留文件记录不丢）。"""
    course = owner_course(user_id, course_id, lock=True)
    assert_course_writable(user_id, course)
    from django.db.models import F
    from django.utils import timezone

    from apps.tasks.models import Task

    Task.objects.filter(course_id=course.id).update(course_id=None, version=F("version") + 1, updated_at=timezone.now())
    # ORM 级联删除课表，并解除资源、题目与视频的课程关联。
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
    requested = item_week_set(data.get("weeks") or "", ws, we)
    for item in ScheduleItem.objects.filter(course_id__in=course_ids, weekday=weekday):
        overlap_week = requested & item_week_set(item.weeks, item.week_start, item.week_end)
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
    rows = list(qs[:DEFAULT_PAGE_LIMIT])
    cids = [r.course_id for r in rows if r.course_id]
    cmap = {c.id: c.name for c in Course.objects.filter(pk__in=cids)} if cids else {}
    return [resource_to_dict(r, cmap) for r in rows]


def public_base_q(user_id: int, edu_level: str, scope: str) -> Q:
    if scope == "public":
        return Q(owner_id__isnull=True, status=1, edu_level=edu_level)
    if scope == "mine":
        return Q(owner_id=user_id)
    from apps.common.visibility import public_or_owner_q

    return public_or_owner_q(user_id, edu_level)


def resource_to_dict(r: Resource, course_names: dict[int, str] | None = None) -> dict:
    path = r.file_path.lstrip("/")
    course_name = ""
    if r.course_id:
        if course_names is not None:
            course_name = course_names.get(r.course_id, "")
        else:
            course_name = Course.objects.filter(pk=r.course_id).values_list("name", flat=True).first() or ""
    return {
        "id": r.id,
        "course_id": r.course_id,
        "course_name": course_name,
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
        creator_id=user_id,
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
    r = Resource.objects.select_for_update().filter(pk=pk).first()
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
    r.save(update_fields=["title", "category", "course", "updated_at"])
    return r


@transaction.atomic
def delete_resource(user_id: int, pk: int) -> None:
    r = Resource.objects.select_for_update().filter(pk=pk).first()
    if r is None:
        raise NotFoundError("资料不存在")
    if r.owner_id is None or r.owner_id != user_id:
        raise DataNotOwnedError("公共资料只读，不可修改或删除")
    _assert_resource_origin_writable(user_id, r)
    file_path = r.file_path
    r.delete()
    transaction.on_commit(lambda: _delete_unreferenced_file(file_path))


def _delete_unreferenced_file(file_path):
    if Resource.objects.filter(file_path=file_path).exists():
        return
    if file_path and not file_path.startswith("http"):
        try:
            default_storage.delete(file_path)
        except OSError as exc:
            log.warning("delete_resource_file_failed path=%s err=%s", file_path, exc)


def validate_resource_create_fields(data: dict) -> None:
    """预留字段格式校验入口。"""
    if data.get("title") is not None and len(str(data["title"])) > 150:
        raise ValidationError("资料标题不能超过 150 字")


# ---------------------------------------------------------------- 课表导入
def _resolve_import_stage(user_id: int, stage_id: int | None) -> Stage:
    if stage_id is not None:
        stage = Stage.objects.filter(pk=stage_id).first()
        if stage is None or stage.user_id != user_id:
            raise NotFoundError("目标阶段不存在")
    else:
        stage = get_current_stage(user_id, required=False)
        if stage is None:
            raise ValidationError("请先创建或选择学习阶段后再导入课表")
    if stage.status == "archived":
        raise UnprocessableError("已归档阶段不可导入课表")
    return stage


def _times_overlap(a_start: str, a_end: str, b_start, b_end) -> bool:
    return _to_time(a_start) < _to_time(b_end) and _to_time(b_start) < _to_time(a_end)


def import_schedule_file(user_id: int, stage_id: int | None, upload) -> dict:
    """读取并导入课表 Excel，返回明细报告。"""
    name = upload.name or ""
    ext = f".{name.rsplit('.', 1)[-1].lower()}" if "." in name else ""
    if ext not in (".xls", ".xlsx"):
        raise UnsupportedFileError("课表文件仅支持 .xls 或 .xlsx 格式")
    if upload.size > TIMETABLE_MAX_BYTES:
        raise PayloadTooLargeError("课表文件大小不能超过 10MB")
    raw = upload.read()
    if len(raw) > TIMETABLE_MAX_BYTES:
        raise PayloadTooLargeError("课表文件大小不能超过 10MB")
    grid = read_sheet_matrix(raw, ext)
    term_text, candidates, parse_errors = parse_timetable_matrix(grid)
    stage = _resolve_import_stage(user_id, stage_id)
    report = _import_schedule_rows_atomic(user_id, stage, candidates, parse_errors)
    report["term_text"] = term_text
    report["stage_id"] = stage.id
    return report


def _build_existing_schedule_view(courses: dict) -> list[tuple]:
    course_names = {c.id: c.name for c in courses.values()}
    items = ScheduleItem.objects.filter(course_id__in=list(course_names))
    return [
        (
            it.course_id, it.weekday,
            it.start_time.strftime("%H:%M"), it.end_time.strftime("%H:%M"),
            item_week_set(it.weeks, it.week_start, it.week_end),
            course_names.get(it.course_id, "其他课程"),
        )
        for it in items
    ]


def _match_existing_row(existing_view: list[tuple], course_id: int, row: dict, wset: set) -> tuple[bool, str | None]:
    """同课程同时间同周次集合判重；任何课程同日时间重叠且周次相交判冲突（支持跨课程冲突）。"""
    start_s, end_s, wd = row["start_time"], row["end_time"], int(row["weekday"])
    for cid, ex_wd, s1, e1, ew, cname in existing_view:
        if ex_wd != wd:
            continue
        if cid == course_id and s1 == start_s and e1 == end_s and ew == wset:
            return True, None
        if _times_overlap(start_s, end_s, s1, e1) and (wset & ew):
            return False, cname
    return False, None


def _import_one_schedule_candidate(stage, courses: dict, row: dict, existing_view: list,
                                   created_course_ids: set) -> tuple[str, str]:
    """单行 savepoint 内处理建课、判重与冲突；返回 (outcome, conflict_course_name)。"""
    name = row["course_name"]
    course = courses.get(name)
    if course is None:
        course = Course.objects.create(
            stage_id=stage.id, name=name, teacher=row.get("teacher", ""),
            color=DEFAULT_COURSE_COLOR,
        )
        courses[name] = course
        created_course_ids.add(course.id)

    wset = set(row.get("_wset") or item_week_set(row["weeks"], row["week_start"], row["week_end"]))
    is_dup, conflict_name = _match_existing_row(existing_view, course.id, row, wset)
    if is_dup:
        return "duplicate", ""
    if conflict_name is not None:
        return "conflict", conflict_name

    item = ScheduleItem.objects.create(
        course_id=course.id, weekday=int(row["weekday"]),
        start_time=row["start_time"], end_time=row["end_time"],
        week_start=int(row["week_start"]), week_end=int(row["week_end"]),
        weeks=canonical_weeks(wset), location=row.get("location", "")[:100],
    )
    existing_view.append((course.id, item.weekday, row["start_time"], row["end_time"], wset, name))
    return "created", ""


def _import_schedule_rows_atomic(user_id: int, stage: Stage, candidates: list[dict], parse_errors: list[dict]) -> dict:
    """在阶段行锁下按周次真实集合去重/判冲突，逐行 savepoint 落库并汇总报告。"""
    with transaction.atomic():
        Stage.objects.select_for_update().filter(pk=stage.id).first()
        courses = {c.name: c for c in Course.objects.filter(stage_id=stage.id)}
        existing_view = _build_existing_schedule_view(courses)
        created_course_ids: set[int] = set()
        referenced_course_ids: set[int] = set()
        stats = {"created": 0, "skipped_duplicate": 0, "skipped_conflict": 0}
        errors = list(parse_errors[:50])

        for idx, row in enumerate(candidates, 1):
            outcome, conflict_name = _import_one_schedule_candidate(
                stage, courses, row, existing_view, created_course_ids
            )
            if outcome == "created":
                stats["created"] += 1
                referenced_course_ids.add(courses[row["course_name"]].id)
            elif outcome == "duplicate":
                stats["skipped_duplicate"] += 1
            else:
                stats["skipped_conflict"] += 1
                if len(errors) < 50:
                    errors.append({
                        "row": row.get("_row", idx), "weekday": int(row["weekday"]),
                        "reason": f"与已存在排课「{conflict_name}」周次与时间重叠，已跳过",
                    })

        # 清理本次新建但未实际导入任何排课的空壳课程
        orphan_ids = created_course_ids - referenced_course_ids
        if orphan_ids:
            Course.objects.filter(id__in=orphan_ids, stage_id=stage.id).delete()
        total_new_courses = len(created_course_ids - orphan_ids)

    return {
        **stats,
        "courses_created": total_new_courses,
        "failed": len(parse_errors),
        "errors": errors,
    }


def visible_resource_or_404(user_id: int, edu_level: str, resource_id: int) -> Resource:
    """按公共可见或本人所有取课件资源，不可见统一 40401。"""
    r = Resource.objects.filter(public_or_owner_q(user_id, edu_level), pk=resource_id).first()
    if r is None:
        raise NotFoundError("课件资源不存在或不可见")
    return r


# ---------------------------------------------------------------- 课件批注
def note_to_dict(n: ResourceNote) -> dict:
    return {
        "id": n.id,
        "resource_id": n.resource_id,
        "page_no": n.page_no,
        "note_type": n.note_type,
        "content": n.content or "",
        "color": n.color,
        "rects": n.rects,
        "is_key": n.is_key,
        "from_ai": n.from_ai,
        "created_at": n.created_at.isoformat() if n.created_at else None,
        "updated_at": n.updated_at.isoformat() if n.updated_at else None,
    }


def list_notes(user_id: int, resource: Resource, page_no: int | None = None) -> list[dict]:
    qs = ResourceNote.objects.filter(user_id=user_id, resource_id=resource.id).order_by("page_no", "id")
    if page_no is not None:
        qs = qs.filter(page_no=page_no)
    return [note_to_dict(n) for n in qs[:1000]]


def create_note(user_id: int, resource: Resource, data: dict) -> ResourceNote:
    note_type = data.get("note_type", "text")
    content = (data.get("content") or "").strip()
    if note_type == "text" and not content:
        raise ValidationError("打字笔记内容不能为空")
    return ResourceNote.objects.create(
        resource_id=resource.id,
        user_id=user_id,
        page_no=int(data["page_no"]),
        note_type=note_type,
        content=content,
        color=data.get("color") or "#fde047",
        rects=data.get("rects"),
        is_key=bool(data.get("is_key", False)),
        from_ai=bool(data.get("from_ai", False)),
    )


@transaction.atomic
def update_note(user_id: int, pk: int, data: dict) -> ResourceNote:
    note = ResourceNote.objects.select_for_update().filter(pk=pk, user_id=user_id).first()
    if note is None:
        raise NotFoundError("批注不存在")
    for field in ("content", "color", "rects", "is_key"):
        if field in data:
            setattr(note, field, data[field])
    note.save(update_fields=["content", "color", "rects", "is_key", "updated_at"])
    return note


def delete_note(user_id: int, pk: int) -> None:
    deleted, _ = ResourceNote.objects.filter(pk=pk, user_id=user_id).delete()
    if not deleted:
        raise NotFoundError("批注不存在")


def export_user_annotated_pdf(user_id: int, resource: Resource) -> bytes:
    """查询当前用户在该课件上的全部批注并合成 PDF 字节流。"""
    from . import courseware

    notes = list(ResourceNote.objects.filter(user_id=user_id, resource_id=resource.id).order_by("page_no", "id"))
    return courseware.build_annotated_pdf(resource, notes)
