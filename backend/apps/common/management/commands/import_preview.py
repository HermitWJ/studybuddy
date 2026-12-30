"""从同版本或二期 SQLite 导入空 MySQL，媒体文件必须已复制到目标目录。"""
from collections import OrderedDict
import hashlib
import math
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, connections, transaction

from apps.ai.crypto import decrypt_api_key
from apps.exams.services import freeze_question


TABLES = """
users user_setting stage goal check_in course schedule_item resource resource_note video_record
task subtask focus_session word_book word user_word review_log question paper paper_question
answer_record wrong_book wrong_collection wrong_collection_item user_ai_config ai_call_log sys_log
""".split()


def _models():
    models = {m._meta.db_table: m for m in apps.get_models()}
    return OrderedDict((name, models[name]) for name in TABLES)


def _source(path):
    if not path.is_file():
        raise CommandError("找不到 SQLite 备份")
    connections.databases["original"] = {
        **connections.databases["default"], "ENGINE": "django.db.backends.sqlite3",
        "NAME": path.resolve().as_uri() + "?mode=ro", "OPTIONS": {"uri": True},
        "USER": "", "PASSWORD": "", "HOST": "", "PORT": "",
    }
    db = connections["original"]
    with db.cursor() as cursor:
        cursor.execute("PRAGMA integrity_check")
        if cursor.fetchone()[0] != "ok":
            raise CommandError("SQLite 完整性检查未通过")
        if "core_task" in db.introspection.table_names():
            cursor.execute("SELECT count(*) FROM core_task")
            if cursor.fetchone()[0]:
                raise CommandError("旧脚手架有数据，需单独核对")
    return db


def _verify_media(source, relpath):
    if not relpath or relpath.startswith(("http://", "https://")):
        return
    hashes = []
    for root in (source.parent / "media", Path(settings.MEDIA_ROOT)):
        path = (root / relpath).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file():
            raise CommandError("文件缺失或路径不合法，请先核对 media")
        with path.open("rb") as stream:
            hashes.append(hashlib.file_digest(stream, "sha256").digest())
    if hashes[0] != hashes[1]:
        raise CommandError("媒体文件内容不一致")


def _same_coordinates(a, b):
    # MySQL 二进制 JSON 与 SQLite 文本 JSON 解码浮点数时可能相差末位。
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same_coordinates(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same_coordinates(a[k], b[k]) for k in a)
    if type(a) is float and type(b) is float:
        return math.isclose(a, b, rel_tol=0, abs_tol=1e-14)
    return a == b


def _copy_table(db, source, name, model):
    with db.cursor() as cur:
        columns = {col.name for col in db.introspection.get_table_description(cur, name)}
    fields = [f for f in model._meta.concrete_fields if not f.generated and f.column in columns]
    keys = [f.attname for f in fields]
    rows = model.objects.using("original").values(*keys).order_by("pk")
    count = 0
    for values in rows.iterator(chunk_size=500):
        if name == "user_ai_config" and values["api_key_cipher"]:
            decrypt_api_key(values["api_key_cipher"])
        if name in ("resource", "users"):
            _verify_media(source, values.get("file_path") or values.get("avatar"))
        if name == "paper_question" and not values.get("snapshot"):
            question = apps.get_model("exams", "Question").objects.get(pk=values["question_id"])
            values["snapshot"] = freeze_question(question)
        obj = model(**values)
        obj.save_base(using="default", raw=True, force_insert=True)
        actual = model.objects.values(*values.keys()).get(pk=obj.pk)
        mismatch = [key for key, value in values.items() if value != actual[key]]
        if mismatch == ["rects"] and _same_coordinates(values["rects"], actual["rects"]):
            mismatch = []
        if mismatch:
            raise CommandError(f"{name} 逐字段复核未通过，行号 {obj.pk}，字段 {mismatch}")
        count += 1
    if model.objects.count() != count:
        raise CommandError(f"{name} 行数不一致")
    return count


class Command(BaseCommand):
    help = "只读 SQLite，迁入空 MySQL。须先复制同一备份的 media，未指定 --apply 仅核对环境"

    def add_arguments(self, parser):
        parser.add_argument("source", type=Path)
        parser.add_argument("--apply", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        if connection.vendor != "mysql":
            raise CommandError("目标必须是 MySQL")
        models = _models()
        if any(m.objects.exists() for m in models.values()):
            raise CommandError("目标包含业务记录，拒绝覆盖或重复导入")
        source = options["source"]
        db = _source(source)
        try:
            if not options["apply"]:
                self.stdout.write("目标为空且源文件完整，尚未写入")
                return
            total = 0
            with transaction.atomic(using="original"):
                for name, model in models.items():
                    count = _copy_table(db, source, name, model)
                    self.stdout.write(f"{name} {count}")
                    total += count
            self.stdout.write(f"已逐行核对 {len(models)} 张业务表，共 {total} 行")
        finally:
            db.close()
