"""课程、课表与资料视图。"""
from urllib.parse import quote

from django.http import HttpResponse
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request

from apps.common.exceptions import ValidationError
from apps.common.models import SysLog
from apps.common.response import ok
from apps.common.validators import clean_query_params, parse_int_param

from . import courseware, services
from .serializers import (
    CourseListQuerySerializer,
    CourseSerializer,
    NoteCreateSerializer,
    NoteUpdateSerializer,
    ResourceListQuerySerializer,
    ResourceUpdateSerializer,
    ResourceUploadFormSerializer,
    ScheduleListQuerySerializer,
    ScheduleSerializer,
    TimetableImportQuerySerializer,
)
from .timetable_parser import build_timetable_template_xlsx


def _valid(serializer_cls, data, *, is_query: bool = True) -> dict:
    # 查询参数空串视为未传；JSON 请求体保留空串交由 Serializer 正常校验（如 category="" 清空、title="" 报错）
    payload = clean_query_params(data) if is_query else data
    ser = serializer_cls(data=payload)
    ser.is_valid(raise_exception=True)
    return ser.validated_data


@api_view(["GET", "POST"])
def courses(request: Request):
    if request.method == "GET":
        params = _valid(CourseListQuerySerializer, request.query_params)
        return ok(services.list_courses(request.user.id, params.get("stage_id")), request=request)
    ser = CourseSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    c = services.create_course(request.user.id, ser.validated_data)
    return ok(services.course_to_dict(c), http_status=status.HTTP_201_CREATED, request=request)


@api_view(["GET", "PATCH", "PUT", "DELETE"])
def course_detail(request: Request, pk: int):
    if request.method == "GET":
        c = services.owner_course(request.user.id, pk)
        return ok(services.course_to_dict(c), request=request)
    if request.method in ("PATCH", "PUT"):
        ser = CourseSerializer(partial=True, data=request.data)
        ser.is_valid(raise_exception=True)
        c = services.update_course(request.user.id, pk, ser.validated_data)
        return ok(services.course_to_dict(c), request=request)
    services.delete_course(request.user.id, pk)
    return ok(None, request=request)


@api_view(["GET", "POST"])
def schedules(request: Request):
    if request.method == "GET":
        params = _valid(ScheduleListQuerySerializer, request.query_params)
        return ok(
            services.list_schedules(
                request.user.id,
                params.get("stage_id"),
                params.get("weekday"),
            ),
            request=request,
        )
    ser = ScheduleSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    item = services.add_schedule(request.user.id, ser.validated_data)
    return ok(
        {
            "id": item.id,
            "course_id": item.course_id,
            "weekday": item.weekday,
            "start_time": item.start_time.strftime("%H:%M"),
            "end_time": item.end_time.strftime("%H:%M"),
            "week_start": item.week_start,
            "week_end": item.week_end,
            "location": item.location,
        },
        http_status=status.HTTP_201_CREATED,
        request=request,
    )


@api_view(["DELETE"])
def schedule_detail(request: Request, pk: int):
    services.delete_schedule(request.user.id, pk)
    return ok(None, request=request)


@api_view(["GET", "POST"])
def resources(request: Request):
    if request.method == "GET":
        params = _valid(ResourceListQuerySerializer, request.query_params)
        return ok(
            services.visible_resources(
                request.user.id,
                request.user.edu_level,
                params.get("course_id"),
                params.get("scope", "all"),
            ),
            request=request,
        )
    upload = request.FILES.get("file")
    if upload is None:
        raise ValidationError("请选择上传文件（表单字段名 file）")
    # multipart 可选数值字段 course_id 的空串按未传处理，其余表单字段保留原值校验
    form_raw = {k: v for k, v in request.data.items() if not (k == "course_id" and v == "")}
    form_data = _valid(ResourceUploadFormSerializer, form_raw, is_query=False)
    services.validate_resource_create_fields(form_data)
    obj = services.upload_resource(request.user.id, request.user.edu_level, upload, form_data)
    return ok(services.resource_to_dict(obj), http_status=status.HTTP_201_CREATED, request=request)


@api_view(["PATCH", "PUT", "DELETE"])
def resource_detail(request: Request, pk: int):
    if request.method in ("PATCH", "PUT"):
        data = _valid(ResourceUpdateSerializer, request.data, is_query=False)
        obj = services.update_resource(request.user.id, pk, data)
        return ok(services.resource_to_dict(obj), request=request)
    services.delete_resource(request.user.id, pk)
    return ok(None, request=request)


# ---------------------------------------------------------------- 课表导入
@api_view(["POST"])
def schedule_import(request: Request):
    upload = request.FILES.get("file")
    if upload is None:
        raise ValidationError("请选择课表文件（表单字段名 file）")
    params = _valid(TimetableImportQuerySerializer, request.data)
    report = services.import_schedule_file(request.user.id, params.get("stage_id"), upload)
    SysLog.record(
        request, "schedule_import", target_type="stage", target_id=report["stage_id"],
        created=report["created"], skipped_conflict=report["skipped_conflict"],
        skipped_duplicate=report["skipped_duplicate"],
    )
    return ok(report, request=request)


@api_view(["GET"])
def schedule_import_template(request: Request):
    raw = build_timetable_template_xlsx()
    resp = HttpResponse(
        raw, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    fname = quote("课表导入标准模板.xlsx")
    resp["Content-Disposition"] = f"attachment; filename*=UTF-8''{fname}"
    return resp


# ---------------------------------------------------------------- 课件页图与批注
@api_view(["GET"])
def resource_pages(request: Request, pk: int):
    r = services.visible_resource_or_404(request.user.id, request.user.edu_level, pk)
    data = courseware.get_or_build_pages(r)
    out = {k: v for k, v in data.items() if k != "texts"}
    return ok(out, request=request)


@api_view(["GET"])
def resource_text(request: Request, pk: int):
    r = services.visible_resource_or_404(request.user.id, request.user.edu_level, pk)
    page_no = parse_int_param(request.query_params.get("page_no", "1"), "page_no", min_value=1)
    text = courseware.get_page_text(r, page_no)
    return ok({"resource_id": r.id, "page_no": page_no, "text": text}, request=request)


@api_view(["GET", "POST"])
def resource_notes(request: Request, pk: int):
    r = services.visible_resource_or_404(request.user.id, request.user.edu_level, pk)
    if request.method == "GET":
        page_no = (
            parse_int_param(request.query_params.get("page_no"), "page_no", min_value=1)
            if request.query_params.get("page_no") else None
        )
        return ok(services.list_notes(request.user.id, r, page_no), request=request)
    ser = NoteCreateSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    note = services.create_note(request.user.id, r, ser.validated_data)
    return ok(services.note_to_dict(note), http_status=status.HTTP_201_CREATED, request=request)


@api_view(["PATCH", "PUT", "DELETE"])
def resource_note_detail(request: Request, pk: int):
    if request.method in ("PATCH", "PUT"):
        ser = NoteUpdateSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        note = services.update_note(request.user.id, pk, ser.validated_data)
        return ok(services.note_to_dict(note), request=request)
    services.delete_note(request.user.id, pk)
    return ok(None, request=request)


@api_view(["GET"])
def resource_annotated_pdf(request: Request, pk: int):
    r = services.visible_resource_or_404(request.user.id, request.user.edu_level, pk)
    pdf_bytes = services.export_user_annotated_pdf(request.user.id, r)
    title = r.title[:-4] if r.title.lower().endswith((".pdf", ".ppt")) else r.title
    fname = quote(f"{title}_我的批注.pdf")
    resp = HttpResponse(pdf_bytes, content_type="application/pdf")
    resp["Content-Disposition"] = f"inline; filename*=UTF-8''{fname}"
    return resp
