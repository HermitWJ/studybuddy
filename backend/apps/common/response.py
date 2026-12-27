"""统一响应信封构造函数。"""
from typing import Any

from django.utils import timezone
from rest_framework.response import Response

from .codes import BizCode


def envelope(
    code: int,
    message: str = "ok",
    data: Any = None,
    request_id: str = "-",
    http_status: int = 200,
) -> Response:
    """构造 {code, message, data, request_id, timestamp} 信封。"""
    return Response(
        {
            "code": code,
            "message": message,
            "data": data,
            "request_id": request_id,
            "timestamp": timezone.localtime().isoformat(),
        },
        status=http_status,
    )


def ok(data: Any = None, http_status: int = 200, request: Any = None) -> Response:
    """业务成功统一出口。"""
    rid = getattr(request, "request_id", "-") if request is not None else "-"
    return envelope(BizCode.SUCCESS, "ok", data, rid, http_status)
