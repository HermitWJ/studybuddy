"""任务与专注视图。"""
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request

from apps.common.exceptions import ValidationError
from apps.common.response import ok
from apps.common.validators import clean_query_params

from . import services
from .serializers import (
    FocusFinishSerializer,
    FocusHistoryQuerySerializer,
    FocusStartSerializer,
    TaskQuerySerializer,
    TaskSerializer,
    TaskVersionSerializer,
)


def _valid_query(serializer_cls, query_params) -> dict:
    ser = serializer_cls(data=clean_query_params(query_params))
    ser.is_valid(raise_exception=True)
    return ser.validated_data


@api_view(["GET", "POST"])
def tasks(request: Request):
    if request.method == "GET":
        filters = _valid_query(TaskQuerySerializer, request.query_params)
        return ok(services.list_tasks(request.user.id, filters), request=request)
    ser = TaskSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    t = services.create_task(request.user.id, ser.validated_data)
    return ok(services.task_to_dict(t), http_status=status.HTTP_201_CREATED, request=request)


@api_view(["PATCH", "PUT", "DELETE"])
def task_detail(request: Request, pk: int):
    if request.method in ("PATCH", "PUT"):
        ser = TaskSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        t = services.update_task(request.user.id, pk, ser.validated_data)
        return ok(services.task_to_dict(t), request=request)
    services.delete_task(request.user.id, pk, **_valid_query(TaskVersionSerializer, request.query_params))
    return ok(None, request=request)


@api_view(["PATCH"])
def toggle(request: Request, pk: int):
    t = services.toggle_task(request.user.id, pk, **_valid_query(TaskVersionSerializer, request.data))
    return ok(
        {
            "id": t.id,
            "status": t.status,
            "version": t.version,
            "completed_at": t.completed_at.isoformat() if t.completed_at else None,
        },
        request=request,
    )


@api_view(["GET", "POST"])
def focus_start_or_history(request: Request):
    """GET 返回专注历史；POST 开始一段专注（路径与 /focus-sessions/history 分离见 urls_focus）。"""
    if request.method == "GET":
        filters = _valid_query(FocusHistoryQuerySerializer, request.query_params)
        return ok(services.history_focus(request.user.id, filters), request=request)
    ser = FocusStartSerializer(data=request.data if isinstance(request.data, dict) else {})
    ser.is_valid(raise_exception=True)
    s = services.start_focus(request.user.id, ser.validated_data["task_id"])
    return ok(services.focus_to_dict(s), http_status=status.HTTP_201_CREATED, request=request)


@api_view(["GET"])
def focus_history(request: Request):
    filters = _valid_query(FocusHistoryQuerySerializer, request.query_params)
    return ok(services.history_focus(request.user.id, filters), request=request)


@api_view(["PATCH"])
def finish(request: Request, pk: int):
    ser = FocusFinishSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    d = ser.validated_data
    s = services.finish_focus(
        request.user.id,
        pk,
        d["paused_min"],
        d["duration_min"],
        d["abandon"],
    )
    return ok(services.focus_to_dict(s), request=request)


@api_view(["PATCH"])
def pause(request: Request, pk: int):
    action = request.data.get("action", "pause")
    if action not in ("pause", "resume"):
        raise ValidationError("action 仅支持 pause 或 resume")
    s = services.pause_focus(request.user.id, pk, action)
    return ok(services.focus_to_dict(s), request=request)
