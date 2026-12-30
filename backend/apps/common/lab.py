"""固定实验计划。使用独立 MySQL 会话，永远不执行客户端 SQL。"""
from contextlib import contextmanager
from datetime import timedelta
from statistics import median
from time import perf_counter_ns
from uuid import uuid4

from django.db import connection
from django.utils import timezone

from .exceptions import ServiceError, ValidationError
from .models import LabSample

MODES = {
    "lost": ("READ COMMITTED", "READ COMMITTED"),
    "dirty": ("READ UNCOMMITTED", "READ COMMITTED"),
    "repeat": ("READ COMMITTED", "REPEATABLE READ"),
    "phantom": ("READ COMMITTED", "REPEATABLE READ"),
}
SIZE = 4096
READ = "SELECT answer, version FROM lab_sample WHERE run=%s AND seq=1"
CHANGE = "UPDATE lab_sample SET answer=%s, version=version+1 WHERE run=%s AND seq=1"


@contextmanager
def session(level):
    db = connection.copy()
    try:
        db.ensure_connection()
        with db.cursor() as cur:
            cur.execute("SET SESSION innodb_lock_wait_timeout=3")
            cur.execute("SET SESSION TRANSACTION ISOLATION LEVEL " + level)
            cur.execute("SELECT CONNECTION_ID()")
            sid = cur.fetchone()[0]
            db.set_autocommit(False)
            yield db, cur, sid
    finally:
        db.close()


def read(cur, run):
    cur.execute(READ, [run])
    return cur.fetchone()


def _lost(a, b, run, fixed):
    first = read(a[1], run)
    second = read(b[1], run)
    a[1].execute(CHANGE, ["B", run])
    a[0].commit()
    sql = CHANGE + (" AND version=%s" if fixed else "")
    b[1].execute(sql, ["C", run, second[1]] if fixed else ["C", run])
    changed = b[1].rowcount
    b[0].commit()
    result, version = read(a[1], run)
    return [
        ["甲", f"读取 {first[0]}，版本 {first[1]}"], ["乙", f"读取 {second[0]}，版本 {second[1]}"],
        ["甲", "写入 B 并提交"], ["乙", f"尝试写入 C，影响 {changed} 行"],
        ["甲", f"最终值 {result}，版本 {version}"],
    ], result == "B"


def _dirty(a, b, run):
    a[1].execute(CHANGE, ["B", run])
    seen = read(b[1], run)[0]
    a[0].rollback()
    final = read(b[1], run)[0]
    return [
        ["甲", "写入 B，未提交"], ["乙", f"读到 {seen}"], ["甲", "回滚"],
        ["乙", f"再次读到 {final}"],
    ], seen == final


def _twice(a, b, run, phantom):
    def observe():
        if phantom:
            b[1].execute("SELECT COUNT(*) FROM lab_sample WHERE run=%s", [run])
            return b[1].fetchone()[0]
        return read(b[1], run)[0]

    first = observe()
    if phantom:
        a[1].execute(
            "INSERT INTO lab_sample (run,seq,bucket,answer,version,created_at) VALUES (%s,2,0,'A',1,UTC_TIMESTAMP())",
            [run],
        )
    else:
        a[1].execute(CHANGE, ["B", run])
    a[0].commit()
    second = observe()
    action = "插入一条新记录" if phantom else "更新为 B"
    return [
        ["乙", f"第一次普通查询 → {first}"], ["甲", action + "并提交"],
        ["乙", f"同一事务再次查询 → {second}"],
    ], first == second


def _compare(kind, run):
    variants = []
    for fixed, isolation in enumerate(MODES[kind]):
        LabSample.objects.filter(run=run).delete()
        LabSample.objects.create(run=run, seq=1)
        with session("READ COMMITTED") as a, session(isolation) as b:
            if kind == "lost":
                steps, safe = _lost(a, b, run, fixed)
            elif kind == "dirty":
                steps, safe = _dirty(a, b, run)
            else:
                steps, safe = _twice(a, b, run, kind == "phantom")
            label = ("校验版本" if fixed else "直接覆盖") if kind == "lost" else isolation
            variants.append(dict(label=label, sessions=[a[2], b[2]], steps=steps, safe=safe))
    return {"variants": variants}


def _measure(cur, sql, run):
    cur.execute("EXPLAIN " + sql, [run])
    plan = dict(zip([col[0] for col in cur.description], cur.fetchone()))
    timings = []
    for _ in range(5):
        start = perf_counter_ns()
        cur.execute(sql, [run])
        rows = cur.fetchall()
        timings.append((perf_counter_ns() - start) / 1e6)
    return dict(key=plan["key"] or "全表扫描", access=plan["type"], estimate=plan["rows"],
                ms=round(median(timings), 3)), rows


def _index(run):
    LabSample.objects.bulk_create(
        [LabSample(run=run, seq=i, bucket=i % 64) for i in range(SIZE)], batch_size=512
    )
    cases = [
        ("按编号查找", "seq=3801", "uk_sample_run_seq"),
        ("按组计数", "bucket=7", "idx_sample_range"),
        ("组内范围", "bucket=7 AND seq BETWEEN 100 AND 1200", "idx_sample_range"),
        ("最近五项", "bucket=7 ORDER BY seq DESC LIMIT 5", "idx_sample_range"),
    ]
    results = []
    with connection.cursor() as cur:
        for title, condition, key in cases:
            cols = "COUNT(*)" if title == "按组计数" else "seq, answer"
            template = f"SELECT {cols} FROM lab_sample {{hint}} WHERE run=%s AND {condition}"
            before, left = _measure(cur, template.format(hint="IGNORE INDEX (uk_sample_run_seq, idx_sample_range)"), run)
            after, right = _measure(cur, template.format(hint=f"FORCE INDEX ({key})"), run)
            if sorted(left) != sorted(right):
                raise ServiceError("两组结果不一致，已停止比较")
            results.append(dict(title=title, before=before, after=after))
    return {"cases": results, "size": SIZE}


def _recovery(run):
    LabSample.objects.create(run=run, seq=1)
    with session("READ COMMITTED") as (db, cur, sid):
        snapshot, version = read(cur, run)
        cur.execute(CHANGE, ["B", run])
        before = read(cur, run)[0]
        db.rollback()
        rolled = read(cur, run)[0]
        cur.execute(CHANGE, ["C", run])
        db.commit()
        committed = read(cur, run)[0]
        cur.execute(CHANGE, [snapshot, run])
        db.commit()
        final, revision = read(cur, run)
    return dict(steps=[["读取样本快照", snapshot], ["事务内修改", before], ["ROLLBACK", rolled],
                       ["修改后 COMMIT", committed], ["按快照补偿写入", final]],
                session=sid, verified=final == rolled == snapshot and revision > version)


def _schema():
    with connection.cursor() as cur:
        cur.execute("""
            SELECT table_name, constraint_type, COUNT(*) FROM information_schema.table_constraints
            WHERE table_schema=DATABASE() GROUP BY table_name, constraint_type ORDER BY table_name
        """)
        tables = {}
        for name, kind, count in cur.fetchall():
            tables.setdefault(name, {})[kind] = count
        cur.execute("SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema=DATABASE() AND table_type='VIEW' ORDER BY table_name")
        views = [r[0] for r in cur.fetchall()]
        cur.execute("SELECT VERSION(), @@transaction_isolation")
        version, isolation = cur.fetchone()
    return dict(tables=tables, views=views, version=version, isolation=isolation)


def run_experiment(kind):
    if not isinstance(kind, str) or kind not in (*MODES, "index", "recovery", "schema"):
        raise ValidationError("无此实验")
    if connection.vendor != "mysql":
        raise ServiceError("实测功能需要连接 MySQL，当前为 SQLite 预览", http_status=503, code=50301)
    if kind == "schema":
        return _schema()
    run = uuid4().hex
    LabSample.objects.filter(created_at__lt=timezone.now() - timedelta(days=1)).delete()
    try:
        if kind == "index":
            return _index(run)
        if kind == "recovery":
            return _recovery(run)
        return _compare(kind, run)
    finally:
        LabSample.objects.filter(run=run).delete()
