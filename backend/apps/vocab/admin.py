"""词汇域 Admin 注册（含公共词书上下架与批量加词）。"""
from django import forms
from django.contrib import admin

from apps.common.admin import PublicContentAdminMixin
from apps.common.exceptions import BusinessException
from apps.common.visibility import STATUS_PUBLISHED

from . import services
from apps.common.admin import StudyRecordAdmin

from .models import ReviewLog, UserWord, Word, WordBook


class WordBookAdminForm(forms.ModelForm):
    """词书 Admin 表单：支持随词书一起上传 .xlsx/.csv 批量词表。"""

    words_file = forms.FileField(
        label="批量导入词表", required=False,
        help_text="选填，.xlsx 或 .csv，列顺序：拼写、释义、音标、例句（最多 2000 行，重复拼写自动跳过）",
    )

    class Meta:
        model = WordBook
        fields = "__all__"

    def clean_words_file(self):
        upload = self.cleaned_data.get("words_file")
        if not upload:
            return None
        try:
            return services.parse_word_file(upload, upload.name)
        except BusinessException as exc:
            raise forms.ValidationError(exc.message) from exc


@admin.register(WordBook)
class WordBookAdmin(PublicContentAdminMixin, admin.ModelAdmin):
    form = WordBookAdminForm
    list_display = ("id", "title", "source", "owner_id", "edu_level", "status", "created_at")
    list_filter = ("status", "source", "edu_level")
    search_fields = ("title",)
    readonly_fields = ("owner", "creator")

    def get_changeform_initial_data(self, request):
        initial = super().get_changeform_initial_data(request)
        initial["source"] = "public"
        initial.setdefault("edu_level", "college")
        initial["status"] = STATUS_PUBLISHED
        return initial

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        parsed_words = form.cleaned_data.get("words_file")
        if parsed_words and obj.owner_id is None:
            created, skipped = services.import_words_into_book(obj.id, parsed_words)
            self.message_user(request, f"词表导入完成：新增 {created} 词，跳过重复 {skipped} 词")


@admin.register(Word)
class WordAdmin(admin.ModelAdmin):
    def get_queryset(self, request):
        return super().get_queryset(request).filter(book__owner__isnull=True)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "book":
            kwargs["queryset"] = WordBook.objects.filter(owner__isnull=True)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    list_display = ("id", "book_id", "spelling", "meaning")
    search_fields = ("spelling",)


@admin.register(UserWord)
class UserWordAdmin(StudyRecordAdmin):
    list_display = ("id", "user_id", "word_id", "mastery", "review_count")
    list_filter = ("mastery",)


@admin.register(ReviewLog)
class ReviewLogAdmin(StudyRecordAdmin):
    list_display = ("id", "user_word_id", "user_id", "result", "mode", "reviewed_at")
