"""DRF 全局异常处理器。"""
import logging

from django.db import IntegrityError, InterfaceError, OperationalError
from django.http import Http404
from rest_framework import exceptions as drf_exc
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_default_handler

from .codes import BizCode
from .exceptions import BusinessException
from .response import envelope

log = logging.getLogger("studypath")


def _normalize_drf(exc: Exception, resp: Response, rid: str, has_auth_header: bool = False) -> Response:
    """将 DRF 已知异常映射为 29 业务码信封。"""
    status_code = resp.status_code
    detail = resp.data
    msg = "请求处理失败"
    data = None

    if isinstance(exc, drf_exc.NotAuthenticated):
        code = BizCode.TOKEN_INVALID if has_auth_header else BizCode.TOKEN_MISSING
        msg = "登录凭证无效或已过期" if has_auth_header else "请先登录后再访问"
    elif isinstance(exc, drf_exc.AuthenticationFailed):
        code = BizCode.TOKEN_INVALID
        msg = "登录凭证无效或已过期"
    elif isinstance(exc, drf_exc.PermissionDenied):
        code = BizCode.ROLE_DENIED
        msg = str(detail.get("detail", "无权限访问")) if isinstance(detail, dict) else "无权限访问"
    elif isinstance(exc, drf_exc.NotFound):
        code = BizCode.RESOURCE_NOT_FOUND
        msg = "资源不存在"
    elif isinstance(exc, drf_exc.MethodNotAllowed):
        code = BizCode.METHOD_NOT_ALLOWED
        msg = "请求方法不支持"
    elif isinstance(exc, drf_exc.Throttled):
        code = BizCode.TOO_MANY_REQUESTS
        msg = "请求过于频繁，请稍后再试"
    else:
        code = BizCode.PARAM_INVALID
        if isinstance(detail, dict) and "detail" in detail:
            msg = str(detail["detail"])
        else:
            msg = "参数校验失败"
            data = {"field_errors": detail}

    return envelope(code, msg, data, rid, status_code)


def _log_extra(request, status_code: int, biz_code: int | None = None) -> dict:
    # 只读取已完成认证的缓存 _user，避免访问 request.user 属性在认证异常后二次触发 authenticate
    user = getattr(request, "_user", None)
    uid = getattr(user, "id", None) if user is not None and getattr(user, "is_authenticated", False) else None
    return {
        "rid": getattr(request, "request_id", "-"),
        "uid": uid,
        "method": getattr(request, "method", ""),
        "path": getattr(request, "path", ""),
        "status": status_code,
        "biz_code": biz_code,
    }


def custom_exception_handler(exc: Exception, ctx: dict) -> Response | None:
    """统一异常出口：4xx WARN，5xx ERROR，响应始终携带 request_id。"""
    request = ctx["request"]
    rid = getattr(request, "request_id", "-")

    if isinstance(exc, BusinessException):
        extra = _log_extra(request, exc.http_status, exc.code)
        log_func = log.error if exc.http_status >= 500 else log.warning
        log_func("biz_error rid=%s code=%s msg=%s", rid, exc.code, exc.message, extra=extra)
        return envelope(exc.code, exc.message, exc.data, rid, exc.http_status)

    if isinstance(exc, IntegrityError):
        log.error("db_integrity rid=%s", rid, exc_info=True, extra=_log_extra(request, 500, BizCode.DB_ERROR))
        return envelope(BizCode.DB_ERROR, "数据冲突，请刷新后重试", None, rid, 500)

    if isinstance(exc, (OperationalError, InterfaceError)):
        log.error(
            "db_unavailable rid=%s", rid, exc_info=True, extra=_log_extra(request, 503, BizCode.SERVICE_UNAVAILABLE)
        )
        return envelope(BizCode.SERVICE_UNAVAILABLE, "服务暂不可用，请稍后重试", None, rid, 503)

    if isinstance(exc, Http404):
        log.warning("http_404 rid=%s", rid, extra=_log_extra(request, 404, BizCode.RESOURCE_NOT_FOUND))
        return envelope(BizCode.RESOURCE_NOT_FOUND, "资源不存在", None, rid, 404)

    resp = drf_default_handler(exc, ctx)
    if resp is not None:
        has_auth = bool(request.headers.get("Authorization")) if hasattr(request, "headers") else False
        normalized = _normalize_drf(exc, resp, rid, has_auth)
        biz_code = normalized.data.get("code") if isinstance(normalized.data, dict) else None
        extra = _log_extra(request, resp.status_code, biz_code)
        if resp.status_code >= 500:
            log.error("drf_error rid=%s status=%s", rid, resp.status_code, extra=extra)
        else:
            log.warning("drf_error rid=%s status=%s", rid, resp.status_code, extra=extra)
        return normalized

    log.exception("unhandled_error rid=%s", rid, extra=_log_extra(request, 500, BizCode.INTERNAL_ERROR))
    return envelope(BizCode.INTERNAL_ERROR, "系统开小差了，请稍后重试", None, rid, 500)
