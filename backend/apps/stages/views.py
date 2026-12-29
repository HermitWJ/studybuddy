"""阶段与目标视图。"""
from django.db import transaction
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request

from apps.common.permissions import check_stage_writable, get_owned_object
from apps.common.response import ok

from . import services
from .models import Stage
from .serializers import CalendarSerializer, GoalSerializer, StageSerializer


@api_view(["GET", "POST"])
def stages(request: Request):
    if request.method == "GET":
        items = Stage.objects.filter(user_id=request.user.id).order_by("-is_current", "-id")
        return ok(StageSerializer(items, many=True).data, request=request)
    ser = StageSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    payload = {
        **ser.validated_data,
        "edu_level": ser.validated_data.get("edu_level") or request.user.edu_level,
    }
    stage = services.create_stage(request.user.id, payload)
    return ok(StageSerializer(stage).data, http_status=status.HTTP_201_CREATED, request=request)


@api_view(["POST"])
def activate(request: Request, pk: int):
    return ok(StageSerializer(services.activate_stage(request.user.id, pk)).data, request=request)


@api_view(["POST"])
def archive(request: Request, pk: int):
    return ok(StageSerializer(services.archive_stage(request.user.id, pk)).data, request=request)


@api_view(["PUT"])
@transaction.atomic
def calendar(request: Request, pk: int):
    stage = get_owned_object(Stage, pk, request.user.id)
    stage.refresh_from_db(from_queryset=Stage.objects.select_for_update())
    check_stage_writable(stage)
    ser = CalendarSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    stage.first_monday = ser.validated_data["first_monday"]
    stage.save(update_fields=["first_monday", "updated_at"])
    return ok(StageSerializer(stage).data, request=request)


@api_view(["GET", "PUT"])
def goal(request: Request, pk: int):
    if request.method == "GET":
        return ok(GoalSerializer(services.get_goal(request.user.id, pk)).data, request=request)
    ser = GoalSerializer(data=request.data, partial=True)
    ser.is_valid(raise_exception=True)
    g = services.set_goal(request.user.id, pk, ser.validated_data)
    return ok(GoalSerializer(g).data, request=request)
