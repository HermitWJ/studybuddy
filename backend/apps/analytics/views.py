"""统计分析、健康检查与报告导出视图。"""
import shutil
import tempfile

from django.conf import settings
from django.db import connection
from django.http import HttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request

from apps.common.codes import BizCode
from apps.common.response import envelope, ok

from . import services


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request: Request):
    """新健康检查：DB SELECT 1、磁盘使用率、media 可写性。"""
    db_ok = True
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
            db_ok = cur.fetchone()[0] == 1
    except Exception:  # noqa: BLE001
        db_ok = False

    usage = shutil.disk_usage(str(settings.MEDIA_ROOT))
    disk_ratio = round(usage.used / usage.total, 4)
    media_writable = False
    try:
        with tempfile.NamedTemporaryFile(dir=str(settings.MEDIA_ROOT), delete=True):
            media_writable = True
    except OSError:
        media_writable = False

    payload = {"db": db_ok, "media_writable": media_writable, "disk_usage": disk_ratio}
    rid = getattr(request, "request_id", "-")
    if db_ok and media_writable:
        return ok(payload, request=request)
    return envelope(BizCode.SERVICE_UNAVAILABLE, "依赖服务暂不可用", payload, rid, 503)


@api_view(["GET"])
def overview(request: Request):
    return ok(services.overview(request.user.id), request=request)


@api_view(["GET"])
def export_report(request: Request):
    """CSV 导出（attachment，UTF-8 BOM 由编码参数保证仅一个）。"""
    month = request.query_params.get("month", "")
    csv_text = services.export_csv(request.user.id, month)
    resp = HttpResponse(csv_text.encode("utf-8-sig"), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="report_{month}.csv"'
    return resp
