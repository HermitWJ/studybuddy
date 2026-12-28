"""词汇学习视图。"""
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request

from apps.common.exceptions import ForbiddenError, ValidationError
from apps.common.models import SysLog
from apps.common.response import ok
from apps.common.validators import parse_int_param

from . import services
from .serializers import PublicWordBookImportSerializer, ReviewSerializer, WordBookCreateSerializer, WordBookSerializer


@api_view(["GET", "POST"])
def books(request: Request):
    if request.method == "GET":
        scope = request.query_params.get("scope", "all")
        if scope not in ("all", "public", "mine"):
            raise ValidationError("scope 仅支持 all / public / mine")
        return ok(services.visible_books(request.user.id, request.user.edu_level, scope), request=request)
    ser = WordBookCreateSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    v = ser.validated_data
    edu_level = v.get("edu_level") or request.user.edu_level
    if v.get("from_wrong_book"):
        b = services.create_book_from_wrong(
            request.user.id, edu_level, v["title"], v.get("description") or "", v.get("source_book_id")
        )
        return ok(services.book_to_dict(b, None, request.user.id), http_status=status.HTTP_201_CREATED, request=request)
    payload = {**v, "edu_level": edu_level}
    b = services.create_book(request.user.id, payload)
    return ok(services.book_to_dict(b, 0, request.user.id), http_status=status.HTTP_201_CREATED, request=request)


@api_view(["POST"])
def import_public_book(request: Request):
    """管理员上传公共词书（.xlsx / .csv 批量词表），上传即上架、全学段可见。"""
    if request.user.role != "admin":
        raise ForbiddenError("仅管理员可上传公共词书")
    ser = PublicWordBookImportSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    upload = request.FILES.get("file")
    if upload is None:
        raise ValidationError("请选择要上传的词表文件（.xlsx 或 .csv）")
    rows = services.parse_word_file(upload, upload.name)
    b, created, skipped = services.create_public_book_with_words(
        request.user.id, ser.validated_data["title"], ser.validated_data.get("description") or "", rows
    )
    data = services.book_to_dict(b, created, request.user.id)
    data.update({"created": created, "skipped": skipped})
    SysLog.record(
        request, "word_book_import_public", target_type="word_book", target_id=b.id,
        title=b.title, created=created, skipped=skipped,
    )
    return ok(data, http_status=status.HTTP_201_CREATED, request=request)


@api_view(["PATCH", "PUT", "DELETE"])
def book_detail(request: Request, pk: int):
    if request.method in ("PATCH", "PUT"):
        ser = WordBookSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        b = services.update_book(request.user.id, pk, ser.validated_data)
        return ok(services.book_to_dict(b, None, request.user.id), request=request)
    services.delete_book(request.user.id, pk)
    return ok(None, request=request)


@api_view(["GET", "POST"])
def book_words(request: Request, pk: int):
    if request.method == "GET":
        return ok(services.list_book_words(request.user.id, request.user.edu_level, pk), request=request)
    data = request.data if isinstance(request.data, dict) else {}
    items = data.get("items")
    if items is None:
        items = [data]
    if not isinstance(items, list) or not items:
        raise ValidationError("items 须为非空单词数组")
    if len(items) > 500:
        raise ValidationError("单次最多添加 500 个单词")
    result = services.add_words(request.user.id, pk, items)
    return ok(result, http_status=status.HTTP_201_CREATED, request=request)


@api_view(["GET"])
def words(request: Request):
    """复习队列：GET /api/v1/words?book_id=1&limit=20；book_id 缺省时报 40001。"""
    raw_book = request.query_params.get("book_id")
    if not raw_book:
        raise ValidationError("缺少必填参数 book_id")
    book_id = parse_int_param(raw_book, "book_id", min_value=1)
    limit = parse_int_param(request.query_params.get("limit", "20"), "limit", min_value=1, max_value=200)
    return ok(services.review_queue(request.user.id, request.user.edu_level, book_id, limit), request=request)


@api_view(["POST"])
def review(request: Request, pk: int):
    ser = ReviewSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    d = ser.validated_data
    uw = services.review_word(request.user.id, pk, d, edu_level=request.user.edu_level)
    return ok(
        {
            "word_id": uw.word_id,
            "mastery": uw.mastery,
            "review_count": uw.review_count,
            "correct_count": uw.correct_count,
            "next_review_at": uw.next_review_at.isoformat() if uw.next_review_at else None,
        },
        request=request,
    )


@api_view(["GET"])
def wrong_book(request: Request):
    raw_book = request.query_params.get("book_id")
    book_id = parse_int_param(raw_book, "book_id", min_value=1) if raw_book else None
    return ok(services.wrong_words(request.user.id, book_id), request=request)
