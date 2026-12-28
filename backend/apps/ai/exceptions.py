"""AI 模块业务异常：统一由 apps.common.handler 输出信封。"""
from apps.common.codes import BizCode
from apps.common.exceptions import BusinessException


class AiNotConfiguredError(BusinessException):
    """AI 未开启 / 用户未配置 Key / 已停用。"""

    http_status, code = 503, BizCode.AI_NOT_CONFIGURED


class AiUpstreamError(BusinessException):
    """上游模型服务异常（Key 失效、余额不足、限流、响应不可解析等）。"""

    http_status, code = 502, BizCode.AI_UPSTREAM_ERROR


class AiTimeoutError(BusinessException):
    """上游模型调用超时。"""

    http_status, code = 504, BizCode.AI_TIMEOUT


class AiQuotaExceededError(BusinessException):
    """平台每日保护限额已满。"""

    http_status, code = 429, BizCode.AI_QUOTA_EXCEEDED
