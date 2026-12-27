"""词书、复习队列、掌握度与生词本业务服务。"""
from datetime import timedelta

from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone

from apps.common.exceptions import DataNotOwnedError, NotFoundError, ValidationError
from apps.common.visibility import STATUS_PUBLISHED, public_or_owner_q

from .models import ReviewLog, UserWord, Word, WordBook

REVIEW_INTERVAL_DAYS = {"unknown": 1, "fuzzy": 2, "clear": 7}
MASTERY_PRIORITY = {"unknown": 0, "fuzzy": 1, "clear": 3}
UNLEARNED_PRIORITY = 2
DEFAULT_QUEUE_LIMIT = 20


def visible_books_qs(user_id: int, edu_level: str, scope: str = "all"):
    """公共词书（上架且同学段）+ 本人词书。"""
    if scope == "public":
        return WordBook.objects.filter(owner_id__isnull=True, status=STATUS_PUBLISHED, edu_level=edu_level)
    if scope == "mine":
        return WordBook.objects.filter(owner_id=user_id)
    return WordBook.objects.filter(public_or_owner_q(user_id, edu_level))


def visible_books(user_id: int, edu_level: str, scope: str = "all") -> list[dict]:
    """返回词书列表并附带单词数与可编辑标记。"""
    books = list(visible_books_qs(user_id, edu_level, scope).order_by("source", "id")[:500])
    counts: dict[int, int] = {}
    for bid in Word.objects.filter(book_id__in=[b.id for b in books]).values_list("book_id", flat=True):
        counts[bid] = counts.get(bid, 0) + 1
    return [book_to_dict(b, counts.get(b.id, 0), user_id) for b in books]


def book_to_dict(b: WordBook, word_count: int | None = None, user_id: int | None = None) -> dict:
    return {
        "id": b.id,
        "title": b.title,
        "description": b.description,
        "source": b.source,
        "edu_level": b.edu_level,
        "status": b.status,
        "public": b.owner_id is None,
        "can_edit": b.owner_id is not None and b.owner_id == user_id,
        "word_count": word_count if word_count is not None else Word.objects.filter(book_id=b.id).count(),
        "created_at": b.created_at.isoformat() if b.created_at else None,
    }


def get_visible_book(user_id: int, edu_level: str, book_id: int) -> WordBook:
    """校验词书对当前学生可见，返回实例。"""
    b = WordBook.objects.filter(pk=book_id).first()
    if b is None:
        raise NotFoundError("词书不存在")
    is_owner = b.owner_id is not None and b.owner_id == user_id
    is_public_visible = b.owner_id is None and b.status == STATUS_PUBLISHED and b.edu_level == edu_level
    if not (is_owner or is_public_visible):
        if b.owner_id is None:
            raise NotFoundError("词书不存在或已下架")
        raise DataNotOwnedError("无权访问他人的私有词书")
    return b


def create_book(user_id: int, data: dict) -> WordBook:
    return WordBook.objects.create(
        owner_id=user_id,
        created_by=user_id,
        title=data["title"],
        description=data.get("description") or "",
        source="custom",
        edu_level=data.get("edu_level") or "college",
        status=STATUS_PUBLISHED,
    )


def _get_owned_custom_book(user_id: int, book_id: int) -> WordBook:
    b = WordBook.objects.filter(pk=book_id).first()
    if b is None:
        raise NotFoundError("词书不存在")
    if b.owner_id is None or b.owner_id != user_id:
        raise DataNotOwnedError("公共词书或他人词书只读，不可修改或删除")
    return b


@transaction.atomic
def update_book(user_id: int, book_id: int, data: dict) -> WordBook:
    b = _get_owned_custom_book(user_id, book_id)
    for field in ("title", "description"):
        if field in data and data[field] is not None:
            setattr(b, field, data[field])
    b.save()
    return b


@transaction.atomic
def delete_book(user_id: int, book_id: int) -> None:
    """删除本人自建词书并清理其单词及本人学习记录；公共词书 40302。"""
    b = _get_owned_custom_book(user_id, book_id)
    w_ids = list(Word.objects.filter(book_id=b.id).values_list("id", flat=True))
    uw_ids = list(UserWord.objects.filter(word_id__in=w_ids).values_list("id", flat=True))
    ReviewLog.objects.filter(user_word_id__in=uw_ids).delete()
    UserWord.objects.filter(word_id__in=w_ids).delete()
    Word.objects.filter(book_id=b.id).delete()
    b.delete()


def word_to_dict(w: Word) -> dict:
    return {
        "id": w.id,
        "word_id": w.id,
        "book_id": w.book_id,
        "spelling": w.spelling,
        "phonetic": w.phonetic,
        "meaning": w.meaning,
        "example": w.example or "",
    }


@transaction.atomic
def add_words(user_id: int, book_id: int, raw_items: list) -> dict:
    """向自建词书添加一个或多个单词（公共词书 40302）。"""
    _get_owned_custom_book(user_id, book_id)
    if not raw_items:
        raise ValidationError("单词列表不能为空")
    if len(raw_items) > 500:
        raise ValidationError("单次最多添加 500 个单词")
    from .serializers import WordItemSerializer

    ser = WordItemSerializer(data=raw_items, many=True)
    ser.is_valid(raise_exception=True)
    created = [
        Word.objects.create(
            book_id=book_id,
            spelling=item["spelling"],
            phonetic=item.get("phonetic") or "",
            meaning=item["meaning"],
            example=item.get("example"),
        )
        for item in ser.validated_data
    ]
    return {"created": len(created), "words": [word_to_dict(w) for w in created]}


def list_book_words(user_id: int, edu_level: str, book_id: int) -> list[dict]:
    b = get_visible_book(user_id, edu_level, book_id)
    return [word_to_dict(w) for w in Word.objects.filter(book_id=b.id).order_by("id")[:500]]


def review_queue(user_id: int, edu_level: str, book_id: int, limit: int = DEFAULT_QUEUE_LIMIT) -> list[dict]:
    """复习优先级：不认识 → 模糊 → 未学 → 清晰。"""
    if limit < 1 or limit > 200:
        raise ValidationError("limit 须在 1~200 之间")
    book = get_visible_book(user_id, edu_level, book_id)
    words = list(Word.objects.filter(book_id=book.id).order_by("id")[:5000])
    learned = {uw.word_id: uw for uw in UserWord.objects.filter(user_id=user_id, word_id__in=[w.id for w in words])}
    now = timezone.now()

    def rank(w: Word) -> tuple:
        uw = learned.get(w.id)
        if uw is None:
            return (UNLEARNED_PRIORITY, 0, w.id)
        overdue = 0 if (uw.next_review_at is None or uw.next_review_at <= now) else 1
        last_ts = uw.last_review_at.timestamp() if uw.last_review_at else 0
        return (MASTERY_PRIORITY.get(uw.mastery, UNLEARNED_PRIORITY), overdue, last_ts, w.id)

    words.sort(key=rank)
    result = []
    for w in words[:limit]:
        d = word_to_dict(w)
        uw = learned.get(w.id)
        d["mastery"] = uw.mastery if uw else None
        d["review_count"] = uw.review_count if uw else 0
        result.append(d)
    return result


@transaction.atomic
def review_word(user_id: int, word_id: int, payload: dict, edu_level: str = "college") -> UserWord:
    """提交掌握度：写 user_word 并追加 review_log。"""
    mastery = payload["mastery"]
    correct = bool(payload.get("correct", False))
    mode = payload.get("mode", "card")
    if mastery not in REVIEW_INTERVAL_DAYS:
        raise ValidationError("掌握度取值须为 clear / fuzzy / unknown")
    if mode not in ("card", "spell", "game"):
        raise ValidationError("mode 取值须为 card / spell / game")
    word = Word.objects.filter(pk=word_id).first()
    if word is None:
        raise NotFoundError("单词不存在")
    get_visible_book(user_id, edu_level, word.book_id)
    # 1) 普通非锁定读查找进度行；不存在时在 savepoint 内插入，并发唯一冲突仅回滚 savepoint。
    # 不使用 SELECT FOR UPDATE 预读不存在行（避免 InnoDB 间隙锁共享后并发 INSERT 造成 1213 死锁），
    # 也不锁共享 Word 行（避免公共词书跨用户争用）。
    uw = UserWord.objects.filter(user_id=user_id, word_id=word_id).first()
    if uw is None:
        from django.db import IntegrityError

        try:
            with transaction.atomic():
                uw = UserWord.objects.create(user_id=user_id, word_id=word_id, mastery=mastery)
        except IntegrityError:
            uw = UserWord.objects.get(user_id=user_id, word_id=word_id)

    # 2) 按主键用 F() 原子自增计数（单行原子更新串行化），再重读取回最新计数值
    now = timezone.now()
    next_review_at = now + timedelta(days=REVIEW_INTERVAL_DAYS[mastery])
    UserWord.objects.filter(pk=uw.pk).update(
        mastery=mastery,
        review_count=F("review_count") + 1,
        correct_count=F("correct_count") + (1 if correct else 0),
        last_review_at=now,
        next_review_at=next_review_at,
        updated_at=now,
    )
    uw.refresh_from_db()
    ReviewLog.objects.create(
        user_word_id=uw.id,
        user_id=user_id,
        result="correct" if correct else "wrong",
        mode=mode,
    )
    return uw


def wrong_words(user_id: int, book_id: int | None = None) -> list[dict]:
    """生词本：unknown / fuzzy 单词，返回完整拼写与释义。"""
    qs = UserWord.objects.filter(user_id=user_id, mastery__in=["unknown", "fuzzy"]).order_by("mastery", "-updated_at")
    if book_id is not None:
        qs = qs.filter(word_id__in=Word.objects.filter(book_id=book_id).values_list("id", flat=True))
    uws = list(qs[:500])
    w_map = {w.id: w for w in Word.objects.filter(pk__in=[u.word_id for u in uws])}
    result = []
    for u in uws:
        w = w_map.get(u.word_id)
        if w is None:
            continue
        d = word_to_dict(w)
        d.update(
            {
                "user_word_id": u.id,
                "mastery": u.mastery,
                "review_count": u.review_count,
                "correct_count": u.correct_count,
                "next_review_at": u.next_review_at.isoformat() if u.next_review_at else None,
            }
        )
        result.append(d)
    return result


def vocab_stats(user_id: int) -> dict:
    """词汇学习概况（供个人概览使用）。"""
    total = UserWord.objects.filter(user_id=user_id).count()
    mastered = UserWord.objects.filter(user_id=user_id, mastery="clear").count()
    wrong = UserWord.objects.filter(user_id=user_id, mastery__in=["unknown", "fuzzy"]).count()
    sums = UserWord.objects.filter(user_id=user_id).aggregate(rc=Sum("review_count"), cc=Sum("correct_count"))
    rc = sums["rc"] or 0
    cc = sums["cc"] or 0
    return {"learned": total, "mastered": mastered, "wrong": wrong, "accuracy": round(cc / rc, 4) if rc else 0.0}
