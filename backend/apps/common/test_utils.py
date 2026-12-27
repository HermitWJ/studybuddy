"""测试公共工厂辅助函数（非测试用例文件）。"""
from rest_framework.test import APIClient

from apps.stages.models import Stage
from apps.users.models import User, UserSetting


def make_user(username: str = "user1", password: str = "Passw0rd!", role: str = "student", **extra) -> User:
    defaults = {"nickname": username, "edu_level": "college", "is_active": True}
    defaults.update(extra)
    user = User.objects.create_user(username=username, password=password, role=role, **defaults)
    UserSetting.objects.get_or_create(user_id=user.id)
    return user


def auth_client(user: User) -> APIClient:
    from rest_framework_simplejwt.tokens import RefreshToken

    refresh = RefreshToken.for_user(user)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    return client


def make_stage(user: User, name: str = "大一上", grade: str = "大一", semester: str = "上学期", current: bool = True) -> Stage:
    stage = Stage.objects.create(
        user_id=user.id,
        grade=grade,
        semester=semester,
        edu_level=user.edu_level,
        name=name,
        status="active",
        is_current=current,
    )
    if current:
        Stage.objects.filter(user_id=user.id, is_current=True).exclude(pk=stage.pk).update(is_current=False)
    return stage
