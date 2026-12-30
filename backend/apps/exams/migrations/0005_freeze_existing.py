"""冻结升级时仍然可见的题库版本。早于升级的编辑历史无法推断。"""
from django.db import migrations


def freeze(apps, schema_editor):
    rows = apps.get_model("exams", "PaperQuestion").objects.using(schema_editor.connection.alias)
    keys = ("owner_id", "course_id", "chapter", "qtype", "stem", "options", "difficulty",
            "edu_level", "status", "source", "answer", "analysis")
    for pq in rows.select_related("question").iterator(chunk_size=500):
        if not pq.snapshot:
            rows.filter(pk=pq.pk).update(snapshot={key: getattr(pq.question, key) for key in keys})


class Migration(migrations.Migration):
    dependencies = [("exams", "0004_enforce_integrity")]
    operations = [migrations.RunPython(freeze, migrations.RunPython.noop)]
