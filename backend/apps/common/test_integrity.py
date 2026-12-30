"""数据库业务规则与双连接回归。并发测试须使用独立测试库。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.db import IntegrityError, connection, connections, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from apps.ai.exceptions import AiQuotaExceededError
from apps.ai.models import AiCallLog, UserAiConfig
from apps.ai.quota import reserve
from apps.courses import services as courses
from apps.courses.models import Course, Resource, ResourceNote
from apps.exams import services as exams
from apps.exams.models import AnswerRecord, Question, WrongBook, WrongCollection, WrongCollectionItem
from apps.stages.models import Stage
from apps.tasks import services as tasks
from apps.tasks.models import FocusSession, Task
from .exceptions import PaperSubmittedError, ValidationError, VersionConflictError
from .lab import MODES, run_experiment
from .models import LabSample
from .test_utils import auth_client, make_stage, make_user


class IntegrityTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.stage = make_stage(self.user)
        self.course = Course.objects.create(stage=self.stage, name="数据库")
        self.task = Task.objects.create(user=self.user, stage=self.stage, title="初稿", course=self.course)

    def test_constraints(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Course.objects.filter(pk=self.course.pk).update(progress=101)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Stage.objects.create(user=self.user, grade="x", semester="y", is_current=True)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Course.objects.create(name="孤儿", stage_id=999999999)
            connection.check_constraints()

    def test_stage_isolation(self):
        other = make_stage(self.user, grade="大二", current=False)
        course = Course.objects.create(stage=other, name="其他")
        with self.assertRaises(ValidationError):
            tasks.update_task(self.user.id, self.task.pk, {"course_id": course.id})
        if connection.vendor == "mysql":
            with self.assertRaises(IntegrityError), transaction.atomic():
                Task.objects.filter(pk=self.task.pk).update(course=course)

    def test_current_version_and_legacy(self):
        client = auth_client(self.user)
        url = f"/api/v1/tasks/{self.task.pk}"
        first = client.patch(url, {"version": 1, "title": "修订"}, format="json")
        self.assertEqual(first.json()["data"]["version"], 2)
        stale = client.patch(url, {"version": 1, "title": "迟到"}, format="json")
        self.assertEqual((stale.status_code, stale.json()["code"]), (409, 40905))
        self.assertEqual(stale.json()["data"]["current"]["title"], "修订")
        self.assertEqual(client.delete(url + "?version=1").status_code, 409)
        self.assertEqual(client.patch(url + "/toggle", {"version": 1}, format="json").status_code, 409)
        self.assertEqual(client.patch(url, {"title": "兼容"}, format="json").json()["data"]["version"], 3)

    def test_cascade_detach_and_history(self):
        focus = tasks.start_focus(self.user.pk, self.task.pk)
        resource = Resource.objects.create(owner=self.user, course=self.course, title="讲义")
        note = ResourceNote.objects.create(user=self.user, resource=resource)
        courses.delete_course(self.user.pk, self.course.pk)
        self.task.refresh_from_db()
        self.assertEqual((self.task.course_id, self.task.version), (None, 2))
        courses.delete_resource(self.user.pk, resource.pk)
        self.assertFalse(ResourceNote.objects.filter(pk=note.pk).exists())
        tasks.delete_task(self.user.pk, self.task.pk)
        self.assertIsNone(FocusSession.objects.get(pk=focus.pk).task_id)

    def test_exact_weeks(self):
        data = dict(course_id=self.course.pk, weekday=1, start_time="08:00", end_time="09:00")
        courses.add_schedule(self.user.pk, dict(data, weeks="1,3,5", week_start=1, week_end=5))
        other = courses.add_schedule(self.user.pk, dict(data, week_start=2, week_end=2))
        self.assertEqual(other.week_start, 2)

    def test_collection_prevents_orphans(self):
        q = Question.objects.create(owner=self.user, status=1, qtype="single", stem="甲", answer="A")
        book = WrongCollection.objects.create(user=self.user, title="复习")
        WrongCollectionItem.objects.create(collection=book, question=q, user=self.user)
        self.assertTrue(exams.delete_question(self.user.pk, q.pk)["hidden"])
        self.assertTrue(Question.objects.filter(pk=q.pk, status=2).exists())

    def test_freeze_on_composition(self):
        q = Question.objects.create(owner=self.user, status=1, qtype="single", stem="旧", answer="A")
        paper = exams.compose_paper(self.user.pk, "college", {"question_ids": [q.id]})
        Question.objects.filter(pk=q.pk).update(answer="B", stem="新")
        self.assertNotIn("answer", exams.paper_detail(self.user.pk, paper.pk)["questions"][0])
        exams.submit_paper(self.user.pk, paper.pk, {q.pk: "A"})
        detail = exams.paper_detail(self.user.pk, paper.pk)
        question = detail["questions"][0]
        self.assertEqual((question["stem"], question["answer"], detail["score"]), ("旧", "A", 100))

    def test_admin_cannot_mutate_personal_history(self):
        from django.contrib import admin
        from apps.exams.models import PaperQuestion

        for model in (Task, Course, Stage, PaperQuestion, AnswerRecord):
            registered = admin.site._registry[model]
            self.assertFalse(registered.has_add_permission(None))
            self.assertFalse(registered.has_change_permission(None))
            self.assertFalse(registered.has_delete_permission(None))

    def test_stale_admin_batch_rolls_back(self):
        from datetime import timedelta

        user = make_user("manager_batch", role="admin")
        client = auth_client(user)
        objects = [Question.objects.create(qtype="essay", stem=str(i), answer="ok") for i in range(2)]
        ids = [f"question:{q.id}" for q in objects]
        versions = {key: q.updated_at.isoformat() for key, q in zip(ids, objects)}
        versions[sorted(ids)[-1]] = (objects[-1].updated_at - timedelta(days=1)).isoformat()
        result = client.post("/api/v1/manage/publish", dict(ids=ids, versions=versions, status=1), format="json")
        self.assertEqual(result.json()["code"], 40905)
        self.assertFalse(Question.objects.filter(status=1).exists())

    def test_lab_is_admin_only_and_closed_input(self):
        url = "/api/v1/manage/lab"
        self.assertIn(APIClient().post(url, {}).status_code, (401, 403))
        self.assertEqual(auth_client(self.user).post(url, {"kind": "schema"}).status_code, 403)
        client = auth_client(make_user("lab_admin", role="admin"))
        for params in [{"kind": None}, {"kind": []}, {"kind": "schema", "sql": "anything"}, {"kind": "unknown"}]:
            self.assertEqual(client.post(url, params, format="json").status_code, 400)
        if connection.vendor == "mysql":
            data = client.post(url, {"kind": "schema"}, format="json").json()["data"]
            self.assertGreaterEqual(data["tables"]["task"]["FOREIGN KEY"], 5)
        elif connection.vendor == "sqlite":
            response = client.post(url, {"kind": "schema"}, format="json")
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["code"], 50301)
            self.assertIn("SQLite", response.json()["message"])


@skipUnless(connection.vendor == "mysql", "双会话与 InnoDB 锁需要 MySQL")
class MySQLTests(TransactionTestCase):
    def setUp(self):
        self.u = make_user()
        self.stage = make_stage(self.u)

    def race(self, operation, conflict):
        barrier = Barrier(2, timeout=10)

        def worker():
            try:
                barrier.wait()
                operation()
                return "ok"
            except conflict:
                return "conflict"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(worker) for _ in range(2)]
            self.assertCountEqual([f.result(timeout=15) for f in futures], ["ok", "conflict"])

    def test_task_double_save(self):
        task = Task.objects.create(user=self.u, stage=self.stage, title="原")
        self.race(lambda: tasks.update_task(self.u.pk, task.pk, {"version": 1, "title": "新"}), VersionConflictError)
        self.assertEqual(Task.objects.get(pk=task.pk).version, 2)

    def test_double_submit(self):
        q = Question.objects.create(owner=self.u, status=1, qtype="single", stem="甲", answer="A")
        paper = exams.compose_paper(self.u.pk, "college", {"question_ids": [q.id]})
        self.race(lambda: exams.submit_paper(self.u.pk, paper.pk, {q.id: "B"}), PaperSubmittedError)
        self.assertEqual(AnswerRecord.objects.filter(paper=paper).count(), 1)
        self.assertEqual(WrongBook.objects.get(question=q).wrong_count, 1)

    @override_settings(AI_DAILY_QUOTA=1)
    def test_last_ai_slot(self):
        config = UserAiConfig(user=self.u)
        self.race(lambda: reserve(self.u.id, self.stage.id, config, "qa", "test"), AiQuotaExceededError)
        self.assertCountEqual(AiCallLog.objects.values_list("status", flat=True), ["pending", "limited"])

    def test_live_comparisons(self):
        for mode in MODES:
            a, b = run_experiment(mode)["variants"]
            self.assertEqual([a["safe"], b["safe"]], [False, True])
            self.assertNotEqual(*a["sessions"])
        self.assertEqual(len(run_experiment("index")["cases"]), 4)
        self.assertTrue(run_experiment("recovery")["verified"])
        self.assertFalse(LabSample.objects.exists())
