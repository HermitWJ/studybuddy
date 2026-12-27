"""公共内容可见性统一口径（Q-09）与 Django Admin 公共三表配置。"""
from django.db.models import Q

STATUS_DRAFT = 0
STATUS_PUBLISHED = 1
STATUS_OFFLINE = 2


def public_or_owner_q(user_id: int, edu_level: str) -> Q:
    """学生端可见：管理员上架且同学段的公共内容 OR 本人内容。"""
    return Q(owner_id__isnull=True, status=STATUS_PUBLISHED, edu_level=edu_level) | Q(owner_id=user_id)


def assert_public_editable(obj, user_id: int, label: str = "内容") -> None:
    """校验公共/个人内容归属：公共内容或他人内容抛 40302。"""
    from .exceptions import DataNotOwnedError

    if obj.owner_id is None or obj.owner_id != user_id:
        raise DataNotOwnedError(f"{label}只读或无权修改，不可修改或删除")
