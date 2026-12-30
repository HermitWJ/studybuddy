"""学习阶段、阶段目标与打卡模型。"""
from django.db import models


class Stage(models.Model):
    """stage 学习阶段：按 user_id + stage_id 二次隔离业务数据。"""

    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="user_id", db_index=False,
    )
    grade = models.CharField("年级", max_length=32)
    semester = models.CharField("学期", max_length=16)
    edu_level = models.CharField("学段", max_length=16, default="college")
    name = models.CharField("阶段名", max_length=64)
    first_monday = models.DateField(null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        "状态",
        max_length=16,
        choices=[("active", "进行中"), ("archived", "已归档")],
        default="active",
    )
    is_current = models.BooleanField("当前阶段", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    active_user = models.GeneratedField(
        expression=models.Case(models.When(is_current=True, then=models.F("user_id"))),
        output_field=models.BigIntegerField(), db_persist=True, unique=True, null=True,
    )

    class Meta:
        db_table = "stage"
        verbose_name = "学习阶段"
        verbose_name_plural = "学习阶段"
        constraints = [
            models.CheckConstraint(condition=models.Q(start_date__lte=models.F("end_date")), name="ck_stage_dates"),
            models.CheckConstraint(condition=models.Q(status__in=["active", "archived"]), name="ck_stage_status"),

            models.UniqueConstraint(fields=["user", "grade", "semester"], name="uk_user_grade_sem"),
        ]
        indexes = [models.Index(fields=["user", "is_current"], name="idx_user_current")]

    def __str__(self) -> str:
        return f"{self.name}({self.grade}-{self.semester})"


class Goal(models.Model):
    """goal 阶段目标：与 stage 1:1。"""

    stage = models.OneToOneField(
        "stages.Stage", on_delete=models.PROTECT, related_name="+", db_column="stage_id",
    )
    target_score = models.PositiveIntegerField("目标分", default=0)
    weekly_minutes = models.PositiveIntegerField("每周专注分钟", default=0)
    vocab_goal = models.PositiveIntegerField("背词量目标", default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "goal"
        verbose_name = "阶段目标"
        verbose_name_plural = "阶段目标"


class CheckIn(models.Model):
    """check_in 打卡记录：(user_id, checkin_date) 唯一。"""

    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="user_id", db_index=False,
    )
    stage = models.ForeignKey(
        "stages.Stage", on_delete=models.PROTECT, related_name="+", db_column="stage_id", db_index=False,
    )
    checkin_date = models.DateField("打卡日期")
    minutes_snapshot = models.PositiveIntegerField("当日专注分钟快照", default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "check_in"
        verbose_name = "打卡记录"
        verbose_name_plural = "打卡记录"
        constraints = [
            models.UniqueConstraint(fields=["user", "checkin_date"], name="uk_user_date"),
        ]
        indexes = [models.Index(fields=["user", "stage", "checkin_date"], name="idx_ci_user_stage")]
