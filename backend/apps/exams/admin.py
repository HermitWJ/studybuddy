"""测评域 Admin 注册（含公共题库上下架）。"""
from django.contrib import admin

from apps.common.admin import PublicContentAdminMixin

from apps.common.admin import StudyRecordAdmin

from .models import AnswerRecord, Paper, PaperQuestion, Question, WrongBook


@admin.register(Question)
class QuestionAdmin(PublicContentAdminMixin, admin.ModelAdmin):
    list_display = ("id", "qtype", "stem", "owner_id", "difficulty", "edu_level", "status")
    list_filter = ("status", "qtype", "difficulty", "edu_level")
    search_fields = ("stem",)
    readonly_fields = ("owner", "creator")


@admin.register(Paper)
class PaperAdmin(StudyRecordAdmin):
    list_display = ("id", "user_id", "stage_id", "title", "score", "total_score", "status")
    list_filter = ("status",)


@admin.register(PaperQuestion)
class PaperQuestionAdmin(StudyRecordAdmin):
    list_display = ("id", "paper_id", "question_id", "score", "sort_no")


@admin.register(AnswerRecord)
class AnswerRecordAdmin(StudyRecordAdmin):
    list_display = ("id", "paper_id", "question_id", "user_id", "is_correct", "score_got")


@admin.register(WrongBook)
class WrongBookAdmin(StudyRecordAdmin):
    list_display = ("id", "user_id", "question_id", "wrong_count", "is_mastered")
