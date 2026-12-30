"""课程、课表、教学资源模型。"""
from django.db import models


class Course(models.Model):
    """course 课程：归属 stage。"""

    stage = models.ForeignKey(
        "stages.Stage", on_delete=models.PROTECT, related_name="+", db_column="stage_id", db_index=False,
    )
    name = models.CharField("课程名", max_length=100)
    teacher = models.CharField("教师", max_length=64, blank=True, default="")
    credit = models.DecimalField("学分", max_digits=3, decimal_places=1, default=0)
    color = models.CharField("课表颜色", max_length=16, default="#2563eb")
    progress = models.PositiveSmallIntegerField("进度%", default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(credit__gte=0, progress__lte=100), name="ck_course_range"),
        ]
        db_table = "course"
        verbose_name = "课程"
        verbose_name_plural = "课程"
        indexes = [
            models.Index(fields=["stage", "name"], name="idx_stage_name"),
        ]

    def __str__(self) -> str:
        return self.name


class ScheduleItem(models.Model):
    """schedule_item 课表条目。"""

    course = models.ForeignKey(
        "courses.Course", on_delete=models.CASCADE, related_name="+", db_column="course_id", db_index=False,
    )
    weekday = models.PositiveSmallIntegerField("星期")
    start_time = models.TimeField("开始时间")
    end_time = models.TimeField("结束时间")
    week_start = models.PositiveSmallIntegerField("起始周", default=1)
    week_end = models.PositiveSmallIntegerField("结束周", default=16)
    weeks = models.CharField("周次说明", max_length=64, blank=True, default="")
    location = models.CharField("地点", max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(start_time__lt=models.F("end_time")), name="ck_schedule_times"),
            models.CheckConstraint(condition=models.Q(weekday__range=(1, 7)), name="ck_schedule_day"),
            models.CheckConstraint(condition=models.Q(week_start__gte=1, week_end__lte=60, week_start__lte=models.F("week_end")), name="ck_schedule_weeks"),
        ]
        db_table = "schedule_item"
        verbose_name = "课表条目"
        verbose_name_plural = "课表条目"
        indexes = [
            models.Index(fields=["course", "weekday", "start_time"], name="idx_course_week"),
            models.Index(fields=["course", "week_start", "week_end"], name="idx_course_weekrange"),
        ]


class Resource(models.Model):
    """resource 教学资源：owner_id=NULL 为管理员公共资料。"""

    course = models.ForeignKey(
        "courses.Course", on_delete=models.SET_NULL, related_name="+", db_column="course_id", null=True, blank=True, db_index=False,
    )
    owner = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="owner_id", null=True, blank=True, db_index=False,
    )
    creator = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="created_by", null=True, blank=True,
    )
    title = models.CharField("标题", max_length=150)
    file_type = models.CharField("类型", max_length=32)
    file_path = models.CharField("存储路径", max_length=255)
    file_size = models.BigIntegerField("字节数", default=0)
    category = models.CharField("分类", max_length=64, blank=True, default="")
    edu_level = models.CharField("学段", max_length=16, default="college")
    status = models.PositiveSmallIntegerField("状态 0草稿/1上架/2下架", default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(file_size__gte=0, status__in=[0, 1, 2]), name="ck_resource_valid"),
        ]
        db_table = "resource"
        verbose_name = "教学资源"
        verbose_name_plural = "教学资源"
        indexes = [
            models.Index(fields=["course", "created_at"], name="idx_course_created"),
            models.Index(fields=["course", "file_type"], name="idx_res_course_type"),
            models.Index(fields=["owner", "status", "edu_level"], name="idx_res_owner_status"),
        ]

    def __str__(self) -> str:
        return self.title


class ResourceNote(models.Model):
    """resource_note 课件批注：按用户隔离，支持打字笔记与荧光高亮。"""

    resource = models.ForeignKey(
        "courses.Resource", on_delete=models.CASCADE, related_name="+", db_column="resource_id", db_index=False,
    )
    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="user_id", db_index=False,
    )
    page_no = models.PositiveIntegerField("页码", default=1)
    note_type = models.CharField(
        "批注类型", max_length=16, choices=[("text", "打字笔记"), ("highlight", "荧光标注")], default="text"
    )
    content = models.TextField("批注内容", blank=True, default="")
    color = models.CharField("颜色", max_length=16, default="#fde047")
    rects = models.JSONField("归一化位置矩形", null=True, blank=True)
    is_key = models.BooleanField("重点", default=False)
    from_ai = models.BooleanField("来自AI", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(page_no__gte=1), name="ck_note_page"),
        ]
        db_table = "resource_note"
        verbose_name = "课件批注"
        verbose_name_plural = "课件批注"
        indexes = [
            models.Index(fields=["resource", "page_no"], name="idx_res_page"),
            models.Index(fields=["user", "resource", "page_no"], name="idx_note_user_res"),
        ]


class VideoRecord(models.Model):
    """video_record 网课收藏（三期使用，一期建表）。"""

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
    url = models.CharField("链接", max_length=500)
    platform = models.CharField("平台", max_length=32, blank=True, default="")
    progress = models.PositiveSmallIntegerField("观看进度%", default=0)
    remark = models.TextField("心得", blank=True, null=True)
    duration_min = models.PositiveIntegerField("时长(分钟)", null=True, blank=True)
    cover_url = models.CharField("封面", max_length=500, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(progress__lte=100), name="ck_video_progress"),
        ]
        db_table = "video_record"
        verbose_name = "网课收藏"
        verbose_name_plural = "网课收藏"
        indexes = [
            models.Index(fields=["user", "stage"], name="idx_vr_user_stage"),
        ]
