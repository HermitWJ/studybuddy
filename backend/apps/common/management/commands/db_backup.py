"""停写窗口内备份 MySQL 基表和本地媒体，或核对已恢复的独立数据库。"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def media_tree(directory):
    if not directory.is_dir():
        raise CommandError("媒体目录不存在")
    return {p.relative_to(directory).as_posix(): digest(p) for p in directory.rglob("*") if p.is_file()}


def view_names():
    with connection.cursor() as cur:
        cur.execute("SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema=DATABASE() AND table_type='VIEW' ORDER BY table_name")
        return [r[0] for r in cur.fetchall()]


def inventory():
    """小规模课设库。主键排序，按列比较值，不依赖 InnoDB 统计估值。"""
    records = {}
    with connection.cursor() as cur:
        cur.execute("SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema=DATABASE() AND table_type='BASE TABLE' ORDER BY table_name")
        names = [row[0] for row in cur.fetchall()]
        for table in names:
            if not table.replace("_", "").isalnum():
                raise CommandError("请核对数据库中的非标准表名")
            cur.execute(f"SELECT * FROM {connection.ops.quote_name(table)} ORDER BY 1")
            checksum = hashlib.sha256()
            count = 0
            for row in cur:
                checksum.update(json.dumps(row, default=str, ensure_ascii=False).encode())
                count += 1
            records[table] = [count, checksum.hexdigest()]
        cur.execute("SELECT table_name, constraint_name, constraint_type FROM information_schema.table_constraints "
                    "WHERE table_schema=DATABASE() ORDER BY table_name,constraint_name,constraint_type")
        constraints = [list(r) for r in cur.fetchall()]
        cur.execute("SELECT table_name,index_name,seq_in_index,column_name,non_unique,index_type "
                    "FROM information_schema.statistics WHERE table_schema=DATABASE() "
                    "ORDER BY table_name,index_name,seq_in_index")
        indexes = [list(r) for r in cur.fetchall()]
    return {"records": records, "constraints": constraints, "indexes": indexes, "views": view_names()}


def dump(path, tables):
    cfg = connection.settings_dict
    binary = shutil.which("mysqldump")
    if not binary or not tables:
        raise CommandError("找不到 mysqldump 或库中没有基表")
    args = [
        binary, "--no-defaults", "--single-transaction", "--set-gtid-purged=OFF", "--skip-lock-tables",
        "--skip-add-locks", "--skip-add-drop-table", "--no-tablespaces", "--skip-triggers", "--hex-blob",
        "--default-character-set=utf8mb4", "--host=" + cfg["HOST"], "--port=" + str(cfg["PORT"]),
        "--user=" + cfg["USER"], "--result-file=" + str(path), cfg["NAME"], *tables,
    ]
    subprocess.run(args, env={**os.environ, "MYSQL_PWD": cfg["PASSWORD"]}, check=True)


def verify(folder, restored):
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
    target = connection.settings_dict["NAME"]
    if target == manifest["source"] or not target.startswith("restore_"):
        raise CommandError("只允许在单独的 restore_ 库上核验")
    if digest(folder / "database.sql") != manifest["sql"]:
        raise CommandError("备份 SQL 文件发生变化")
    if manifest.get("views_sql") and digest(folder / "report_views.sql") != manifest["views_sql"]:
        raise CommandError("视图脚本摘要不一致")
    if inventory() != manifest["database"]:
        raise CommandError("恢复库行数、内容或约束清单与备份不一致")
    if not restored or restored.resolve() in {
        (settings.BASE_DIR / "media").resolve(), (folder / "media").resolve(),
        (settings.BASE_DIR / ".preview" / "media").resolve(),
    }:
        raise CommandError("请用 --restored-media 指定独立的恢复目录")
    if media_tree(folder / "media") != manifest["media"]:
        raise CommandError("备份的媒体文件发生变化")
    if media_tree(restored) != manifest["media"]:
        raise CommandError("恢复的媒体文件与备份不一致")
    return len(manifest["database"]["records"]), len(manifest["media"])


class Command(BaseCommand):
    help = "停止写入后创建逻辑备份，或 --verify 复核已恢复的独立库，绝不在线覆盖"

    def add_arguments(self, parser):
        parser.add_argument("--verify", type=Path)
        parser.add_argument("--restored-media", type=Path)

    def handle(self, *args, **options):
        if connection.vendor != "mysql":
            raise CommandError("只支持 MySQL")
        if options["verify"]:
            tables, files = verify(options["verify"], options["restored_media"])
            self.stdout.write(f"已核对 {tables} 张基表、约束清单及 {files} 个文件")
            return
        folder = Path.home() / "StudyPathBackups" / (timezone.localtime().strftime("mysql-%Y%m%d-%H%M%S-")
                                                    + uuid4().hex[:6])
        folder.mkdir(parents=True, mode=0o700)
        source = Path(settings.MEDIA_ROOT)
        db, media = inventory(), media_tree(source)
        path = folder / "database.sql"
        dump(path, db["records"].keys())
        shutil.copytree(source, folder / "media")
        if inventory() != db or media_tree(folder / "media") != media or media_tree(source) != media:
            raise CommandError("备份期间数据发生变化，本次未签发清单，请暂停写入后重试")
        manifest = dict(database=db, media=media, sql=digest(path), source=connection.settings_dict["NAME"])
        if db["views"]:
            if db["views"] != ["v_admin_ai_daily", "v_paper_results", "v_stage_tasks"]:
                raise CommandError("数据库包含非项目视图，请单独导出并核对定义")
            views = folder / "report_views.sql"
            shutil.copyfile(settings.BASE_DIR / "sql" / views.name, views)
            manifest["views_sql"] = digest(views)
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
        self.stdout.write(str(folder))
