"""题库、组卷、草稿、交卷判分与错题本服务。"""
import re

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from apps.common.exceptions import (
    DataNotOwnedError,
    NotFoundError,
    PaperEmptyError,
    PaperSubmittedError,
    ValidationError,
)
from apps.common.permissions import check_stage_writable
from apps.stages.models import Stage
from apps.stages.services import get_current_stage, resolve_stage_id

from .models import AnswerRecord, Paper, PaperQuestion, Question, WrongBook, WrongCollectionItem

OBJECTIVE_TYPES = {"single", "multiple", "judge", "blank"}
STATUS_PUBLISHED = 1
DEFAULT_COMPOSE_COUNT = 10
FULL_SCORE = 100


def visible_questions_q(user_id: int, edu_level: str, scope: str = "all", active_only: bool = False) -> Q:
    """公共题库（上架且同学段）+ 本人题库。"""
    if scope == "public":
        return Q(owner_id__isnull=True, status=STATUS_PUBLISHED, edu_level=edu_level)
    if scope == "mine":
        return Q(owner_id=user_id, status__in=[0, STATUS_PUBLISHED])
    own_q = (
        Q(owner_id=user_id, status=STATUS_PUBLISHED)
        if active_only
        else Q(owner_id=user_id, status__in=[0, STATUS_PUBLISHED])
    )
    return Q(owner_id__isnull=True, status=STATUS_PUBLISHED, edu_level=edu_level) | own_q


def question_to_dict(q: Question, user_id: int | None = None, with_answer: bool = True) -> dict:
    d = {
        "id": q.id,
        "question_id": q.id,
        "course_id": q.course_id,
        "chapter": q.chapter,
        "qtype": q.qtype,
        "stem": q.stem,
        "options": q.options,
        "difficulty": q.difficulty,
        "edu_level": q.edu_level,
        "status": q.status,
        "source": q.source,
        "public": q.owner_id is None,
        "can_edit": q.owner_id is not None and q.owner_id == user_id,
    }
    if with_answer:
        d["answer"] = q.answer
        d["analysis"] = q.analysis or ""
    return d


def list_questions(user_id: int, edu_level: str, filters: dict) -> list[dict]:
    """题库列表（公共只读 + 自建）。"""
    scope = filters.get("scope", "all")
    if scope not in ("all", "public", "mine"):
        raise ValidationError("scope 仅支持 all / public / mine")
    qs = Question.objects.filter(visible_questions_q(user_id, edu_level, scope)).order_by("-created_at")
    if filters.get("course_id"):
        qs = qs.filter(course_id=int(filters["course_id"]))
    if filters.get("chapter"):
        qs = qs.filter(chapter=filters["chapter"])
    if filters.get("difficulty"):
        qs = qs.filter(difficulty=filters["difficulty"])
    if filters.get("qtype"):
        qs = qs.filter(qtype=filters["qtype"])
    if filters.get("keyword"):
        qs = qs.filter(stem__icontains=str(filters["keyword"])[:50])
    if filters.get("source") in ("manual", "ai"):
        qs = qs.filter(source=filters["source"])
    return [question_to_dict(q, user_id) for q in qs[:200]]


def create_question(user_id: int, edu_level: str, data: dict, source: str = "manual") -> Question:
    if data.get("course_id"):
        from apps.courses.services import owner_course

        data["course_id"] = owner_course(user_id, int(data["course_id"])).id
    return Question.objects.create(
        owner_id=user_id,
        creator_id=user_id,
        course_id=data.get("course_id") or None,
        chapter=data.get("chapter") or "",
        qtype=data["qtype"],
        stem=data["stem"],
        options=data.get("options"),
        answer=data["answer"],
        analysis=data.get("analysis") or "",
        difficulty=data.get("difficulty") or "medium",
        edu_level=data.get("edu_level") or edu_level,
        status=STATUS_PUBLISHED,
        source=source if source in ("manual", "ai") else "manual",
    )


@transaction.atomic
def batch_create_questions(user_id: int, edu_level: str, items: list[dict], source: str = "ai") -> list[dict]:
    """整批原子创建私有题库（任一题 course_id 非本人等异常则整批回滚）。"""
    created = []
    for item in items:
        data = dict(item)
        data.pop("owner_id", None)
        data["edu_level"] = edu_level
        q = create_question(user_id, edu_level, data, source=source)
        created.append(question_to_dict(q, user_id))
    return created


def _owned_question(user_id: int, pk: int) -> Question:
    q = Question.objects.select_for_update().filter(pk=pk).first()
    if q is None:
        raise NotFoundError("题目不存在")
    if q.owner_id is None or q.owner_id != user_id:
        raise DataNotOwnedError("公共题库或他人题目只读，不可修改或删除")
    return q


@transaction.atomic
def update_question(user_id: int, pk: int, data: dict) -> Question:
    q = _owned_question(user_id, pk)
    if "course_id" in data and data["course_id"]:
        from apps.courses.services import owner_course

        data["course_id"] = owner_course(user_id, int(data["course_id"])).id
    for field in ("course_id", "chapter", "qtype", "stem", "options", "answer", "analysis", "difficulty"):
        if field in data:
            setattr(q, field, data[field])
    q.save()
    return q


@transaction.atomic
def delete_question(user_id: int, pk: int) -> dict:
    """删除自建题目：若已被历史试卷引用则做下架隐藏以保留试卷可追溯。"""
    q = _owned_question(user_id, pk)
    if any(m.objects.filter(question_id=q.id).exists() for m in (PaperQuestion, WrongBook, WrongCollectionItem)):
        q.status = 2
        q.save(update_fields=["status", "updated_at"])
        return {"id": q.id, "deleted": False, "hidden": True}
    q.delete()
    return {"id": pk, "deleted": True, "hidden": False}


def judge_objective(q: Question, user_answer) -> bool:
    """客观题规则判分。"""
    if user_answer is None or str(user_answer).strip() == "":
        return False
    ans = str(user_answer).strip()
    std = str(q.answer).strip()
    if q.qtype == "single":
        return ans.upper() == std.upper()
    if q.qtype == "judge":
        return ans == std
    if q.qtype == "multiple":
        norm = lambda s: {p.upper() for p in re.split(r"[,，\s]+", s.strip()) if p}
        return norm(ans) == norm(std)
    if q.qtype == "blank":
        return ans.lower() == std.lower()
    return False


def _compose_pool_q(user_id: int, edu_level: str) -> Q:
    return Q(owner_id__isnull=True, status=STATUS_PUBLISHED, edu_level=edu_level) | Q(
        owner_id=user_id, status=STATUS_PUBLISHED
    )


def _pool_for_compose(user_id: int, edu_level: str) -> list[Question]:
    return list(Question.objects.filter(_compose_pool_q(user_id, edu_level)))


def _select_questions(user_id: int, edu_level: str, data: dict) -> list[Question]:
    question_ids = data.get("question_ids")
    if question_ids is not None:
        if not question_ids:
            raise ValidationError("手动选题列表不能为空")
        if len(question_ids) > 100:
            raise ValidationError("手动选题数量不能超过 100")
        dedup_ids = list(dict.fromkeys(int(i) for i in question_ids))
        # 仅查本次传入 ID 范围内的可用题，保持传入顺序，避免全量加载题库
        pmap = {q.id: q for q in Question.objects.filter(_compose_pool_q(user_id, edu_level), pk__in=dedup_ids)}
        selected = [pmap[i] for i in dedup_ids if i in pmap]
        if len(selected) != len(dedup_ids):
            raise ValidationError("包含不存在或不可用的题目")
        return selected

    pool = _pool_for_compose(user_id, edu_level)
    pmap = {q.id: q for q in pool}
    if data.get("from_wrong"):
        wrong_ids = list(
            WrongBook.objects.filter(user_id=user_id, is_mastered=False)
            .order_by("-wrong_count", "-last_wrong_at")
            .values_list("question_id", flat=True)[: int(data.get("count") or 10)]
        )
        return [pmap[i] for i in wrong_ids if i in pmap]

    qs = Question.objects.filter(pk__in=[q.id for q in pool])
    if data.get("course_id"):
        qs = qs.filter(course_id=int(data["course_id"]))
    if data.get("qtype"):
        qs = qs.filter(qtype=data["qtype"])
    if data.get("chapter"):
        qs = qs.filter(chapter=data["chapter"])
    return list(qs.order_by("?")[: int(data.get("count") or DEFAULT_COMPOSE_COUNT)])


@transaction.atomic
def compose_paper(user_id: int, edu_level: str, data: dict) -> Paper:
    """手动勾选或随机/错题抽题组卷，总分精确等于 100。"""
    stage = get_current_stage(user_id)
    check_stage_writable(stage)
    selected = _select_questions(user_id, edu_level, data)
    if not selected:
        raise PaperEmptyError("没有可用题目，无法组卷")
    n = len(selected)
    base, rem = divmod(FULL_SCORE, n)
    title = (data.get("title") or "").strip() or f"练习卷 {timezone.localdate().isoformat()}"
    paper = Paper.objects.create(
        user_id=user_id,
        stage_id=stage.id,
        title=title[:150],
        total_score=FULL_SCORE,
        status="draft",
    )
    PaperQuestion.objects.bulk_create(
        [
            PaperQuestion(
                paper_id=paper.id,
                question_id=q.id,
                snapshot=freeze_question(q),
                score=base + (1 if idx < rem else 0),
                sort_no=idx + 1,
            )
            for idx, q in enumerate(selected)
        ]
    )
    return paper


def _normalize_answers(raw: dict) -> dict[int, str]:
    result: dict[int, str] = {}
    for k, v in (raw or {}).items():
        try:
            qid = int(k)
        except (TypeError, ValueError) as exc:
            raise ValidationError("answers 的键必须是题目 ID 整数") from exc
        result[qid] = "" if v is None else str(v)
    return result


def freeze_question(q):
    """按组卷时点留存评分依据，不能随题库修改。"""
    return {key: getattr(q, key) for key in (
        "owner_id", "course_id", "chapter", "qtype", "stem", "options", "difficulty",
        "edu_level", "status", "source", "answer", "analysis",
    )}


def paper_question(pq):
    if pq.snapshot:
        return Question(pk=pq.question_id, **pq.snapshot)
    return pq.question


def _load_paper_bundle(paper_id: int):
    pq_list = list(PaperQuestion.objects.filter(paper_id=paper_id).order_by("sort_no", "id"))
    qmap = {p.question_id: paper_question(p) for p in pq_list}
    return pq_list, qmap


def _owned_paper(user_id: int, paper_id: int) -> Paper:
    paper = Paper.objects.filter(pk=paper_id).first()
    if paper is None:
        raise NotFoundError("试卷不存在")
    if paper.user_id != user_id:
        raise DataNotOwnedError("无权访问他人试卷")
    return paper


def list_papers(user_id: int, filters: dict) -> list[dict]:
    qs = Paper.objects.filter(user_id=user_id)
    if filters.get("status"):
        qs = qs.filter(status=filters["status"])
    sid = resolve_stage_id(user_id, int(filters["stage_id"]) if filters.get("stage_id") else None)
    if sid is not None:
        qs = qs.filter(stage_id=sid)
    papers = list(qs.order_by("-created_at")[:200])
    counts: dict[int, int] = {}
    for pid in PaperQuestion.objects.filter(paper_id__in=[p.id for p in papers]).values_list("paper_id", flat=True):
        counts[pid] = counts.get(pid, 0) + 1
    return [
        {
            "id": p.id,
            "stage_id": p.stage_id,
            "title": p.title,
            "total_score": p.total_score,
            "score": p.score,
            "status": p.status,
            "question_count": counts.get(p.id, 0),
            "submitted_at": p.submitted_at.isoformat() if p.submitted_at else None,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        }
        for p in papers
    ]


def paper_detail(user_id: int, paper_id: int) -> dict:
    """取试卷：草稿不含答案，已交卷含答案解析与作答结果。"""
    paper = _owned_paper(user_id, paper_id)
    pq_list, qmap = _load_paper_bundle(paper.id)
    ar_map = {a.question_id: a for a in AnswerRecord.objects.filter(paper_id=paper.id, user_id=user_id)}
    submitted = paper.status == "submitted"
    items = []
    answered = 0
    for p in pq_list:
        q = qmap.get(p.question_id)
        if q is None:
            continue
        ar = ar_map.get(q.id)
        ua = ar.user_answer if ar is not None else None
        if ua and str(ua).strip():
            answered += 1
        item = question_to_dict(q, user_id, with_answer=submitted)
        item.update({"question_id": q.id, "score": p.score, "sort_no": p.sort_no, "user_answer": ua})
        if submitted and ar is not None:
            item["is_correct"] = ar.is_correct
            item["score_got"] = ar.score_got
            item["ai_score"] = ar.ai_score
            item["ai_feedback"] = ar.ai_feedback
        items.append(item)
    return {
        "id": paper.id,
        "title": paper.title,
        "total_score": paper.total_score,
        "score": paper.score,
        "status": paper.status,
        "submitted_at": paper.submitted_at.isoformat() if paper.submitted_at else None,
        "answered_count": answered,
        "unanswered_count": len(items) - answered,
        "questions": items,
    }


@transaction.atomic
def save_draft(user_id: int, paper_id: int, raw_answers: dict) -> dict:
    """暂存答题草稿（已交卷抛 42202；与交卷同锁 paper 行，防止交卷后继续写入草稿）。"""
    paper = Paper.objects.select_for_update().filter(pk=paper_id).first()
    if paper is None:
        raise NotFoundError("试卷不存在")
    if paper.user_id != user_id:
        raise DataNotOwnedError("无权访问他人试卷")
    check_stage_writable(Stage.objects.filter(pk=paper.stage_id).first())
    if paper.status == "submitted":
        raise PaperSubmittedError("该试卷已提交，不可修改答案")
    answers = _normalize_answers(raw_answers)
    pq_list, _ = _load_paper_bundle(paper.id)
    valid_ids = {p.question_id for p in pq_list}
    if any(qid not in valid_ids for qid in answers):
        raise ValidationError("answers 包含不属于本试卷的题目")
    now = timezone.now()
    existing = {
        a.question_id: a
        for a in AnswerRecord.objects.filter(paper_id=paper.id, user_id=user_id, question_id__in=list(answers))
    }
    to_create, to_update = [], []
    for qid, text in answers.items():
        if qid in existing:
            rec = existing[qid]
            rec.user_answer = text
            rec.answered_at = now
            to_update.append(rec)
        else:
            to_create.append(
                AnswerRecord(paper_id=paper.id, question_id=qid, user_id=user_id, user_answer=text, answered_at=now)
            )
    if to_create:
        AnswerRecord.objects.bulk_create(to_create)
    if to_update:
        AnswerRecord.objects.bulk_update(to_update, ["user_answer", "answered_at"])
    # 统计本卷全量已答（含此前已暂存、本次未重复提交的作答）
    values = AnswerRecord.objects.filter(paper_id=paper.id, user_id=user_id).values_list("user_answer", flat=True)
    answered = sum(1 for v in values if v and v.strip())
    return {
        "paper_id": paper.id,
        "answered_count": answered,
        "unanswered_count": max(0, len(pq_list) - answered),
    }


@transaction.atomic
def submit_paper(user_id: int, paper_id: int, raw_answers: dict) -> dict:
    """交卷判分（整体事务 + paper 行锁，任一步失败整体回滚）。"""
    paper = Paper.objects.select_for_update().filter(pk=paper_id).first()
    if paper is None:
        raise NotFoundError("试卷不存在")
    if paper.user_id != user_id:
        raise DataNotOwnedError("无权提交他人试卷")
    check_stage_writable(Stage.objects.filter(pk=paper.stage_id).first())
    if paper.status == "submitted":
        raise PaperSubmittedError("该试卷已提交，不可重复作答")

    pq_list, qmap = _load_paper_bundle(paper.id)
    if not pq_list:
        raise PaperEmptyError("试卷没有题目")
    valid_ids = {p.question_id for p in pq_list}
    submitted_map = _normalize_answers(raw_answers)
    if any(qid not in valid_ids for qid in submitted_map):
        raise ValidationError("answers 包含不属于本试卷的题目")

    draft_map = {
        a.question_id: a.user_answer or ""
        for a in AnswerRecord.objects.filter(paper_id=paper.id, user_id=user_id)
    }
    effective = {**draft_map, **submitted_map}
    if not any(v.strip() for v in effective.values()):
        raise PaperEmptyError("试卷未作答，请至少回答一题后再提交")

    summary = _grade_questions(user_id, paper.id, pq_list, qmap, effective)
    paper.score = summary["score"]
    paper.status = "submitted"
    paper.submitted_at = timezone.now()
    paper.save(update_fields=["score", "status", "submitted_at", "updated_at"])
    return {"paper_id": paper.id, "total_score": paper.total_score, **summary}


def _record_wrong_answer(user_id: int, question_id: int, now) -> None:
    """累加错题次数并刷新最后答错时间（F 表达式防并发覆盖）。"""
    wb, created = WrongBook.objects.get_or_create(
        user_id=user_id,
        question_id=question_id,
        defaults={"wrong_count": 1, "last_wrong_at": now},
    )
    if created:
        return
    WrongBook.objects.filter(pk=wb.pk).update(
        wrong_count=F("wrong_count") + 1,
        last_wrong_at=now,
        is_mastered=False,
        updated_at=now,
    )


def _grade_questions(user_id: int, paper_id: int, pq_list: list, qmap: dict, effective: dict) -> dict:
    """逐题判分、落作答记录与错题本，汇总分数与客观题正确率。"""
    now = timezone.now()
    score = wrong_count = obj_total = obj_correct = subjective_count = 0
    for pq in pq_list:
        q = qmap[pq.question_id]
        ua = effective.get(q.id, "")
        if q.qtype in OBJECTIVE_TYPES:
            obj_total += 1
            correct = judge_objective(q, ua)
            got = pq.score if correct else 0
            score += got
            if correct:
                obj_correct += 1
            else:
                wrong_count += 1
                _record_wrong_answer(user_id, q.id, now)
        else:
            correct, got = None, 0
            subjective_count += 1
        AnswerRecord.objects.update_or_create(
            paper_id=paper_id,
            question_id=q.id,
            defaults={
                "user_id": user_id,
                "user_answer": ua,
                "is_correct": correct,
                "score_got": got,
                "answered_at": now,
            },
        )
    return {
        "score": score,
        "correct_rate": round(obj_correct / obj_total, 4) if obj_total else 0.0,
        "wrong_count": wrong_count,
        "objective_total": obj_total,
        "objective_correct": obj_correct,
        "subjective_count": subjective_count,
    }


def wrong_book_list(user_id: int, is_mastered=None) -> list[dict]:
    qs = WrongBook.objects.filter(user_id=user_id).order_by("is_mastered", "-wrong_count", "-last_wrong_at")
    if is_mastered is not None:
        qs = qs.filter(is_mastered=is_mastered)
    rows = list(qs[:200])
    qmap = {q.id: q for q in Question.objects.filter(pk__in=[w.question_id for w in rows])}
    result = []
    for w in rows:
        q = qmap.get(w.question_id)
        if q is None:
            continue
        result.append(
            {
                "id": w.id,
                "question_id": w.question_id,
                "wrong_count": w.wrong_count,
                "last_wrong_at": w.last_wrong_at.isoformat() if w.last_wrong_at else None,
                "is_mastered": w.is_mastered,
                "question": question_to_dict(q, user_id, with_answer=True),
            }
        )
    return result


@transaction.atomic
def toggle_wrong_mastered(user_id: int, question_id: int) -> dict:
    wb = WrongBook.objects.filter(user_id=user_id, question_id=question_id).first()
    if wb is None:
        raise NotFoundError("该错题不在错题本中")
    wb.is_mastered = not wb.is_mastered
    wb.save(update_fields=["is_mastered", "updated_at"])
    return {"question_id": wb.question_id, "is_mastered": wb.is_mastered}
