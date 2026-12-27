"""自定义 JWT 认证类。

遵循 DRF 约定：未携带凭据时返回 None（由权限类决定是否放行匿名）；
携带了 Bearer 但无效/过期时交由 DRF 抛出 AuthenticationFailed 并映射为 40102。
"""
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.settings import api_settings

from .exceptions import AccountDisabledError


class StudyPathJWTAuthentication(JWTAuthentication):
    """Bearer JWT 认证，支持账号禁用状态检查。"""

    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header.strip():
            return None
        return super().authenticate(request)

    def get_user(self, validated_token):
        """不走 SimpleJWT 默认的 is_active 拦截规则，使禁用账号返回 40104 而非 40102。"""
        user_id = validated_token.payload.get(api_settings.USER_ID_CLAIM)
        user = get_user_model().objects.filter(pk=user_id).first() if user_id is not None else None
        if user is None:
            raise InvalidToken("令牌对应的用户不存在")
        if not getattr(user, "is_active", False):
            raise AccountDisabledError("账号已被禁用")
        return user

    def authenticate_header(self, request) -> str:
        return "Bearer"
