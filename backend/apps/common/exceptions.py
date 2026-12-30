"""业务异常类层次。"""
from typing import Any

from .codes import BizCode


class BusinessException(Exception):
    """所有可预期业务异常的基类。"""

    http_status = 400
    code = BizCode.PARAM_INVALID

    def __init__(
        self,
        message: str = "请求处理失败",
        code: int | None = None,
        data: Any = None,
        http_status: int | None = None,
    ) -> None:
        self.message = message
        self.code = code or self.code
        self.data = data
        if http_status is not None:
            self.http_status = http_status
        super().__init__(message)


class ValidationError(BusinessException):
    """参数校验失败。"""

    http_status, code = 400, BizCode.PARAM_INVALID


class FieldIllegalError(BusinessException):
    """分页/排序字段非法。"""

    http_status, code = 400, BizCode.FIELD_ILLEGAL


class UnauthorizedError(BusinessException):
    """未携带令牌。"""

    http_status, code = 401, BizCode.TOKEN_MISSING


class TokenInvalidError(BusinessException):
    """令牌过期或无效。"""

    http_status, code = 401, BizCode.TOKEN_INVALID


class LoginFailedError(BusinessException):
    """账号或密码错误。"""

    http_status, code = 401, BizCode.LOGIN_FAILED


class AccountDisabledError(BusinessException):
    """账号被禁用。"""

    http_status, code = 401, BizCode.ACCOUNT_DISABLED


class ForbiddenError(BusinessException):
    """角色权限不足。"""

    http_status, code = 403, BizCode.ROLE_DENIED


class DataNotOwnedError(BusinessException):
    """越权访问他人数据或修改公共内容。"""

    http_status, code = 403, BizCode.DATA_NOT_OWNED


class NotFoundError(BusinessException):
    """资源不存在。"""

    http_status, code = 404, BizCode.RESOURCE_NOT_FOUND


class VersionConflictError(BusinessException):
    """客户端依据的版本已经过期。"""

    http_status, code = 409, BizCode.VERSION_CONFLICT


class ConflictError(BusinessException):
    """用户名冲突。"""

    http_status, code = 409, BizCode.USERNAME_EXISTS


class ScheduleConflictError(BusinessException):
    """课表时间冲突。"""

    http_status, code = 409, BizCode.SCHEDULE_CONFLICT


class StageDuplicateError(BusinessException):
    """阶段重复。"""

    http_status, code = 409, BizCode.STAGE_DUPLICATE


class CheckinDuplicateError(BusinessException):
    """重复打卡。"""

    http_status, code = 409, BizCode.CHECKIN_DUPLICATE


class PayloadTooLargeError(BusinessException):
    """文件大小超限。"""

    http_status, code = 413, BizCode.FILE_TOO_LARGE


class UnsupportedFileError(BusinessException):
    """文件类型不支持。"""

    http_status, code = 415, BizCode.FILE_TYPE_UNSUPPORTED


class UnprocessableError(BusinessException):
    """业务规则不满足（默认阶段已归档）。"""

    http_status, code = 422, BizCode.STAGE_ARCHIVED


class PaperSubmittedError(BusinessException):
    """试卷重复提交。"""

    http_status, code = 422, BizCode.PAPER_SUBMITTED


class PaperEmptyError(BusinessException):
    """试卷为空或空白卷。"""

    http_status, code = 422, BizCode.PAPER_EMPTY


class TooManyRequestsError(BusinessException):
    """请求过于频繁。"""

    http_status, code = 429, BizCode.TOO_MANY_REQUESTS


class ServiceError(BusinessException):
    """内部服务错误。"""

    http_status, code = 500, BizCode.INTERNAL_ERROR
