"""文件上传安全校验与通用请求参数解析工具。"""
from uuid import uuid4

from django.core.files.uploadedfile import UploadedFile

from .exceptions import PayloadTooLargeError, UnsupportedFileError, ValidationError

ALLOWED_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".doc", ".docx", ".ppt", ".pptx", ".txt", ".xlsx", ".json"}
MAX_UPLOAD_BYTES = 100 * 1024 * 1024

# 扩展名对应的允许 MIME（基础校验，拦截显式声明的不匹配 MIME）
MIME_TYPES_BY_EXT = {
    ".pdf": {"application/pdf"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".gif": {"image/gif"},
    ".doc": {"application/msword"},
    ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/zip"},
    ".ppt": {"application/vnd.ms-powerpoint"},
    ".pptx": {"application/vnd.openxmlformats-officedocument.presentationml.presentation", "application/zip"},
    ".txt": {"text/plain"},
    ".xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/zip"},
    ".json": {"application/json", "text/plain"},
}
GENERIC_BINARY_MIMES = {"application/octet-stream"}

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif"}
IMAGE_SIGNATURES = {
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".gif": (b"GIF87a", b"GIF89a"),
}


def validate_upload(upload: UploadedFile) -> str:
    """校验扩展名、大小与 MIME 基础一致性，返回带点的小写扩展名（如 '.pdf'）。"""
    ext = f".{upload.name.rsplit('.', 1)[-1].lower()}" if "." in upload.name else ""
    if ext not in ALLOWED_EXTS:
        raise UnsupportedFileError(f"不支持的文件类型，仅允许：{', '.join(sorted(ALLOWED_EXTS))}")
    if upload.size > MAX_UPLOAD_BYTES:
        raise PayloadTooLargeError("课件大小不能超过 100MB")
    ct = (getattr(upload, "content_type", "") or "").split(";")[0].strip().lower()
    if ct and ct not in MIME_TYPES_BY_EXT[ext] and ct not in GENERIC_BINARY_MIMES:
        raise UnsupportedFileError(f"文件 MIME 类型({ct})与扩展名 {ext} 不匹配")
    return ext


def validate_avatar(upload: UploadedFile) -> str:
    """头像专用校验：仅图片扩展名 + 图片 MIME + 文件魔数头校验。"""
    if upload.size > 20 * 1024 * 1024:
        raise PayloadTooLargeError("头像大小不能超过 20MB")
    ext = validate_upload(upload)
    if ext not in IMAGE_EXTS:
        raise UnsupportedFileError("头像仅支持 png / jpg / jpeg / gif 图片文件")
    head = upload.read(16)
    upload.seek(0)
    if not any(head.startswith(sig) for sig in IMAGE_SIGNATURES[ext]):
        raise UnsupportedFileError("头像文件内容不是有效的图片")
    return ext


def safe_filename(upload: UploadedFile) -> str:
    """UUID 重命名并剥离目录，防路径穿越。"""
    ext = f".{upload.name.rsplit('.', 1)[-1].lower()}" if "." in upload.name else ""
    return f"{uuid4().hex}{ext}"


def clean_query_params(params) -> dict:
    """将 QueryDict / dict 转成普通 dict，并剔除空字符串值（空串视为未传该筛选条件）。"""
    return {k: v for k, v in params.items() if v != ""}


def parse_int_param(value, name: str, min_value: int | None = None, max_value: int | None = None) -> int:
    """解析整数参数，非法时抛业务 40001 而非未捕获 ValueError(500)。"""
    if isinstance(value, bool) or value is None:
        raise ValidationError(f"{name} 须为整数")
    try:
        result = int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{name} 须为整数") from exc
    if min_value is not None and result < min_value:
        raise ValidationError(f"{name} 须不小于 {min_value}")
    if max_value is not None and result > max_value:
        raise ValidationError(f"{name} 须不大于 {max_value}")
    return result
