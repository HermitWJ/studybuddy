"""AI 接口视图：薄层，只做鉴权、入参校验、调用服务与设置 SSE 响应头。"""
import json

from django.http import StreamingHttpResponse
from rest_framework.decorators import api_view, renderer_classes
from rest_framework.renderers import BaseRenderer, BrowsableAPIRenderer, JSONRenderer
from rest_framework.request import Request

from apps.common.models import SysLog
from apps.common.response import ok

from . import quiz, services
from .serializers import (
    AiConfigSaveSerializer,
    AiConfigToggleSerializer,
    EssayGradeSerializer,
    ExplainSerializer,
    GenerateQuestionsSerializer,
    QaSerializer,
)


class EventStreamRenderer(BaseRenderer):
    """声明支持 text/event-stream，避免 DRF 内容协商在返回 SSE 流前抛出 406 NotAcceptable。

    正常流程直接返回 StreamingHttpResponse 不经过 render；render 仅兜底输出 JSON 错误信封。
    """

    media_type = "text/event-stream"
    format = "sse"
    charset = "utf-8"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        return json.dumps(data, ensure_ascii=False).encode("utf-8")


SSE_RENDERERS = [JSONRenderer, BrowsableAPIRenderer, EventStreamRenderer]


def _sse_response(gen) -> StreamingHttpResponse:
    """统一 SSE 响应头；鉴权与参数异常已在此之前由 DRF 处理成 JSON 信封。"""
    resp = StreamingHttpResponse(gen, content_type="text/event-stream; charset=utf-8")
    resp["Cache-Control"] = "no-cache, no-transform"
    resp["X-Accel-Buffering"] = "no"
    return resp


@api_view(["GET", "PUT", "PATCH", "DELETE"])
def ai_config(request: Request):
    if request.method == "GET":
        return ok(services.get_config_dict(request.user.id), request=request)
    if request.method == "PUT":
        ser = AiConfigSaveSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        data = services.save_config(request.user.id, v["api_key"], v["provider"], v["model"])
        SysLog.record(
            request, "ai_config_save", target_type="user_ai_config",
            key_mask=data["key_mask"], provider=data["provider"], model=data["model"],
        )
        return ok(data, request=request)
    if request.method == "PATCH":
        ser = AiConfigToggleSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = services.set_enabled(request.user.id, ser.validated_data["is_enabled"])
        SysLog.record(request, "ai_config_toggle", target_type="user_ai_config", is_enabled=data["is_enabled"])
        return ok(data, request=request)
    services.delete_config(request.user.id)
    SysLog.record(request, "ai_config_delete", target_type="user_ai_config")
    return ok(None, request=request)


@api_view(["POST"])
def ai_config_test(request: Request):
    result = services.test_config(request.user.id)
    SysLog.record(request, "ai_config_test", target_type="user_ai_config", ok=result["ok"], reason=result["reason"])
    return ok(result, request=request)


@api_view(["POST"])
@renderer_classes(SSE_RENDERERS)
def ai_explain(request: Request):
    ser = ExplainSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    return _sse_response(services.prepare_explain(request, ser.validated_data))


@api_view(["POST"])
@renderer_classes(SSE_RENDERERS)
def ai_qa(request: Request):
    ser = QaSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    return _sse_response(services.prepare_qa(request, ser.validated_data))


@api_view(["POST"])
def ai_essay_grade(request: Request):
    ser = EssayGradeSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    data = services.grade_essay(request, ser.validated_data["paper_id"], ser.validated_data["question_id"])
    return ok(data, request=request)


@api_view(["POST"])
def ai_generate_questions(request: Request):
    ser = GenerateQuestionsSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    rid = getattr(request, "request_id", "-")
    data = quiz.generate_questions(request.user, ser.validated_data, rid)
    return ok(data, request=request)
