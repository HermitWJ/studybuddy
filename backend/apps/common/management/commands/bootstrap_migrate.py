"""幂等迁移引导命令。

兼容两种场景：
1. 全新空库：直接调用标准 migrate。
2. 已跑过脚手架默认 auth/admin 迁移的旧库：admin.0001 已应用且依赖新的 users.0001，
   先用 Migration.apply 单独执行 users.0001 的 DDL 并登记迁移记录（users 模型无物理外键），
   再执行标准 migrate 完成其余表与索引。
"""
from django.core.management import BaseCommand, call_command
from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.db.migrations.recorder import MigrationRecorder
from django.db.migrations.state import ProjectState


class Command(BaseCommand):
    """引导执行迁移，避免 AUTH_USER_MODEL 切换后的历史依赖一致性冲突。"""

    help = "兼容脚手架旧库的幂等数据库迁移（等价于安全版 migrate）"

    def handle(self, *args, **options) -> None:
        recorder = MigrationRecorder(connection)
        applied = recorder.applied_migrations()
        users_key = ("users", "0001_initial")
        admin_root = ("admin", "0001_initial")
        if users_key not in applied and admin_root in applied:
            self.stdout.write(self.style.WARNING("检测到旧脚手架 admin 迁移，先单独登记 users 首迁表结构..."))
            if "users" not in connection.introspection.table_names():
                migration = MigrationLoader(connection).get_migration(*users_key)
                with connection.schema_editor() as schema_editor:
                    migration.apply(ProjectState(), schema_editor)
            recorder.record_applied(*users_key)

        call_command("migrate", interactive=False, verbosity=options.get("verbosity", 1))
