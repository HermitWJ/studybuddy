"""课程域 Admin 注册（含公共资料上传与上下架）。"""
from django import forms
from django.contrib import admin
from django.core.files.storage import default_storage

from apps.common.admin import PublicContentAdminMixin
from apps.common.validators import safe_filename, validate_upload

from apps.common.admin import StudyRecordAdmin

from .models import Course, Resource, ResourceNote, ScheduleItem, VideoRecord


class ResourceAdminForm(forms.ModelForm):
    """公共资料 Admin 表单：支持直接选择文件上传并自动填充存储信息，也兼容手工路径。"""

    upload_file = forms.FileField(
        label="上传资料文件",
        required=False,
        help_text="选择文件后保存会自动上传至 media/public/ 并填充存储路径、类型与大小（≤100MB，白名单格式）",
    )

    class Meta:
        model = Resource
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("file_path", "file_type", "file_size"):
            self.fields[name].required = False

    def clean(self):
        cleaned = super().clean()
        upload = cleaned.get("upload_file")
        if not upload and not cleaned.get("file_path"):
            self.add_error("upload_file", "请上传资料文件")
        if upload:
            # 提前在 clean 阶段校验扩展名/大小/MIME，非法文件不落盘也不入库；业务异常转表单错误避免 500
            from apps.common.exceptions import BusinessException

            try:
                validate_upload(upload)
            except BusinessException as exc:
                raise forms.ValidationError(exc.message) from exc
        return cleaned


@admin.register(Course)
class CourseAdmin(StudyRecordAdmin):
    list_display = ("id", "stage_id", "name", "teacher", "credit", "progress")
    search_fields = ("name", "teacher")


@admin.register(ScheduleItem)
class ScheduleItemAdmin(StudyRecordAdmin):
    list_display = ("id", "course_id", "weekday", "start_time", "end_time", "week_start", "week_end", "location")


@admin.register(Resource)
class ResourceAdmin(PublicContentAdminMixin, admin.ModelAdmin):
    form = ResourceAdminForm
    list_display = ("id", "title", "file_type", "owner_id", "category", "edu_level", "status", "created_at")
    list_filter = ("status", "edu_level", "file_type")
    search_fields = ("title", "category")
    readonly_fields = ("owner", "creator")

    def save_model(self, request, obj, form, change):
        upload = form.cleaned_data.get("upload_file")
        if upload:
            ext = validate_upload(upload)
            obj.file_path = default_storage.save(f"public/{safe_filename(upload)}", upload)
            obj.file_type = ext.lstrip(".")
            obj.file_size = upload.size
        elif obj.file_path and not obj.file_type:
            obj.file_type = obj.file_path.rsplit(".", 1)[-1].lower()[:32] if "." in obj.file_path else "file"
        super().save_model(request, obj, form, change)


@admin.register(ResourceNote)
class ResourceNoteAdmin(StudyRecordAdmin):
    list_display = ("id", "resource_id", "page_no", "is_key", "created_at")


@admin.register(VideoRecord)
class VideoRecordAdmin(StudyRecordAdmin):
    list_display = ("id", "user_id", "stage_id", "title", "platform", "progress")
