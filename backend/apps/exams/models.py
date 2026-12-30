"""题库、试卷、作答记录与错题本模型。"""
from django.db import models
from django.utils import timezone


class Question(models.Model):
    """question 题目：owner_id=NULL 表示公共题库。"""

    owner = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="owner_id", null=True, blank=True, db_index=False,
    )
    creator = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="created_by", null=True, blank=True,
    )
    course = models.ForeignKey(
        "courses.Course", on_delete=models.SET_NULL, related_name="+", db_column="course_id", null=True, blank=True, db_index=False,
    )
    chapter = models.CharField("章节", max_length=64, blank=True, default="")
    qtype = models.CharField(
        "题型",
        max_length=8,
        choices=[
            ("single", "单选"),
            ("multiple", "多选"),
            ("judge", "判断"),
            ("blank", "填空"),
            ("essay", "简答"),
        ],
    )
    stem = models.TextField("题干")
    options = models.JSONField("选项", null=True, blank=True)
    answer = models.TextField("标准答案")
    analysis = models.TextField("解析", blank=True, null=True)
    difficulty = models.CharField(
        "难度",
        max_length=8,
        choices=[("easy", "易"), ("medium", "中"), ("hard", "难")],
        default="medium",
    )
    edu_level = models.CharField("学段", max_length=16, default="college")
    status = models.PositiveSmallIntegerField("状态 0草稿/1上架/2下架", default=0)
    source = models.CharField(
        "题目来源", max_length=16, choices=[("manual", "手动"), ("ai", "AI生成")], default="manual"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(status__in=[0, 1, 2]), name="ck_question_status"),
            models.CheckConstraint(condition=models.Q(qtype__in=["single", "multiple", "judge", "blank", "essay"]), name="ck_question_type"),
        ]
        db_table = "question"
        verbose_name = "题目"
        verbose_name_plural = "题目"
        indexes = [
            models.Index(fields=["course", "chapter", "difficulty"], name="idx_course_chapter"),
            models.Index(fields=["course", "qtype"], name="idx_course_type"),
            models.Index(fields=["owner", "status", "edu_level"], name="idx_q_owner_status"),
        ]

    def __str__(self) -> str:
        return self.stem[:40]


class Paper(models.Model):
    """paper 试卷。"""

    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="user_id", db_index=False,
    )
    stage = models.ForeignKey(
        "stages.Stage", on_delete=models.PROTECT, related_name="+", db_column="stage_id", db_index=False,
    )
    title = models.CharField("试卷名", max_length=150)
    total_score = models.PositiveIntegerField("总分", default=100)
    score = models.PositiveIntegerField("得分", null=True, blank=True)
    status = models.CharField(
        "状态",
        max_length=16,
        choices=[("draft", "未提交"), ("submitted", "已提交")],
        default="draft",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(score__lte=models.F("total_score"), total_score__gt=0), name="ck_paper_range"),
            models.CheckConstraint(condition=models.Q(status__in=["draft", "submitted"]), name="ck_paper_status"),
        ]
        db_table = "paper"
        verbose_name = "试卷"
        verbose_name_plural = "试卷"
        indexes = [
            models.Index(fields=["user", "stage", "status"], name="idx_user_stage_status"),
            models.Index(fields=["user", "created_at"], name="idx_user_created"),
        ]


class PaperQuestion(models.Model):
    """paper_question 卷题 M:N。"""

    paper = models.ForeignKey(
        "exams.Paper", on_delete=models.PROTECT, related_name="+", db_column="paper_id", db_index=False,
    )
    question = models.ForeignKey(
        "exams.Question", on_delete=models.PROTECT, related_name="+", db_column="question_id",
    )
    score = models.PositiveIntegerField("分值", default=10)
    sort_no = models.PositiveIntegerField("顺序", default=0)

    snapshot = models.JSONField("组卷时题目快照", default=dict)

    class Meta:
        db_table = "paper_question"
        verbose_name = "试卷题目"
        verbose_name_plural = "试卷题目"
        constraints = [
            models.UniqueConstraint(fields=["paper", "question"], name="uk_paper_question"),
        ]
        indexes = [models.Index(fields=["paper", "sort_no"], name="idx_paper_no")]


class AnswerRecord(models.Model):
    """answer_record 作答记录。"""

    paper = models.ForeignKey(
        "exams.Paper", on_delete=models.PROTECT, related_name="+", db_column="paper_id", db_index=False,
    )
    question = models.ForeignKey(
        "exams.Question", on_delete=models.PROTECT, related_name="+", db_column="question_id",
    )
    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="user_id", db_index=False,
    )
    user_answer = models.TextField("用户作答", blank=True, null=True)
    is_correct = models.BooleanField("是否正确", null=True, blank=True)
    score_got = models.PositiveIntegerField("得分", default=0)
    answered_at = models.DateTimeField("作答时间", default=timezone.now)
    ai_score = models.PositiveIntegerField("AI 建议分", null=True, blank=True)
    ai_feedback = models.TextField("AI 评语", blank=True, null=True)

    class Meta:
        db_table = "answer_record"
        verbose_name = "作答记录"
        verbose_name_plural = "作答记录"
        constraints = [
            models.UniqueConstraint(fields=["paper", "question"], name="uk_paper_question_answer"),
        ]
        indexes = [models.Index(fields=["user", "answered_at"], name="idx_ar_user_time")]


class WrongBook(models.Model):
    """wrong_book 错题本。"""

    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="user_id", db_index=False,
    )
    question = models.ForeignKey(
        "exams.Question", on_delete=models.PROTECT, related_name="+", db_column="question_id",
    )
    wrong_count = models.PositiveIntegerField("错误次数", default=1)
    last_wrong_at = models.DateTimeField("最后答错时间", default=timezone.now)
    is_mastered = models.BooleanField("已掌握", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "wrong_book"
        verbose_name = "错题本"
        verbose_name_plural = "错题本"
        constraints = [
            models.CheckConstraint(condition=models.Q(wrong_count__gt=0), name="ck_wrong_positive"),

            models.UniqueConstraint(fields=["user", "question"], name="uk_user_question"),
        ]
        indexes = [models.Index(fields=["user", "wrong_count"], name="idx_user_count")]


class WrongCollection(models.Model):
    """wrong_collection 用户自建错题本册（与自动错题池 WrongBook 独立共存）。"""

    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="user_id", db_index=False,
    )
    title = models.CharField("错题本名称", max_length=64)
    description = models.CharField("简介", max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "wrong_collection"
        verbose_name = "错题本册"
        verbose_name_plural = "错题本册"
        constraints = [
            models.UniqueConstraint(fields=["user", "title"], name="uk_wc_user_title"),
        ]
        indexes = [models.Index(fields=["user", "created_at"], name="idx_wc_user_time")]

    def __str__(self) -> str:
        return self.title


class WrongCollectionItem(models.Model):
    """wrong_collection_item 册内题目关联（支持同一题进多本册）。"""

    collection = models.ForeignKey(
        "exams.WrongCollection", on_delete=models.CASCADE, related_name="+", db_column="collection_id", db_index=False,
    )
    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="user_id", db_index=False,
    )
    question = models.ForeignKey(
        "exams.Question", on_delete=models.PROTECT, related_name="+", db_column="question_id",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "wrong_collection_item"
        verbose_name = "错题本册题目"
        verbose_name_plural = "错题本册题目"
        constraints = [
            models.UniqueConstraint(fields=["collection", "question"], name="uk_wci_coll_q"),
        ]
        indexes = [models.Index(fields=["user", "question"], name="idx_wci_user_q")]
