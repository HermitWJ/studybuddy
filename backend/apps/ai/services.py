"""AI 配置、额度与三项 AI 业务的编排层（BYOK · 白名单：DeepSeek / 千问 / 豆包 / 智谱）。"""
import json
import logging
import re
import time
from typing import Iterator

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.common.codes import BizCode
from apps.common.exceptions import NotFoundError, ServiceError, ValidationError
from apps.common.visibility import public_or_owner_q
from apps.courses.models import Course, Resource
from apps.exams.models import AnswerRecord, Paper, PaperQuestion, Question
from apps.exams.services import visible_questions_q
from apps.stages import services as stage_services

from . import prompts, quota
from .client import get_client, list_providers
from .crypto import decrypt_api_key, encrypt_api_key, mask_api_key, validate_key_format
from .exceptions import AiNotConfiguredError, AiQuotaExceededError, AiTimeoutError, AiUpstreamError
from .models import AiCallLog, UserAiConfig

log = logging.getLogger("studypath")

DEFAULT_PROVIDER = "deepseek"
BIZ_EXPLAIN = "explain"
BIZ_QA = "qa"
BIZ_ESSAY_GRADE = "essay_grade"
GRADE_FEEDBACK_MAX_LEN = 500

CONFIG_MESSAGES = {
    "OK": "连接成功，AI 助手已就绪",
    "KEY_INVALID": "密钥无效或已失效，请检查后重新填写",
    "INSUFFICIENT_BALANCE": "该密钥所属账户余额不足，请充值后重试",
    "RATE_LIMITED": "请求过于频繁或已达模型额度上限，请稍后再试",
    "MODEL_UNAVAILABLE": "当前账号未开通所选模型，请先在供应商控制台开通",
    "BAD_REQUEST": "当前模型无法处理本次测试内容",
    "TIMEOUT": "连接 AI 服务超时，请检查网络后重试",
    "UNREACHABLE": "无法连接 AI 服务，请检查网络后重试",
    "UPSTREAM_ERROR": "AI 服务异常，请稍后再试",
    "KEY_UNREADABLE": "密钥无法解密，请重新填写",
}


def _providers() -> dict:
    return getattr(settings, "AI_PROVIDERS", None) or {}


def _default_choice() -> tuple[str, str]:
    """未配置时默认展示 DeepSeek（白名单缺失时回退第一家）。"""
    providers = _providers()
    pid = DEFAULT_PROVIDER if DEFAULT_PROVIDER in providers else next(iter(providers), DEFAULT_PROVIDER)
    conf = providers.get(pid) or {}
    models = conf.get("models") or [""]
    return pid, conf.get("default_model") or models[0]


def default_user_ai_config_kwargs() -> dict:
    """新用户注册时创建的默认空 Key 配置行（绝不放平台 Key）。"""
    provider, model = _default_choice()
    return {
        "provider": provider,
        "model": model,
        "api_key_cipher": "",
        "key_mask": "",
        "is_enabled": True,
        "verify_status": "untested",
        "last_verified_at": None,
    }


def _iso(dt) -> str | None:
    return dt.isoformat() if dt else None


def get_config_dict(user_id: int) -> dict:
    """组装配置状态：只有掩码与脱敏白名单，永远没有密文 / 明文 / base_url；无行时无副作用返回默认态。"""
    row = UserAiConfig.objects.filter(user_id=user_id).first()
    default_provider, default_model = _default_choice()
    has_key = bool(row and row.api_key_cipher)
    return {
        "server_enabled": bool(settings.AI_ENABLED),
        "configured": has_key,
        "need_guide": not has_key,
        "provider": row.provider if row else default_provider,
        "model": row.model if row else default_model,
        "is_enabled": bool(row and has_key and row.is_enabled),
        "key_mask": row.key_mask if has_key else "",
        "verify_status": row.verify_status if has_key else "untested",
        "last_verified_at": _iso(row.last_verified_at) if has_key else None,
        "quota": quota.quota_dict(user_id),
        "providers": list_providers(),
        "free_guide": getattr(settings, "AI_FREE_GUIDE", []),
    }


@transaction.atomic
def save_config(user_id: int, api_key: str, provider: str = DEFAULT_PROVIDER, model: str | None = None) -> dict:
    """加密并覆盖保存 Key；重置为 untested 并重新启用。事务内绝不发起网络请求。"""
    conf = _providers().get(provider)
    if conf is None:
        raise ValidationError("不支持的 AI 供应商")
    selected = model or conf.get("default_model") or (conf.get("models") or [""])[0]
    if selected not in (conf.get("models") or []):
        raise ValidationError("当前供应商不支持所选模型")
    try:
        key = validate_key_format(api_key, provider)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    try:
        cipher, mask = encrypt_api_key(key), mask_api_key(key)
    except Exception as exc:
        log.exception("ai_key_encrypt_failed uid=%s", user_id)
        raise ServiceError("密钥保存失败，请稍后重试") from exc
    UserAiConfig.objects.update_or_create(user_id=user_id, defaults={
        "provider": provider,
        "model": selected,
        "api_key_cipher": cipher,
        "key_mask": mask,
        "is_enabled": True,
        "verify_status": "untested",
        "last_verified_at": None,
    })
    return get_config_dict(user_id)


@transaction.atomic
def set_enabled(user_id: int, enabled: bool) -> dict:
    """启用 / 停用：锁定配置行，不删除 Key；未填 Key 时不可启用。"""
    row = UserAiConfig.objects.select_for_update().filter(user_id=user_id).first()
    if row is None or not row.api_key_cipher:
        raise AiNotConfiguredError("尚未配置 AI 密钥，请先完成 AI 接入向导")
    row.is_enabled = bool(enabled)
    row.save(update_fields=["is_enabled", "updated_at"])
    return get_config_dict(user_id)


def delete_config(user_id: int) -> None:
    """物理删除配置行（幂等），历史 ai_call_log 保留。"""
    UserAiConfig.objects.filter(user_id=user_id).delete()


def log_failed_upstream(user_id: int, row, biz_type: str, request_id: str,
                        stage_id: int | None, started_ms: int, exc: AiUpstreamError) -> None:
    """统一记录上游调用失败：Key 失效时回写配置状态并落错误日志。"""
    if (exc.data or {}).get("reason") in ("KEY_INVALID", "KEY_UNREADABLE"):
        _mark_verify(user_id, "failed")
    _write_log(user_id=user_id, stage_id=stage_id, biz_type=biz_type, request_id=request_id,
               started_ms=started_ms, status="error", provider=row.provider, model=row.model,
               error_code=str(exc.code))


def _mark_verify(user_id: int, status: str) -> None:
    UserAiConfig.objects.filter(user_id=user_id).update(verify_status=status, last_verified_at=timezone.now())


def test_config(user_id: int) -> dict:
    """用已保存的 provider + model + Key 测试：诊断结果放在 data.ok，失败不抛上游异常。"""
    if not settings.AI_ENABLED:
        raise AiNotConfiguredError("AI 助学暂未开启")
    row = UserAiConfig.objects.filter(user_id=user_id).first()
    if row is None or not row.api_key_cipher:
        raise AiNotConfiguredError("尚未配置 AI 密钥，请先填写并保存")
    if not row.is_enabled:
        raise AiNotConfiguredError("AI 助手已停用，请先启用后再测试")
    try:
        key = decrypt_api_key(row.api_key_cipher)
    except AiUpstreamError:
        _mark_verify(user_id, "failed")
        return {
            "ok": False, "reason": "KEY_UNREADABLE", "message": CONFIG_MESSAGES["KEY_UNREADABLE"],
            "latency_ms": 0, "verify_status": "failed",
        }
    ok, reason, latency = get_client(row.provider, row.model).test_key(key)
    _mark_verify(user_id, "ok" if ok else "failed")
    return {
        "ok": ok,
        "reason": reason,
        "message": CONFIG_MESSAGES.get(reason, CONFIG_MESSAGES["UPSTREAM_ERROR"]),
        "latency_ms": latency,
        "verify_status": "ok" if ok else "failed",
    }


def _prepare(user_id: int, biz_type: str, request_id: str) -> tuple[UserAiConfig, str, int | None, int]:
    """前置校验：开关 → 配置与 Key → 启用 → 额度 → 解密。失败在开流前抛 BusinessException。"""
    if not settings.AI_ENABLED:
        raise AiNotConfiguredError("AI 助学暂未开启")
    row = UserAiConfig.objects.filter(user_id=user_id).first()
    if row is None or not row.api_key_cipher:
        raise AiNotConfiguredError("尚未配置 AI 密钥，请在 AI 接入向导中领取免费额度或填写 Key")
    if not row.is_enabled:
        raise AiNotConfiguredError("AI 助手已停用，请在 AI 设置中重新开启")
    stage = stage_services.get_current_stage(user_id, required=False)
    stage_id = stage.id if stage is not None else None
    if quota.used_today(user_id) >= settings.AI_DAILY_QUOTA:
        AiCallLog.objects.create(
            user_id=user_id, stage_id=stage_id, biz_type=biz_type,
            provider=row.provider, model=row.model,
            status="limited", error_code=str(BizCode.AI_QUOTA_EXCEEDED), request_id=(request_id or "")[:64],
        )
        raise AiQuotaExceededError(f"今日 AI 调用已达上限（{settings.AI_DAILY_QUOTA} 次），明日自动重置")
    try:
        key = decrypt_api_key(row.api_key_cipher)
    except AiUpstreamError:
        _mark_verify(user_id, "failed")
        raise
    return row, key, stage_id, int(time.perf_counter() * 1000)


def _write_log(*, user_id: int, stage_id: int | None, biz_type: str, request_id: str,
               started_ms: int, status: str, provider: str = DEFAULT_PROVIDER, model: str = "",
               error_code: str | None = None, usage: dict | None = None) -> None:
    """写一条 ai_call_log 摘要；日志失败不影响主流程。"""
    u = usage or {}
    try:
        AiCallLog.objects.create(
            user_id=user_id, stage_id=stage_id, biz_type=biz_type,
            provider=provider, model=model or "",
            prompt_tokens=int(u.get("prompt_tokens") or 0),
            completion_tokens=int(u.get("completion_tokens") or 0),
            latency_ms=max(int(time.perf_counter() * 1000) - started_ms, 0),
            status=status, error_code=(error_code or None), request_id=(request_id or "")[:64],
        )
    except Exception:
        log.exception("ai_call_log_write_failed biz=%s rid=%s", biz_type, request_id)


def sse(event: str, data: dict) -> str:
    """单帧 SSE：event + 单行 JSON data + 空行。"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _stream_sse(*, user_id: int, stage_id: int | None, biz_type: str, request_id: str,
                started_ms: int, key: str, provider: str, model: str,
                messages: list[dict], max_tokens: int) -> Iterator[str]:
    """把 client.chat_stream 事件翻译为 SSE 帧；finally 中恰好写一条日志。"""
    usage: dict = {}
    result = {"status": "error", "code": str(BizCode.AI_UPSTREAM_ERROR), "reason": ""}
    try:
        for ev in get_client(provider, model).chat_stream(key, messages, max_tokens=max_tokens):
            etype = ev.get("type")
            if etype == "delta":
                yield sse("delta", {"text": ev.get("text", "")})
            elif etype == "usage":
                usage = ev.get("usage") or {}
            elif etype == "done":
                result.update(status="success", code="", reason="")
                yield sse("done", {
                    "request_id": request_id,
                    "provider": provider,
                    "model": model,
                    "usage": {
                        "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                        "completion_tokens": int(usage.get("completion_tokens") or 0),
                    },
                    "latency_ms": max(int(time.perf_counter() * 1000) - started_ms, 0),
                })
                break
            elif etype == "error":
                result.update(
                    status=ev.get("status", "error"),
                    code=str(ev.get("code") or BizCode.AI_UPSTREAM_ERROR),
                    reason=ev.get("reason", ""),
                )
                yield sse("error", {
                    "code": ev.get("code", BizCode.AI_UPSTREAM_ERROR),
                    "message": ev.get("message", "AI 服务异常"),
                    "reason": result["reason"], "request_id": request_id,
                })
                break
    except GeneratorExit:
        result.update(status="error", code="CLIENT_ABORT", reason="CLIENT_ABORT")
        raise
    except Exception:
        result.update(status="error", code=str(BizCode.INTERNAL_ERROR), reason="INTERNAL")
        log.exception("ai_stream_wrapper_error biz=%s rid=%s", biz_type, request_id)
        yield sse("error", {
            "code": BizCode.INTERNAL_ERROR, "message": "AI 服务异常，请稍后再试",
            "reason": "INTERNAL", "request_id": request_id,
        })
    finally:
        if result["reason"] in ("KEY_INVALID", "KEY_UNREADABLE"):
            _mark_verify(user_id, "failed")
        elif result["status"] == "success":
            _mark_verify(user_id, "ok")
        _write_log(
            user_id=user_id, stage_id=stage_id, biz_type=biz_type, request_id=request_id,
            started_ms=started_ms, status=result["status"], provider=provider, model=model,
            error_code=result["code"] or None, usage=usage,
        )


def prepare_explain(request, params: dict) -> Iterator[str]:
    """M2-08：校验资源可见性后返回 SSE 生成器（业务异常在开流前抛出）。"""
    user = request.user
    rid = getattr(request, "request_id", "-")
    row, key, stage_id, started_ms = _prepare(user.id, BIZ_EXPLAIN, rid)
    resource = Resource.objects.filter(
        public_or_owner_q(user.id, user.edu_level), pk=params["resource_id"]
    ).first()
    if resource is None:
        raise NotFoundError("课件不存在或不可见")
    messages = prompts.build_explain(params["mode"], params["source_text"])
    return _stream_sse(
        user_id=user.id, stage_id=stage_id, biz_type=BIZ_EXPLAIN, request_id=rid,
        started_ms=started_ms, key=key, provider=row.provider, model=row.model,
        messages=messages, max_tokens=settings.AI_MAX_OUTPUT_TOKENS,
    )


def prepare_qa(request, params: dict) -> Iterator[str]:
    """M4-15：题目/课件多轮答疑；材料由服务端查库拼装，messages 只接受 user/assistant。"""
    user = request.user
    rid = getattr(request, "request_id", "-")
    row, key, stage_id, started_ms = _prepare(user.id, BIZ_QA, rid)
    if params.get("resource_id"):
        from apps.courses.courseware import get_page_text

        resource = Resource.objects.filter(
            public_or_owner_q(user.id, user.edu_level), pk=params["resource_id"]
        ).first()
        if resource is None:
            raise NotFoundError("课件不存在或不可见")
        page_no = params.get("page_no") or 1
        context_text = (params.get("context_text") or "").strip() or get_page_text(resource, page_no)
        course_name = Course.objects.filter(pk=resource.course_id).values_list("name", flat=True).first() or ""
        messages = prompts.build_resource_qa(
            course_name=course_name, resource_title=resource.title,
            context_text=context_text, history=params["messages"],
        )
        return _stream_sse(
            user_id=user.id, stage_id=stage_id, biz_type=BIZ_QA, request_id=rid,
            started_ms=started_ms, key=key, provider=row.provider, model=row.model,
            messages=messages, max_tokens=settings.AI_MAX_OUTPUT_TOKENS,
        )
    question = Question.objects.filter(
        visible_questions_q(user.id, user.edu_level), pk=params["question_id"]
    ).first()
    if question is None:
        raise NotFoundError("题目不存在或不可见")
    last_answer = (
        AnswerRecord.objects.filter(user_id=user.id, question_id=question.id)
        .order_by("-answered_at").values_list("user_answer", flat=True).first()
    ) or ""
    options = json.dumps(question.options, ensure_ascii=False) if question.options else ""
    messages = prompts.build_qa(
        stem=question.stem, options=options, answer=question.answer,
        analysis=question.analysis or "", user_answer=str(last_answer), history=params["messages"],
    )
    return _stream_sse(
        user_id=user.id, stage_id=stage_id, biz_type=BIZ_QA, request_id=rid,
        started_ms=started_ms, key=key, provider=row.provider, model=row.model,
        messages=messages, max_tokens=settings.AI_MAX_OUTPUT_TOKENS,
    )


def _parse_grade_output(content: str, max_score: int) -> dict | None:
    """解析并校验模型 JSON，裁剪 score 到 [0, max_score]；非法返回 None。"""
    raw = (content or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE).strip()
    try:
        obj = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(obj, dict):
        return None
    score, feedback = obj.get("score"), obj.get("feedback")
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        return None
    if not isinstance(feedback, str) or not feedback.strip():
        return None
    return {"score": max(0, min(int(round(score)), max_score)), "feedback": feedback.strip()[:GRADE_FEEDBACK_MAX_LEN]}


def _load_grade_context(user_id: int, paper_id: int, question_id: int):
    """校验评阅前提（归属 → 已交卷 → 卷中简答题 → 作答非空），返回上下文元组（无事务/无 AI 调用）。"""
    paper = Paper.objects.filter(user_id=user_id, pk=paper_id).first()
    if paper is None:
        raise NotFoundError("试卷不存在")
    if paper.status != "submitted":
        raise ValidationError("试卷尚未提交，请先交卷后再评阅")
    pq = PaperQuestion.objects.filter(paper_id=paper.id, question_id=question_id).first()
    ar = AnswerRecord.objects.filter(paper_id=paper.id, question_id=question_id, user_id=user_id).first()
    if pq is None or ar is None:
        raise NotFoundError("作答记录不存在")
    question = Question.objects.filter(pk=question_id, qtype="essay").first()
    if question is None:
        raise ValidationError("该题不支持主观题评阅")
    user_answer = (ar.user_answer or "").strip()
    if not user_answer:
        raise ValidationError("未作答，无法评阅")
    return paper, pq, question, ar, user_answer


def grade_essay(request, paper_id: int, question_id: int) -> dict:
    """M4-14：事务外独立调用；失败不改 answer_record；成功只写 ai_score / ai_feedback。"""
    user = request.user
    rid = getattr(request, "request_id", "-")
    row, key, stage_id, started_ms = _prepare(user.id, BIZ_ESSAY_GRADE, rid)
    paper, pq, question, ar, user_answer = _load_grade_context(user.id, paper_id, question_id)
    max_score = int(pq.score)
    messages = prompts.build_essay_grade(
        stem=question.stem, ref_answer=question.answer, analysis=question.analysis or "",
        user_answer=user_answer, max_score=max_score,
    )
    try:
        content, usage = get_client(row.provider, row.model).chat(
            key, messages, max_tokens=settings.AI_ESSAY_MAX_TOKENS, temperature=0.2
        )
    except AiTimeoutError as exc:
        _write_log(user_id=user.id, stage_id=stage_id, biz_type=BIZ_ESSAY_GRADE, request_id=rid,
                   started_ms=started_ms, status="timeout", provider=row.provider, model=row.model,
                   error_code=str(exc.code))
        raise
    except AiUpstreamError as exc:
        log_failed_upstream(user.id, row, BIZ_ESSAY_GRADE, rid, stage_id, started_ms, exc)
        raise
    parsed = _parse_grade_output(content, max_score)
    if parsed is None:
        _write_log(user_id=user.id, stage_id=stage_id, biz_type=BIZ_ESSAY_GRADE, request_id=rid,
                   started_ms=started_ms, status="error", provider=row.provider, model=row.model,
                   error_code=str(BizCode.AI_UPSTREAM_ERROR))
        raise AiUpstreamError("AI 评阅结果异常，请重试或先自评", data={"reason": "BAD_OUTPUT"})
    AnswerRecord.objects.filter(pk=ar.pk, user_id=user.id).update(
        ai_score=parsed["score"], ai_feedback=parsed["feedback"]
    )
    _mark_verify(user.id, "ok")
    _write_log(user_id=user.id, stage_id=stage_id, biz_type=BIZ_ESSAY_GRADE, request_id=rid,
               started_ms=started_ms, status="success", provider=row.provider, model=row.model, usage=usage)
    return {
        "paper_id": paper.id, "question_id": question.id,
        "ai_score": parsed["score"], "ai_feedback": parsed["feedback"],
        "max_score": max_score, "suggestion_only": True, "request_id": rid,
    }
