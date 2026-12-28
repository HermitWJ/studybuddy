"""自建错题本册业务服务（与自动错题池 WrongBook 独立共存，不加物理外键）。"""
from django.db import IntegrityError, transaction

from apps.common.exceptions import NotFoundError, ValidationError

from .models import Question, WrongBook, WrongCollection, WrongCollectionItem
from .services import question_to_dict, visible_questions_q

DEFAULT_PAGE_LIMIT = 500


def collection_to_dict(c: WrongCollection, question_count: int | None = None) -> dict:
    if question_count is None:
        question_count = WrongCollectionItem.objects.filter(collection_id=c.id).count()
    return {
        "id": c.id,
        "title": c.title,
        "description": c.description,
        "question_count": question_count,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


def _owned_collection(user_id: int, pk: int) -> WrongCollection:
    c = WrongCollection.objects.filter(pk=pk, user_id=user_id).first()
    if c is None:
        raise NotFoundError("错题本不存在")
    return c


def list_collections(user_id: int) -> list[dict]:
    rows = list(WrongCollection.objects.filter(user_id=user_id).order_by("id"))
    counts: dict[int, int] = {}
    for cid in WrongCollectionItem.objects.filter(user_id=user_id).values_list("collection_id", flat=True):
        counts[cid] = counts.get(cid, 0) + 1
    return [collection_to_dict(c, counts.get(c.id, 0)) for c in rows]


@transaction.atomic
def create_collection(user_id: int, data: dict) -> dict:
    title = data["title"].strip()
    if WrongCollection.objects.filter(user_id=user_id, title=title).exists():
        raise ValidationError("错题本名称已存在")
    try:
        c = WrongCollection.objects.create(
            user_id=user_id, title=title, description=data.get("description") or ""
        )
    except IntegrityError as exc:
        raise ValidationError("错题本名称已存在") from exc
    return collection_to_dict(c, 0)


@transaction.atomic
def update_collection(user_id: int, pk: int, data: dict) -> dict:
    c = _owned_collection(user_id, pk)
    if "title" in data and data["title"] is not None:
        title = data["title"].strip()
        if WrongCollection.objects.filter(user_id=user_id, title=title).exclude(pk=c.id).exists():
            raise ValidationError("错题本名称已存在")
        c.title = title
    if "description" in data and data["description"] is not None:
        c.description = data["description"]
    c.save()
    return collection_to_dict(c)


@transaction.atomic
def delete_collection(user_id: int, pk: int) -> None:
    """删除册并清理关联项；不删除题目与自动错题池记录。"""
    c = _owned_collection(user_id, pk)
    WrongCollectionItem.objects.filter(collection_id=c.id, user_id=user_id).delete()
    c.delete()


def list_collection_questions(user_id: int, collection_id: int, is_mastered: bool | None = None) -> list[dict]:
    _owned_collection(user_id, collection_id)
    items = list(
        WrongCollectionItem.objects.filter(collection_id=collection_id, user_id=user_id)
        .order_by("-id")[:DEFAULT_PAGE_LIMIT]
    )
    qids = [it.question_id for it in items]
    qmap = {q.id: q for q in Question.objects.filter(pk__in=qids)} if qids else {}
    mastered_map = {
        w.question_id: w.is_mastered
        for w in WrongBook.objects.filter(user_id=user_id, question_id__in=qids)
    }
    result = []
    for it in items:
        q = qmap.get(it.question_id)
        if q is None:
            continue
        mastered = bool(mastered_map.get(it.question_id, False))
        if is_mastered is not None and mastered != is_mastered:
            continue
        result.append({
            "id": it.id,
            "question_id": it.question_id,
            "question": question_to_dict(q, user_id),
            "is_mastered": mastered,
            "added_at": it.created_at.isoformat() if it.created_at else None,
        })
    return result


def add_items_to_collection(user_id: int, edu_level: str, collection_id: int, question_ids: list[int]) -> dict:
    """把可见题目加入册内（get_or_create 幂等防并发重复；不可见 id 跳过计入 skipped）。"""
    _owned_collection(user_id, collection_id)
    visible_ids = set(
        Question.objects.filter(visible_questions_q(user_id, edu_level), pk__in=question_ids).values_list("id", flat=True)
    )
    added = 0
    for qid in question_ids:
        if qid not in visible_ids:
            continue
        _, created = WrongCollectionItem.objects.get_or_create(
            collection_id=collection_id, user_id=user_id, question_id=qid
        )
        if created:
            added += 1
    return {"added": added, "skipped": len(question_ids) - added}


def remove_item_from_collection(user_id: int, collection_id: int, question_id: int) -> None:
    """从册内移出一道题（幂等），不动其他册与自动错题池。"""
    _owned_collection(user_id, collection_id)
    WrongCollectionItem.objects.filter(
        collection_id=collection_id, user_id=user_id, question_id=question_id
    ).delete()
