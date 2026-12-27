"""三层校验之角色校验与数据归属校验工具。"""
from typing import TypeVar

from django.db.models import Model
from rest_framework.permissions import BasePermission

from .exceptions import DataNotOwnedError, ForbiddenError, NotFoundError, UnprocessableError

M = TypeVar("M", bound=Model)


class IsAdminRole(BasePermission):
    """管理员角色权限类，角色不符抛 40301。"""

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not getattr(user, "is_authenticated", False):
            return False
        if getattr(user, "role", None) != "admin":
            raise ForbiddenError("需要管理员权限")
        return True


def get_owned_object(model: type[M], pk: int, user_id: int, *, stage_id: int | None = None) -> M:
    """按主键取本人资源；不存在 40401，归属他人 40302。"""
    qs = model.objects.filter(user_id=user_id, pk=pk)
    if stage_id is not None:
        qs = qs.filter(stage_id=stage_id)
    obj = qs.first()
    if obj is None:
        if model.objects.filter(pk=pk).exists():
            raise DataNotOwnedError("无权访问他人数据")
        raise NotFoundError("资源不存在")
    return obj


def check_stage_writable(stage) -> None:
    """已归档阶段禁止写入（42201）。"""
    if stage is not None and stage.status == "archived":
        raise UnprocessableError("该阶段已归档，禁止修改")
