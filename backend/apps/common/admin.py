"""公共审计模型 Admin 注册与公共内容上下架动作 Mixin。"""
from django.contrib import admin
from django.db import transaction
from django.utils import timezone

from .models import SysLog


class StudyRecordAdmin(admin.ModelAdmin):
    """个人业务记录只能通过校验归属和版本的服务修改。"""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class PublicContentAdminMixin:
    """公共内容（owner_id=NULL）Admin 通用能力：默认草稿、自动记上传人、上传与上下架写审计。"""

    actions = ["publish_selected", "offline_selected", "draft_selected"]

    def get_queryset(self, request):
        return super().get_queryset(request).filter(owner__isnull=True)

    def has_delete_permission(self, request, obj=None):
        return False

    def get_changeform_initial_data(self, request):
        initial = super().get_changeform_initial_data(request)
        initial.setdefault("owner", None)
        initial.setdefault("status", 0)
        return initial

    def _write_admin_logs(self, request, action: str, target_type: str, target_ids: list[int], detail=None):
        rid = (getattr(request, "request_id", "") or "")[:64]
        SysLog.objects.bulk_create(
            [
                SysLog(
                    user_id=request.user.id,
                    action=action,
                    target_type=target_type[:64],
                    target_id=pk,
                    ip=(request.META.get("REMOTE_ADDR", "") or "")[:64],
                    request_id=rid,
                    detail=detail,
                )
                for pk in target_ids
            ]
        )

    def save_model(self, request, obj, form, change):
        is_new = not change or obj.pk is None
        if obj.owner_id is None and obj.creator_id is None:
            obj.creator_id = request.user.id
        super().save_model(request, obj, form, change)
        # Django Admin changeform 外层已有事务包裹，审计与内容保存同生共死
        if is_new and obj.owner_id is None:
            label = getattr(obj, "title", "") or (getattr(obj, "stem", "") or "")[:50]
            self._write_admin_logs(request, "content_upload", obj._meta.db_table, [obj.pk], {"title": label})

    def _change_public_status(self, request, queryset, status_val: int, action: str, verb: str):
        # 仅允许操作公共内容（owner_id IS NULL），避免误改个人资料/自建内容；状态与日志同事务
        public_qs = queryset.filter(owner_id__isnull=True)
        label = queryset.model._meta.db_table
        with transaction.atomic():
            ids = list(public_qs.select_for_update().order_by("pk").values_list("id", flat=True))
            public_qs.filter(pk__in=ids).update(status=status_val, updated_at=timezone.now())
            self._write_admin_logs(request, action, label, ids, {"status": status_val})
        skipped = queryset.count() - len(ids)
        msg = f"已{verb} {len(ids)} 条公共记录"
        if skipped:
            msg += f"（已跳过 {skipped} 条非公共记录）"
        self.message_user(request, msg)

    @admin.action(description="上架所选公共内容（学生端立即可见）")
    def publish_selected(self, request, queryset):
        from apps.common.visibility import STATUS_PUBLISHED

        self._change_public_status(request, queryset, STATUS_PUBLISHED, "content_publish", "上架")

    @admin.action(description="下架所选公共内容（学生端立即隐藏）")
    def offline_selected(self, request, queryset):
        from apps.common.visibility import STATUS_OFFLINE

        self._change_public_status(request, queryset, STATUS_OFFLINE, "content_offline", "下架")

    @admin.action(description="退回草稿（学生端不可见）")
    def draft_selected(self, request, queryset):
        from apps.common.visibility import STATUS_DRAFT

        self._change_public_status(request, queryset, STATUS_DRAFT, "content_draft", "退回草稿")


@admin.register(SysLog)
class SysLogAdmin(admin.ModelAdmin):
    """审计日志只读查看。"""

    list_display = ("id", "action", "user_id", "target_type", "target_id", "request_id", "created_at")
    list_filter = ("action", "target_type")
    search_fields = ("request_id", "action")
    readonly_fields = ("user_id", "action", "target_type", "target_id", "ip", "request_id", "detail", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
