"""课程、课表与资料视图。"""
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request

from apps.common.exceptions import ValidationError
from apps.common.response import ok
from apps.common.validators import clean_query_params

from . import services
from .serializers import (
    CourseListQuerySerializer,
    CourseSerializer,
    ResourceListQuerySerializer,
    ResourceUpdateSerializer,
    ResourceUploadFormSerializer,
    ScheduleListQuerySerializer,
    ScheduleSerializer,
)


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
