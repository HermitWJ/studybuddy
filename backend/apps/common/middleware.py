"""Request-ID 中间件与 JSON 行日志格式化。"""
import json
import logging
import logging.handlers
import time
from uuid import uuid4

from django.utils import timezone

log = logging.getLogger("studypath")


class SafeTimedRotatingFileHandler(logging.handlers.TimedRotatingFileHandler):
    """兼容 Windows 文件占用的按天切割日志：文件被其他进程（如 runserver 重载父进程）打开时跳过本次切割，顺延到下一次。"""

    def doRollover(self):
        try:
            super().doRollover()
        except PermissionError:
            if self.stream is None and not self.delay:
                self.stream = self._open()
            self.rolloverAt = self.computeRollover(int(time.time()))


class JsonLogFormatter(logging.Formatter):
    """单行 JSON 日志输出。"""

    def format(self, record: logging.LogRecord) -> str:
        data = {
            "ts": timezone.localtime().isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "rid": getattr(record, "rid", "-"),
            "uid": getattr(record, "uid", None),
            "method": getattr(record, "method", ""),
            "path": getattr(record, "path", ""),
            "status": getattr(record, "status", None),
            "code": getattr(record, "biz_code", None),
            "ms": getattr(record, "ms", None),
            "msg": record.getMessage(),
        }
        if record.exc_info:
            data["traceback"] = self.formatException(record.exc_info)
        return json.dumps(data, ensure_ascii=False)


class RequestIdMiddleware:
    """生成或透传 X-Request-Id，记录访问日志与慢请求。"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        raw_rid = request.headers.get("X-Request-Id") or ""
        # 规范化外部传入的 rid：剥离控制字符并限制长度，与 sys_log.request_id(64) 对齐
        rid = "".join(ch for ch in raw_rid.strip() if ch.isprintable())[:64]
        if not rid:
            rid = str(uuid4())
        request.request_id = rid
        start = time.perf_counter()
        response = self.get_response(request)
        cost_ms = int((time.perf_counter() - start) * 1000)
        response["X-Request-Id"] = rid

        body = getattr(response, "data", None)
        extra = {
            "rid": rid,
            "uid": getattr(getattr(request, "user", None), "id", None),
            "method": request.method,
            "path": request.path,
            "status": response.status_code,
            "biz_code": body.get("code") if isinstance(body, dict) else None,
            "ms": cost_ms,
        }
        if cost_ms > 1000:
            log.warning("slow_request path=%s cost=%sms", request.path, cost_ms, extra=extra)
        elif response.status_code >= 500:
            log.error("http_5xx path=%s", request.path, extra=extra)
        elif response.status_code >= 400:
            log.warning("http_4xx path=%s", request.path, extra=extra)
        else:
            log.info("access path=%s", request.path, extra=extra)
        return response
