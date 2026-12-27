"""用户域序列化器。"""
from rest_framework import serializers

from apps.common.exceptions import ConflictError

from .models import User, UserSetting


class RegisterSerializer(serializers.Serializer):
    """注册入参校验。"""

    username = serializers.CharField(min_length=3, max_length=64, trim_whitespace=True)
    password = serializers.CharField(min_length=6, max_length=128, write_only=True, trim_whitespace=False)
    edu_level = serializers.ChoiceField(
        choices=[("college", "大学"), ("high", "高中"), ("middle", "初中")],
        required=False,
        default="college",
    )

    def validate_username(self, value: str) -> str:
        if not value or value.strip() != value:
            raise serializers.ValidationError("用户名不能为空且首尾不能含空格")
        if User.objects.filter(username=value).exists():
            raise ConflictError("用户名已存在")
        return value


class LoginSerializer(serializers.Serializer):
    """登录入参校验。"""

    username = serializers.CharField(max_length=64)
    password = serializers.CharField(max_length=128, write_only=True, trim_whitespace=False)


class RefreshSerializer(serializers.Serializer):
    """刷新令牌入参。"""

    refresh = serializers.CharField(max_length=1024)


class UserProfileSerializer(serializers.ModelSerializer):
    """用户名片序列化（绝不输出密码哈希）。"""

    class Meta:
        model = User
        fields = ["id", "username", "nickname", "avatar", "major", "grade", "role", "edu_level"]
        read_only_fields = ["id", "username", "role", "edu_level"]


class UserSettingSerializer(serializers.ModelSerializer):
    """用户设置序列化。"""

    class Meta:
        model = UserSetting
        fields = ["weekly_goal_min", "remind_time", "notify_enabled"]
