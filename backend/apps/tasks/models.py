"""任务、子任务与专注记录模型。"""
from django.db import models


class Task(models.Model):
    """task 任务：user_id + stage_id 隔离。"""

    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="user_id", db_index=False,
    )
    stage = models.ForeignKey(
        "stages.Stage", on_delete=models.PROTECT, related_name="+", db_column="stage_id", db_index=False,
    )
    course = models.ForeignKey(
        "courses.Course", on_delete=models.SET_NULL, related_name="+", db_column="course_id", null=True, blank=True, db_index=False,
    )
    title = models.CharField("标题", max_length=150)
    description = models.TextField("说明", blank=True, null=True)
    priority = models.CharField(
        "优先级",
        max_length=8,
        choices=[("high", "高"), ("medium", "中"), ("low", "低")],
        default="medium",
    )
    due_date = models.DateField("截止日期", null=True, blank=True)
    status = models.PositiveSmallIntegerField("状态 0待办/1已完成", default=0)
    completed_at = models.DateTimeField("完成时间", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    version = models.PositiveBigIntegerField("并发版本", default=1)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(status__in=[0, 1]), name="ck_task_status"),
            models.CheckConstraint(condition=models.Q(priority__in=["low", "medium", "high"]), name="ck_task_priority"),
        ]
        db_table = "task"
        verbose_name = "任务"
        verbose_name_plural = "任务"
        indexes = [
            models.Index(fields=["user", "stage", "status", "due_date"], name="idx_user_stage_status_due"),
            models.Index(fields=["user", "stage", "course"], name="idx_user_stage_course"),
            models.Index(fields=["user", "due_date"], name="idx_due"),
        ]

    def __str__(self) -> str:
        return self.title


class Subtask(models.Model):
    """subtask 子任务（二期使用，一期建表）。"""

    task = models.ForeignKey(
        "tasks.Task", on_delete=models.CASCADE, related_name="+", db_column="task_id", db_index=False,
    )
    title = models.CharField("标题", max_length=150)
    is_done = models.BooleanField("完成", default=False)
    sort_no = models.PositiveIntegerField("排序", default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "subtask"
        verbose_name = "子任务"
        verbose_name_plural = "子任务"
        indexes = [models.Index(fields=["task", "sort_no"], name="idx_task")]


class FocusSession(models.Model):
    """focus_session 专注记录：duration_min 为不含暂停的有效时长。"""

    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="user_id", db_index=False,
    )
    stage = models.ForeignKey(
        "stages.Stage", on_delete=models.PROTECT, related_name="+", db_column="stage_id", db_index=False,
    )
    task = models.ForeignKey(
        "tasks.Task", on_delete=models.SET_NULL, related_name="+", db_column="task_id", null=True, blank=True, db_index=False,
    )
    start_time = models.DateTimeField("开始时间")
    end_time = models.DateTimeField("结束时间", null=True, blank=True)
    duration_min = models.PositiveIntegerField("有效时长(分钟)", default=0)
    status = models.CharField(
        "状态",
        max_length=16,
        choices=[
            ("running", "专注中"),
            ("paused", "暂停"),
            ("finished", "已完成"),
            ("abandoned", "已放弃"),
        ],
        default="running",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    active_user = models.GeneratedField(
        expression=models.Case(models.When(status__in=["running", "paused"], then=models.F("user_id"))),
        output_field=models.BigIntegerField(), db_persist=True, unique=True, null=True,
    )

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(end_time__gte=models.F("start_time")), name="ck_focus_times"),
            models.CheckConstraint(condition=models.Q(status__in=["running", "paused", "finished", "abandoned"]), name="ck_focus_status"),
        ]
        db_table = "focus_session"
        verbose_name = "专注记录"
        verbose_name_plural = "专注记录"
        indexes = [
            models.Index(fields=["user", "start_time"], name="idx_user_start"),
            models.Index(fields=["user", "stage", "start_time"], name="idx_user_stage_start"),
        ]
