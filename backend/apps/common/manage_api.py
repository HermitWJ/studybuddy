"""Vue 管理中心。只允许管理公共内容，不返回凭据和学生私有资料。"""
from collections import Counter
from datetime import datetime, time, timedelta
from pathlib import PurePosixPath

from django.core.files.storage import default_storage
from django.db import connection, transaction
from django.db.models import Count
from django.urls import path
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from apps.ai.models import AiCallLog
from .content_import import import_table
from apps.common.exceptions import VersionConflictError, ForbiddenError, NotFoundError, ValidationError
from apps.common.models import SysLog
from apps.common.permissions import IsAdminRole
from apps.common.response import ok
from apps.common.validators import safe_filename, validate_upload
from apps.courses.models import Resource
from apps.exams.models import Question
from apps.stages.models import CheckIn
from apps.users.models import User
from apps.vocab.models import Word, WordBook

ADMIN = [IsAuthenticated, IsAdminRole]
MODELS = {"book": WordBook, "question": Question, "file": Resource}
LEVELS = dict(User._meta.get_field("edu_level").choices)
LOG_LIMIT = 100


class AccountInput(serializers.Serializer):
    role = serializers.ChoiceField(choices=["admin", "student"])
    is_active = serializers.BooleanField()
    edu_level = serializers.ChoiceField(choices=LEVELS)
    version = serializers.DateTimeField()


class ContentInput(serializers.Serializer):
    title = serializers.CharField(max_length=10000)
    detail = serializers.CharField(allow_blank=True, max_length=20000)
    edu_level = serializers.ChoiceField(choices=LEVELS)
    status = serializers.IntegerField(min_value=0, max_value=2)
    words = serializers.CharField(required=False, allow_blank=True, max_length=50000)
    file = serializers.FileField(required=False)
    version = serializers.DateTimeField(required=False)


class BatchInput(serializers.Serializer):
    versions = serializers.DictField(child=serializers.DateTimeField(), required=False)
    ids = serializers.ListField(child=serializers.RegexField(r"^(book|question|file):[1-9][0-9]{0,17}$"),
                                allow_empty=False, max_length=100)
    status = serializers.IntegerField(min_value=0, max_value=2)


def validated(schema, request):
    form = schema(data=request.data)
    form.is_valid(raise_exception=True)
    return form.validated_data


def stamp(value):
    return timezone.localtime(value).strftime("%Y-%m-%d %H:%M")


def account_row(user):
    return dict(id=user.pk, username=user.username, name=user.nickname or user.username,
                role=user.role, level=user.edu_level, active=user.is_active,
                lastLogin=stamp(user.last_login) if user.last_login else None,
                date=stamp(user.created_at)[:10], version=user.updated_at.isoformat())


def content_row(kind, row):
    result = dict(id=f"{kind}:{row.pk}", kind=kind, level=row.edu_level, status=row.status,
                  date=stamp(row.updated_at)[:10], version=row.updated_at.isoformat())
    if kind == "question":
        result.update(title=row.stem, detail=row.answer, qtype=row.qtype)
    elif kind == "book":
        result.update(title=row.title, detail=row.description)
    else:
        result.update(title=row.title, detail=row.category, fileName=PurePosixPath(row.file_path).name)
    return result


@api_view(["GET"])
@permission_classes(ADMIN)
def dashboard(request):
    users = [account_row(u) for u in User.objects.defer("password").order_by("-id")]
    names = {u["id"]: u["username"] for u in users}
    resources = [content_row(k, row) for k, model in MODELS.items()
                 for row in model.objects.filter(owner_id=None)]
    resources.sort(key=lambda r: r["version"], reverse=True)
    logs = [dict(actor=names.get(x.user_id, "系统"), action=x.action,
                 target=f"{x.target_type} {x.target_id or ''}", time=stamp(x.created_at))
            for x in SysLog.objects.order_by("-id")[:LOG_LIMIT]]
    calls = [[names.get(x.user_id, "未知账号"), x.get_biz_type_display(), x.model,
              x.prompt_tokens + x.completion_tokens, f"{x.latency_ms} ms",
              x.get_status_display(), stamp(x.created_at)]
             for x in AiCallLog.objects.order_by("-id")[:LOG_LIMIT]]
    days = [timezone.localdate() - timedelta(days=i) for i in reversed(range(30))]
    # 本机 MySQL 可能未载入时区表，使用带索引条件的 UTC 边界后按本地日期分组。
    start = timezone.make_aware(datetime.combine(days[0], time.min))
    created = User.objects.filter(created_at__gte=start).values_list("created_at", flat=True)
    registered = Counter(timezone.localdate(value) for value in created)
    checks = dict(CheckIn.objects.filter(checkin_date__gte=days[0]).values_list("checkin_date")
                  .annotate(n=Count("pk")))
    return ok(dict(database=connection.vendor, users=users, resources=resources, logs=logs, calls=calls,
                   logCount=SysLog.objects.count(),
                   days=[d.strftime("%m/%d") for d in days],
                   series=[[counts.get(day, 0) for day in days] for counts in (registered, checks)]),
              request=request)


def check_version(row, data):
    if row.updated_at != data.get("version"):
        raise VersionConflictError("记录已变化，请刷新后重试")


@api_view(["PATCH"])
@permission_classes(ADMIN)
@transaction.atomic
def account(request, pk):
    data = validated(AccountInput, request)
    locked = User.objects.select_for_update().filter(pk__in=[request.user.pk, pk]).order_by("pk")
    users = {u.pk: u for u in locked}
    if not users.get(request.user.pk) or not users[request.user.pk].is_staff:
        raise ForbiddenError("管理员权限已变化")
    user = users.get(pk)
    if not user:
        raise NotFoundError("账号不存在")
    if pk == request.user.pk and (not data["is_active"] or data["role"] != "admin"):
        raise ValidationError("不能停用自己的账号或取消自己的管理员权限")
    check_version(user, data)
    fields = ["role", "is_active", "edu_level"]
    for key in fields:
        setattr(user, key, data[key])
    user.save(update_fields=[*fields, "updated_at"])
    SysLog.record(request, "更新账号", "users", pk, role=user.role, active=user.is_active, level=user.edu_level)
    return ok(account_row(user), request=request)


def public_row(kind, pk):
    if kind not in MODELS:
        raise NotFoundError("未知资源类型")
    row = MODELS[kind].objects.select_for_update().filter(pk=pk, owner_id=None).first()
    if not row:
        raise NotFoundError("公共资源不存在")
    return row


def add_words(book, text):
    # 按拼写追加或更正释义，不删除学习记录引用的词条。
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split(maxsplit=1)
        if len(parts) != 2 or len(parts[0]) > 64 or len(parts[1]) > 255:
            raise ValidationError("每行填写单词和释义，分别不超过 64 和 255 个字符")
        spelling, meaning = parts
        matches = Word.objects.filter(book_id=book.pk, spelling=spelling)
        if matches.count() > 1:
            raise ValidationError("存在多个同拼写词条，请在 Django 后台编辑")
        matches.update_or_create(defaults={"meaning": meaning}, book_id=book.pk, spelling=spelling)


@api_view(["POST", "PUT"])
@permission_classes(ADMIN)
def content(request, kind, pk=None):
    if pk == 0 or kind not in MODELS or (request.method == "POST") != (pk is None):
        raise NotFoundError("资源路径错误")
    data = validated(ContentInput, request)
    stored = None
    try:
        with transaction.atomic():
            row = public_row(kind, pk) if pk else MODELS[kind](creator_id=request.user.pk)
            if pk:
                check_version(row, data)
            row.status, row.edu_level = data["status"], data["edu_level"]
            title, detail = data["title"], data["detail"]
            if kind == "book":
                if len(title) > 100 or len(detail) > 255:
                    raise ValidationError("词书标题最多 100 字，描述最多 255 字")
                row.title, row.description = title, detail
                if not pk:
                    row.source = "public"
            elif kind == "question":
                if not detail:
                    raise ValidationError("请填写参考答案")
                if pk is None:
                    row.qtype = "essay"
                elif row.qtype != "essay" and detail != row.answer:
                    raise ValidationError("请在 Django 后台维护该题型的答案与选项")
                row.stem, row.answer = title, detail
            else:
                if len(title) > 150 or len(detail) > 64:
                    raise ValidationError("课件标题最多 150 字，分类最多 64 字")
                row.title, row.category = title, detail
                upload = data.get("file")
                if upload and pk and row.file_path:
                    raise ValidationError("请新建课件，避免原批注与替换后的文件错位")
                if upload:
                    row.file_type = validate_upload(upload).lstrip(".")
                    stored = default_storage.save(f"resources/{safe_filename(upload)}", upload)
                    row.file_path, row.file_size = stored, upload.size
                elif not pk:
                    raise ValidationError("请选择课件文件")
            row.save()
            if kind == "book":
                add_words(row, data.get("words", ""))
            SysLog.record(request, "编辑资源" if pk else "新增资源", kind, row.pk, status=row.status)
            result = content_row(kind, row)
    except Exception:
        if stored:
            default_storage.delete(stored)
        raise
    return ok(result, request=request)


@api_view(["POST"])
@permission_classes(ADMIN)
@transaction.atomic
def publish(request):
    data = validated(BatchInput, request)
    changed = []
    for key in sorted(set(data["ids"])):
        kind, pk = key.split(":")
        row = public_row(kind, int(pk))
        if "versions" in data:
            check_version(row, {"version": data["versions"].get(key)})
        if row.status != data["status"]:
            row.status = data["status"]
            row.save(update_fields=["status", "updated_at"])
            SysLog.record(request, "调整发布状态", kind, row.pk, status=row.status)
            changed.append(content_row(kind, row))
    return ok(changed, request=request)


@api_view(["POST"])
@permission_classes(ADMIN)
def experiment(request):
    from .lab import run_experiment

    if not isinstance(request.data, dict) or set(request.data) != {"kind"}:
        raise ValidationError("仅接受实验编号")
    kind = request.data["kind"]
    result = run_experiment(kind)
    SysLog.record(request, "运行实验", "lab", kind=kind)
    return ok(result, request=request)


urlpatterns = [
    path("api/v1/manage/import/<str:kind>", import_table),
    path("api/v1/manage/lab", experiment),
    path("api/v1/manage/dashboard", dashboard),
    path("api/v1/manage/users/<int:pk>", account),
    path("api/v1/manage/publish", publish),
    path("api/v1/manage/resources/<str:kind>", content),
    path("api/v1/manage/resources/<str:kind>/<int:pk>", content),
]
