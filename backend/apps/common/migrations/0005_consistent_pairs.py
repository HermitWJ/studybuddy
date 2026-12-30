"""MySQL 复合外键。名称和列均为迁移常量，不接受外部输入。"""
from django.db import migrations


# A foreign key needs a parent index in the same column order.
PARENTS = {
    "stage": "id, user_id",
    "course": "id, stage_id",
    "task": "id, user_id, stage_id",
    "paper": "id, user_id",
    "wrong_collection": "id, user_id",
    "user_word": "id, user_id",
}
PAIRS = [
    ("check_in", "stage_id, user_id", "stage"),
    ("paper", "stage_id, user_id", "stage"),
    ("task", "stage_id, user_id", "stage"),
    ("task", "course_id, stage_id", "course"),
    ("focus_session", "stage_id, user_id", "stage"),
    ("focus_session", "task_id, user_id, stage_id", "task"),
    ("video_record", "stage_id, user_id", "stage"),
    ("video_record", "course_id, stage_id", "course"),
    ("ai_call_log", "stage_id, user_id", "stage"),
    ("answer_record", "paper_id, user_id", "paper"),
    ("wrong_collection_item", "collection_id, user_id", "wrong_collection"),
    ("review_log", "user_word_id, user_id", "user_word"),
    ("answer_record", "paper_id, question_id", "paper_question"),
]


def forwards(apps, editor):
    if editor.connection.vendor != "mysql":
        return
    for table, cols in PARENTS.items():
        editor.execute(f"ALTER TABLE {table} ADD UNIQUE KEY uk_pair_{table} ({cols})")
    for child, cols, parent in PAIRS:
        ref = PARENTS.get(parent, cols)
        editor.execute(
            f"ALTER TABLE {child} ADD CONSTRAINT fk_{child}_{parent}_pair "
            f"FOREIGN KEY ({cols}) REFERENCES {parent} ({ref})"
        )


def backwards(apps, editor):
    if editor.connection.vendor != "mysql":
        return
    for child, _, parent in reversed(PAIRS):
        editor.execute(f"ALTER TABLE {child} DROP FOREIGN KEY fk_{child}_{parent}_pair")
    for table in PARENTS:
        editor.execute(f"ALTER TABLE {table} DROP INDEX uk_pair_{table}")


class Migration(migrations.Migration):
    dependencies = [
        ("common", "0004_enforce_integrity"), ("exams", "0005_freeze_existing"),
        ("courses", "0004_enforce_integrity"), ("stages", "0004_enforce_integrity"),
        ("tasks", "0003_enforce_integrity"), ("ai", "0005_enforce_integrity"),
        ("vocab", "0004_enforce_integrity"), ("users", "0005_enforce_integrity"),
    ]
    operations = [migrations.RunPython(forwards, backwards, atomic=False)]
