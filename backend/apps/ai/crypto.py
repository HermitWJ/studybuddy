"""用户 API Key 的对称加密、掩码与格式校验。"""
import base64
import hashlib
import re

from django.conf import settings

from apps.common.exceptions import ServiceError

from .exceptions import AiUpstreamError

DEFAULT_KEY_RE = r"^[A-Za-z0-9._-]{16,128}$"
MASK_CHAR = "•"


def _fernet():
    """由 AI_KEY_ENCRYPTION_SECRET（留空回退 SECRET_KEY）派生 Fernet 实例；按需导入避免缺依赖时拖垮 Django 启动。"""
    try:
        from cryptography.fernet import Fernet
    except ImportError as exc:
        raise ServiceError("AI 加密组件 cryptography 尚未安装，请先执行 pip install -r requirements.txt") from exc
    secret = getattr(settings, "AI_KEY_ENCRYPTION_SECRET", "") or settings.SECRET_KEY
    digest = hashlib.sha256(f"{secret}:studypath-ai-key-v1".encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def validate_key_format(api_key: str, provider: str = "deepseek") -> str:
    """去除首尾空白后按供应商正则校验，返回规范 Key；异常信息不回显输入。"""
    key = (api_key or "").strip()
    conf = (getattr(settings, "AI_PROVIDERS", None) or {}).get(provider) or {}
    pattern = conf.get("key_regex") or DEFAULT_KEY_RE
    if not re.fullmatch(pattern, key):
        raise ValueError("API Key 格式不正确，请确认完整复制（不要包含空格或换行）")
    return key


def encrypt_api_key(api_key: str) -> str:
    """明文 -> Fernet 密文（ASCII），用于写库。"""
    return _fernet().encrypt(api_key.encode("utf-8")).decode("ascii")


def decrypt_api_key(cipher: str) -> str:
    """密文 -> 明文；密钥被更换或数据损坏时抛 50201 / KEY_UNREADABLE。"""
    from cryptography.fernet import InvalidToken

    try:
        return _fernet().decrypt(cipher.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeDecodeError) as exc:
        raise AiUpstreamError("密钥无法解密，请重新配置 AI 密钥", data={"reason": "KEY_UNREADABLE"}) from exc


def mask_api_key(api_key: str) -> str:
    """仅保留前 3 位与后 4 位，例如 sk-••••••••3f9a。"""
    if len(api_key) < 12:
        return MASK_CHAR * 8
    return f"{api_key[:3]}{MASK_CHAR * 8}{api_key[-4:]}"
