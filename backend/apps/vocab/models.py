"""词书、单词、用户词汇与复习日志模型。"""
from django.db import models


class WordBook(models.Model):
    """word_book 词书：owner_id=NULL 表示公共词书。"""

    owner = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="owner_id", null=True, blank=True, db_index=False,
    )
    creator = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="created_by", null=True, blank=True, db_index=False,
    )
    title = models.CharField("书名", max_length=100)
    description = models.CharField("描述", max_length=255, blank=True, default="")
    source = models.CharField(
        "来源",
        max_length=16,
        choices=[("builtin", "内置"), ("public", "公共"), ("custom", "自建")],
        default="custom",
    )
    edu_level = models.CharField("学段", max_length=16, default="college")
    status = models.PositiveSmallIntegerField("状态 0草稿/1上架/2下架", default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(status__in=[0, 1, 2]), name="ck_book_status"),
        ]
        db_table = "word_book"
        verbose_name = "词书"
        verbose_name_plural = "词书"
        indexes = [
            models.Index(fields=["owner", "status", "edu_level"], name="idx_wb_owner_status"),
            models.Index(fields=["creator"], name="idx_created_by"),
        ]

    def __str__(self) -> str:
        return self.title


class Word(models.Model):
    """word 单词：归属词书 book_id。"""

    book = models.ForeignKey(
        "vocab.WordBook", on_delete=models.PROTECT, related_name="+", db_column="book_id", db_index=False,
    )
    spelling = models.CharField("拼写", max_length=64)
    phonetic = models.CharField("音标", max_length=64, blank=True, default="")
    meaning = models.CharField("释义", max_length=255)
    example = models.TextField("例句", blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "word"
        verbose_name = "单词"
        verbose_name_plural = "单词"
        indexes = [
            models.Index(fields=["book", "spelling"], name="idx_book_spelling"),
        ]

    def __str__(self) -> str:
        return self.spelling


class UserWord(models.Model):
    """user_word 用户词汇：掌握度与复习计划。"""

    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="user_id", db_index=False,
    )
    word = models.ForeignKey(
        "vocab.Word", on_delete=models.PROTECT, related_name="+", db_column="word_id",
    )
    mastery = models.CharField(
        "掌握度",
        max_length=16,
        choices=[("clear", "清晰"), ("fuzzy", "模糊"), ("unknown", "不认识")],
        default="unknown",
    )
    review_count = models.PositiveIntegerField("复习次数", default=0)
    correct_count = models.PositiveIntegerField("答对次数", default=0)
    next_review_at = models.DateTimeField("下次复习时间", null=True, blank=True)
    last_review_at = models.DateTimeField("上次复习时间", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "user_word"
        verbose_name = "用户词汇"
        verbose_name_plural = "用户词汇"
        constraints = [
            models.CheckConstraint(condition=models.Q(correct_count__lte=models.F("review_count")), name="ck_review_counts"),
            models.UniqueConstraint(fields=["user", "word"], name="uk_user_word")]
        indexes = [
            models.Index(fields=["user", "mastery", "next_review_at"], name="idx_user_mastery_review"),
        ]


class ReviewLog(models.Model):
    """review_log 复习记录：追加写。"""

    user_word = models.ForeignKey(
        "vocab.UserWord", on_delete=models.PROTECT, related_name="+", db_column="user_word_id", db_index=False,
    )
    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="user_id", db_index=False,
    )
    result = models.CharField("结果", max_length=8, choices=[("correct", "正确"), ("wrong", "错误")])
    mode = models.CharField(
        "模式",
        max_length=8,
        choices=[("card", "翻卡"), ("spell", "拼写"), ("game", "小游戏")],
        default="card",
    )
    reviewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "review_log"
        verbose_name = "复习记录"
        verbose_name_plural = "复习记录"
        indexes = [
            models.Index(fields=["user_word", "reviewed_at"], name="idx_uw_time"),
            models.Index(fields=["user", "reviewed_at"], name="idx_rl_user_time"),
        ]
