"""任务、子任务与专注记录模型。"""
from django.db import models


class Task(models.Model):
    """task 任务：user_id + stage_id 隔离。"""

    user_id = models.BigIntegerField()
    stage_id = models.BigIntegerField()
    course_id = models.BigIntegerField(null=True, blank=True)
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

    class Meta:
        db_table = "task"
        verbose_name = "任务"
        verbose_name_plural = "任务"
        indexes = [
            models.Index(fields=["user_id", "stage_id", "status", "due_date"], name="idx_user_stage_status_due"),
            models.Index(fields=["user_id", "stage_id", "course_id"], name="idx_user_stage_course"),
            models.Index(fields=["user_id", "due_date"], name="idx_due"),
        ]

    def __str__(self) -> str:
        return self.title


class Subtask(models.Model):
    """subtask 子任务（二期使用，一期建表）。"""

    task_id = models.BigIntegerField()
    title = models.CharField("标题", max_length=150)
    is_done = models.BooleanField("完成", default=False)
    sort_no = models.PositiveIntegerField("排序", default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "subtask"
        verbose_name = "子任务"
        verbose_name_plural = "子任务"
        indexes = [models.Index(fields=["task_id", "sort_no"], name="idx_task")]


class FocusSession(models.Model):
    """focus_session 专注记录：duration_min 为不含暂停的有效时长。"""

    user_id = models.BigIntegerField()
    stage_id = models.BigIntegerField()
    task_id = models.BigIntegerField(null=True, blank=True)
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

    class Meta:
        db_table = "focus_session"
        verbose_name = "专注记录"
        verbose_name_plural = "专注记录"
        indexes = [
            models.Index(fields=["user_id", "start_time"], name="idx_user_start"),
            models.Index(fields=["task_id"], name="idx_focus_task"),
            models.Index(fields=["user_id", "stage_id", "start_time"], name="idx_user_stage_start"),
        ]
