"""用户与认证视图。"""
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request

from apps.common.exceptions import ValidationError
from apps.common.response import ok
from apps.common.validators import safe_filename, validate_avatar
from django.core.files.storage import default_storage
from django.db import transaction

from . import services
from .models import UserSetting
from .serializers import (
    LoginSerializer,
    RefreshSerializer,
    RegisterSerializer,
    UserProfileSerializer,
    UserSettingSerializer,
)


@api_view(["POST"])
@permission_classes([AllowAny])
def register(request: Request):
    ser = RegisterSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    user, tokens = services.register(**ser.validated_data)
    return ok(
        {**tokens, "user": UserProfileSerializer(user).data},
        http_status=status.HTTP_201_CREATED,
        request=request,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def login(request: Request):
    ser = LoginSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    user, tokens = services.login(request=request, **ser.validated_data)
    return ok({**tokens, "user": UserProfileSerializer(user).data}, request=request)


@api_view(["POST"])
@permission_classes([AllowAny])
def refresh(request: Request):
    ser = RefreshSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    return ok(services.refresh_tokens(ser.validated_data["refresh"]), request=request)


@api_view(["GET", "PUT"])
def me(request: Request):
    """GET 返回 {user, setting}；PUT 更新名片与可选 setting 字段并返回同样结构。"""
    setting, _ = UserSetting.objects.get_or_create(user_id=request.user.id)
    if request.method == "PUT":
        ser = UserProfileSerializer(request.user, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        s_ser = None
        if "setting" in request.data:
            if not isinstance(request.data["setting"], dict):
                raise ValidationError("setting 须为对象")
            s_ser = UserSettingSerializer(setting, data=request.data["setting"], partial=True)
            s_ser.is_valid(raise_exception=True)
        elif any(k in request.data for k in ("weekly_goal_min", "remind_time", "notify_enabled")):
            s_ser = UserSettingSerializer(setting, data=request.data, partial=True)
            s_ser.is_valid(raise_exception=True)
        # 两个序列化器全部校验通过后再原子写入，避免名片部分落库
        with transaction.atomic():
            ser.save()
            if s_ser is not None:
                s_ser.save()
        setting.refresh_from_db()
    return ok(
        {
            "user": UserProfileSerializer(request.user).data,
            "setting": UserSettingSerializer(setting).data,
        },
        request=request,
    )


@api_view(["POST"])
def upload_avatar(request: Request):
    """头像上传（M1-02 辅助接口）。"""
    upload = request.FILES.get("file")
    if upload is None:
        raise ValidationError("请选择头像文件")
    ext = validate_avatar(upload)
    path = default_storage.save(f"avatars/{safe_filename(upload)}", upload)
    request.user.avatar = path
    request.user.save(update_fields=["avatar", "updated_at"])
    return ok({"avatar": request.user.avatar, "url": f"/media/{path}"}, request=request)
