"""解除既有脚手架库中 django_admin_log.user_id 指向 auth_user 的旧外键约束。

背景：切换 AUTH_USER_MODEL 后 ORM 的 LogEntry.user 指向 users.User，
旧列 user_id（int）与 users.id（bigint）宽度不同，且保留指向 auth_user 的 FK
会导致管理员新用户操作审计日志写入失败。移除该物理外键不影响 ORM 查询。
"""
from django.db import migrations


def drop_admin_log_fk(apps, schema_editor) -> None:
    connection = schema_editor.connection
    if connection.vendor != "mysql":
        return
    db_name = connection.settings_dict["NAME"]
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT CONSTRAINT_NAME
            FROM information_schema.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'django_admin_log'
              AND COLUMN_NAME = 'user_id' AND REFERENCED_TABLE_NAME = 'auth_user'
            """,
            [db_name],
        )
        for (name,) in cursor.fetchall():
            safe_name = name.replace("`", "``")
            cursor.execute(f"ALTER TABLE `django_admin_log` DROP FOREIGN KEY `{safe_name}`")


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0001_initial"),
        ("admin", "__first__"),
    ]

    operations = [
        migrations.RunPython(drop_admin_log_fk, reverse_code=migrations.RunPython.noop),
    ]
