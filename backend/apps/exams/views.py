"""题库与测评视图。"""
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request

from apps.common.exceptions import ValidationError
from apps.common.models import SysLog
from apps.common.response import ok
from apps.common.validators import clean_query_params

from . import services
from .serializers import (
    AnswersSerializer,
    ComposeSerializer,
    PaperQuerySerializer,
    QuestionQuerySerializer,
    QuestionSerializer,
)


@api_view(["GET", "POST"])
def questions(request: Request):
    if request.method == "GET":
        ser = QuestionQuerySerializer(data=clean_query_params(request.query_params))
        ser.is_valid(raise_exception=True)
        items = services.list_questions(request.user.id, request.user.edu_level, ser.validated_data)
        return ok(items, request=request)
    ser = QuestionSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    q = services.create_question(request.user.id, request.user.edu_level, ser.validated_data)
    return ok(services.question_to_dict(q, request.user.id), http_status=status.HTTP_201_CREATED, request=request)


@api_view(["PATCH", "PUT", "DELETE"])
def question_detail(request: Request, pk: int):
    if request.method in ("PATCH", "PUT"):
        ser = QuestionSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        q = services.update_question(request.user.id, pk, ser.validated_data)
        return ok(services.question_to_dict(q, request.user.id), request=request)
    return ok(services.delete_question(request.user.id, pk), request=request)


@api_view(["GET", "POST"])
def papers(request: Request):
    if request.method == "GET":
        ser = PaperQuerySerializer(data=clean_query_params(request.query_params))
        ser.is_valid(raise_exception=True)
        return ok(services.list_papers(request.user.id, ser.validated_data), request=request)
    ser = ComposeSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    paper = services.compose_paper(request.user.id, request.user.edu_level, ser.validated_data)
    return ok(services.paper_detail(request.user.id, paper.id), http_status=status.HTTP_201_CREATED, request=request)


@api_view(["GET"])
def paper_detail(request: Request, pk: int):
    return ok(services.paper_detail(request.user.id, pk), request=request)


@api_view(["PUT", "POST"])
def save_draft(request: Request, pk: int):
    ser = AnswersSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    return ok(services.save_draft(request.user.id, pk, ser.validated_data["answers"]), request=request)


@api_view(["POST"])
def submit(request: Request, pk: int):
    ser = AnswersSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    result = services.submit_paper(request.user.id, pk, ser.validated_data["answers"])
    SysLog.record(request, "paper_submit", "paper", pk, score=result["score"])
    return ok(result, request=request)


@api_view(["GET"])
def wrong_list(request: Request):
    raw_m = request.query_params.get("is_mastered")
    if raw_m not in (None, "", "all", "0", "1", "true", "false", "True", "False"):
        raise ValidationError("is_mastered 仅支持 0 / 1 / true / false / all")
    is_mastered = None if raw_m in (None, "", "all") else raw_m in ("1", "true", "True")
    return ok(services.wrong_book_list(request.user.id, is_mastered), request=request)


@api_view(["POST"])
def toggle_mastered(request: Request, question_id: int):
    return ok(services.toggle_wrong_mastered(request.user.id, question_id), request=request)
