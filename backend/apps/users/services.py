"""用户注册、登录、设置业务服务。"""
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.common.exceptions import (
    AccountDisabledError,
    ConflictError,
    LoginFailedError,
    TokenInvalidError,
    TooManyRequestsError,
)
from apps.common.models import SysLog

from .models import User, UserSetting

LOGIN_FAIL_LIMIT = 10
LOGIN_FAIL_WINDOW_MIN = 10
USERNAME_MAX_LEN = 64
PASSWORD_MAX_LEN = 128


def issue_tokens(user: User) -> dict:
    """签发访问令牌与刷新令牌，返回与前端 store 对齐的键名。"""
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role
    return {"token": str(refresh.access_token), "refresh": str(refresh)}


@transaction.atomic
def register(username: str, password: str, edu_level: str = "college") -> tuple[User, dict]:
    """注册新用户并自动创建默认设置。"""
    if len(username) > USERNAME_MAX_LEN or len(password) > PASSWORD_MAX_LEN:
        raise ConflictError("用户名或密码长度超限")
    if User.objects.filter(username=username).exists():
        raise ConflictError("用户名已存在")
    try:
        with transaction.atomic():
            user = User.objects.create_user(username=username, password=password, role="student", edu_level=edu_level)
            UserSetting.objects.create(user_id=user.id)
            from apps.ai.models import UserAiConfig
            from apps.ai.services import default_user_ai_config_kwargs

            UserAiConfig.objects.create(user_id=user.id, **default_user_ai_config_kwargs())
    except IntegrityError as exc:
        raise ConflictError("用户名已存在") from exc
    return user, issue_tokens(user)


_DUMMY_HASH = None


def _client_ip(request) -> str:
    """解析客户端 IP：仅当 REMOTE_ADDR 属于受信代理时才采纳 X-Real-IP / X-Forwarded-For 首跳。"""
    from django.conf import settings

    remote = (request.META.get("REMOTE_ADDR") or "")[:64]
    if remote in getattr(settings, "TRUSTED_PROXY_IPS", []):
        real_ip = (request.headers.get("X-Real-IP") or "").strip()
        if real_ip:
            return real_ip[:64]
        xff = request.headers.get("X-Forwarded-For") or ""
        if xff:
            first = xff.split(",")[0].strip()
            if first:
                return first[:64]
    return remote


def login(username: str, password: str, request) -> tuple[User, dict]:
    """登录鉴权：统一错误文案 + IP 失败限流 + 禁用检查。"""
    global _DUMMY_HASH
    ip = _client_ip(request)
    since = timezone.now() - timedelta(minutes=LOGIN_FAIL_WINDOW_MIN)
    fails = SysLog.objects.filter(action="login_failed", ip=ip, created_at__gte=since).count()
    if fails >= LOGIN_FAIL_LIMIT:
        raise TooManyRequestsError("登录失败次数过多，请 10 分钟后再试")

    user = User.objects.filter(username=username).first()
    if user is None:
        # 用户不存在也做一次 bcrypt 比对，避免响应时间差暴露用户名是否存在
        from django.contrib.auth.hashers import check_password, make_password

        if _DUMMY_HASH is None:
            _DUMMY_HASH = make_password("studypath-dummy-timing-check")
        check_password(password, _DUMMY_HASH)
        SysLog.record(
            request, "login_failed", target_type="users", ip=ip,
            detail={"username": username[:USERNAME_MAX_LEN]},
        )
        raise LoginFailedError("账号或密码错误")
    if not user.check_password(password):
        SysLog.record(
            request, "login_failed", target_type="users", ip=ip,
            detail={"username": username[:USERNAME_MAX_LEN]},
        )
        raise LoginFailedError("账号或密码错误")
    if not user.is_active:
        SysLog.record(request, "login_disabled", target_type="users", target_id=user.id, ip=ip)
        raise AccountDisabledError("账号已被禁用")

    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    SysLog.record(request, "login_success", target_type="users", target_id=user.id, ip=ip)
    return user, issue_tokens(user)


def refresh_tokens(refresh_value: str) -> dict:
    """用刷新令牌换新的访问令牌。"""
    try:
        token = RefreshToken(refresh_value)
    except TokenError as exc:
        raise TokenInvalidError("刷新令牌无效或已过期，请重新登录") from exc
    user_id = token.payload.get("user_id")
    user = User.objects.filter(pk=user_id).first() if user_id is not None else None
    if user is None:
        raise TokenInvalidError("刷新令牌对应的账号不存在")
    if not user.is_active:
        raise AccountDisabledError("账号已被禁用")
    access = token.access_token
    access["role"] = user.role
    return {"token": str(access), "refresh": refresh_value}
