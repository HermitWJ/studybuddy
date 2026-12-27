"""词汇域 Admin 注册（含公共词书上下架与批量加词）。"""
from django.contrib import admin

from apps.common.admin import PublicContentAdminMixin

from .models import ReviewLog, UserWord, Word, WordBook


@admin.register(WordBook)
class WordBookAdmin(PublicContentAdminMixin, admin.ModelAdmin):
    list_display = ("id", "title", "source", "owner_id", "edu_level", "status", "created_at")
    list_filter = ("status", "source", "edu_level")
    search_fields = ("title",)
    readonly_fields = ("owner_id",)

    def get_changeform_initial_data(self, request):
        initial = super().get_changeform_initial_data(request)
        initial.setdefault("source", "public")
        initial.setdefault("edu_level", "college")
        return initial


@admin.register(Word)
class WordAdmin(admin.ModelAdmin):
    list_display = ("id", "book_id", "spelling", "meaning")
    search_fields = ("spelling",)


@admin.register(UserWord)
class UserWordAdmin(admin.ModelAdmin):
    list_display = ("id", "user_id", "word_id", "mastery", "review_count")
    list_filter = ("mastery",)


@admin.register(ReviewLog)
class ReviewLogAdmin(admin.ModelAdmin):
    list_display = ("id", "user_word_id", "user_id", "result", "mode", "reviewed_at")
