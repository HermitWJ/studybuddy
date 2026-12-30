"""AI 生成自测题库（预览草稿模式：默认只校验并返回草稿，不直接写题库）。"""
import json
import logging
import re

from django.conf import settings

from apps.common.codes import BizCode
from apps.common.exceptions import NotFoundError, ValidationError
from apps.common.visibility import public_or_owner_q
from apps.courses.courseware import get_resource_text
from apps.courses.models import Course, Resource, ScheduleItem
from apps.courses.services import owner_course
from apps.exams.serializers import QuestionBatchItemSerializer
from apps.stages.models import Stage

from .client import get_client
from .exceptions import AiTimeoutError, AiUpstreamError
from .prompts import build_generate_questions
from .quota import Ticket, settle
from .services import _mark_verify, _prepare, _write_log, log_failed_upstream

log = logging.getLogger("studypath")

BIZ_GEN_QUIZ = "gen_quiz"
WEEKDAY_NAMES = {1: "周一", 2: "周二", 3: "周三", 4: "周四", 5: "周五", 6: "周六", 7: "周日"}


def _extract_json_array(text: str) -> list:
    """从模型输出中提取 JSON 数组（兼容剥除 ```json 代码块围栏）。"""
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE).strip()
    start, end = raw.find("["), raw.rfind("]")
    if start < 0 or end <= start:
        raise AiUpstreamError("AI 生成的题目格式无法解析，请重试", data={"reason": "BAD_OUTPUT"})
    try:
        parsed = json.loads(raw[start:end + 1])
    except ValueError as exc:
        raise AiUpstreamError("AI 生成的题目 JSON 解析失败，请重试", data={"reason": "BAD_OUTPUT"}) from exc
    if not isinstance(parsed, list):
        raise AiUpstreamError("AI 生成的题目不是数组，请重试", data={"reason": "BAD_OUTPUT"})
    return parsed


def _build_quiz_context(user, params: dict) -> tuple[str, str, int | None]:
    """校验所选课程/课件归属并拼装课表+课件正文上下文；越权在调用 AI 前抛 40401。"""
    course_ids = list(dict.fromkeys(params.get("course_ids") or []))
    resource_ids = list(dict.fromkeys(params.get("resource_ids") or []))
    stage_sub = Stage.objects.filter(user_id=user.id).values_list("id", flat=True)
    owned_courses = {c.id: c for c in Course.objects.filter(pk__in=course_ids, stage_id__in=stage_sub)} if course_ids else {}
    if any(cid not in owned_courses for cid in course_ids):
        raise NotFoundError("所选课程不存在或不可见")

    resources = list(Resource.objects.filter(
        public_or_owner_q(user.id, user.edu_level), pk__in=resource_ids
    )) if resource_ids else []
    res_map = {r.id: r for r in resources}
    if any(rid not in res_map for rid in resource_ids):
        raise NotFoundError("所选课件不存在或不可见")

    parts: list[str] = []
    if course_ids:
        lessons = ScheduleItem.objects.filter(course_id__in=course_ids).order_by("weekday", "start_time")
        by_course: dict[int, list[str]] = {cid: [] for cid in course_ids}
        for it in lessons:
            by_course[it.course_id].append(
                f"{WEEKDAY_NAMES.get(it.weekday, '')} {it.start_time.strftime('%H:%M')}-{it.end_time.strftime('%H:%M')}"
            )
        for cid in course_ids:
            c = owned_courses[cid]
            parts.append(f"课程「{c.name}」课表安排：{'；'.join(by_course[cid][:10]) or '暂无具体排课'}")

    # 均分剩余字符预算给各课件正文，防止单本大课件挤占全部上下文
    total_budget = int(getattr(settings, "AI_GEN_MAX_INPUT_CHARS", 12000))
    used_so_far = sum(len(p) + 2 for p in parts)
    remain_budget = max(total_budget - used_so_far, 500)
    if resources:
        per_budget = max(remain_budget // len(resources), 300)
        for r in resources:
            course_label = Course.objects.filter(pk=r.course_id).values_list("name", flat=True).first() or ""
            text = get_resource_text(r, max_chars=min(per_budget, total_budget))
            parts.append(f"课件《{r.title}》（课程：{course_label or '未关联'}）正文：\n{text}")

    context_text = "\n\n".join(parts)[:total_budget]
    target_course_id = params.get("course_id")
    if target_course_id:
        owner_course(user.id, int(target_course_id))
        target_course_id = int(target_course_id)
    elif course_ids:
        target_course_id = course_ids[0]
    elif resources and resources[0].course_id:
        cid = resources[0].course_id
        owned_ids = set(Course.objects.filter(pk=cid, stage_id__in=stage_sub).values_list("id", flat=True))
        target_course_id = cid if cid in owned_ids else None
    else:
        target_course_id = None

    label_names = [owned_courses[cid].name for cid in course_ids]
    if not label_names and resources:
        label_names = sorted({Course.objects.filter(pk=r.course_id).values_list("name", flat=True).first() for r in resources if r.course_id} - {None})
    course_label = "、".join(label_names) or "综合课程"
    return context_text, course_label, target_course_id


def _log_call(user_id: int, stage_id: int, request_id: str, ticket: Ticket, row,
              status: str, error_code: str = "", usage: dict | None = None) -> None:
    _write_log(user_id=user_id, stage_id=stage_id, biz_type=BIZ_GEN_QUIZ, request_id=request_id,
               ticket=ticket, status=status, provider=row.provider, model=row.model,
               error_code=error_code, usage=usage)


def _filter_drafts(raw_items: list, params: dict, target_course_id: int | None) -> tuple[list[dict], int]:
    drafts: list[dict] = []
    dropped = 0
    for raw in raw_items[:params["count"] * 2]:
        if len(drafts) >= params["count"]:
            break
        if not isinstance(raw, dict):
            dropped += 1
            continue
        candidate = dict(raw)
        candidate["course_id"] = target_course_id
        candidate.setdefault("difficulty", params["difficulty"])
        ser = QuestionBatchItemSerializer(data=candidate)
        if ser.is_valid():
            drafts.append(ser.validated_data)
        else:
            dropped += 1
    return drafts, dropped


def generate_questions(user, params: dict, request_id: str) -> dict:
    """生成并过滤草稿题目；不在数据库事务中调用模型；预览接口不直接写 Question 表。"""
    context_text, course_label, target_course_id = _build_quiz_context(user, params)
    if not context_text.strip():
        prompt_only = (params.get("prompt") or "").strip()
        if not prompt_only:
            raise ValidationError("所选课程与课件中没有可用于出题的文字内容，请补充提示词或换选课件")
        context_text = f"（未提供课件材料，请依据用户命题要求命题）\n命题范围要求：{prompt_only}"
    messages = build_generate_questions(
        context_text=context_text, course_name=course_label, prompt=params.get("prompt") or "",
        qtypes=params["qtypes"], count=params["count"], difficulty=params["difficulty"],
    )
    row, key, stage_id, ticket = _prepare(user.id, BIZ_GEN_QUIZ, request_id)
    with settle(ticket):
        try:
            content, usage = get_client(row.provider, row.model).chat(
                key, messages, max_tokens=settings.AI_GEN_MAX_OUTPUT_TOKENS, temperature=0.5
            )
            raw_items = _extract_json_array(content)
        except AiTimeoutError as exc:
            _log_call(user.id, stage_id, request_id, ticket, row, "timeout", error_code=str(exc.code))
            raise
        except AiUpstreamError as exc:
            log_failed_upstream(user.id, row, BIZ_GEN_QUIZ, request_id, stage_id, ticket, exc)
            raise

        drafts, dropped = _filter_drafts(raw_items, params, target_course_id)
        if not drafts:
            _log_call(user.id, stage_id, request_id, ticket, row,
                      "error", error_code=str(BizCode.AI_UPSTREAM_ERROR))
            raise AiUpstreamError("AI 本次生成的题目格式不合格，请调整提示词重试", data={"reason": "BAD_OUTPUT"})

        _mark_verify(user.id, "ok")
        _log_call(user.id, stage_id, request_id, ticket, row, "success", usage=usage)
        return {"drafts": drafts, "dropped_count": dropped, "context_chars": len(context_text)}
