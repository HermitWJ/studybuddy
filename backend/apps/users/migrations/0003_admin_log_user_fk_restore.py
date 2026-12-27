"""确保 django_admin_log.user_id 外键指向当前 AUTH_USER_MODEL(users.id)。

0002 早期版本曾无差别删除 django_admin_log 上的所有外键，导致全新库标准 migrate 后
丢失 ORM 声明的指向 users 的外键。本迁移幂等修复列类型与外键（仅 MySQL，非破坏式：
若旧库仍有指向 legacy auth_user 的孤儿 user_id，则保留数据并跳过补建外键）。
"""
from django.db import migrations


def restore_admin_log_fk(apps, schema_editor) -> None:
    connection = schema_editor.connection
    if connection.vendor != "mysql":
        return
    db_name = connection.settings_dict["NAME"]
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT CONSTRAINT_NAME, REFERENCED_TABLE_NAME
            FROM information_schema.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'django_admin_log'
              AND COLUMN_NAME = 'user_id' AND REFERENCED_TABLE_NAME IS NOT NULL
            """,
            [db_name],
        )
        fks = cursor.fetchall()
        if len(fks) == 1 and fks[0][1] == "users":
            return

        # 仍有旧 auth_user 孤儿引用时不删历史日志，直接跳过补建外键
        cursor.execute(
            "SELECT 1 FROM `django_admin_log` WHERE `user_id` IS NOT NULL "
            "AND `user_id` NOT IN (SELECT `id` FROM `users`) LIMIT 1"
        )
        if cursor.fetchone() is not None:
            return

        for name, _ in fks:
            safe_name = name.replace("`", "``")
            cursor.execute(f"ALTER TABLE `django_admin_log` DROP FOREIGN KEY `{safe_name}`")

        cursor.execute(
            """
            SELECT COLUMN_TYPE FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'users' AND COLUMN_NAME = 'id'
            """,
            [db_name],
        )
        users_col_type = cursor.fetchone()[0]
        cursor.execute(
            "ALTER TABLE `django_admin_log` MODIFY COLUMN `user_id` "
            f"{users_col_type} NOT NULL"
        )
        cursor.execute(
            "ALTER TABLE `django_admin_log` ADD CONSTRAINT `django_admin_log_user_fk_users` "
            "FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)"
        )


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0002_admin_log_user_fk"),
        ("admin", "__first__"),
    ]

    operations = [
        migrations.RunPython(restore_admin_log_fk, reverse_code=migrations.RunPython.noop),
    ]
