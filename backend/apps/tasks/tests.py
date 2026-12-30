"""任务与专注计时单元测试。"""
from datetime import timedelta

from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.common.test_utils import auth_client, make_stage, make_user
from apps.stages.models import Stage

from .models import FocusSession, Task


class TaskFocusTests(APITestCase):
    def setUp(self):
        self.user = make_user("task_user")
        self.client = auth_client(self.user)
        self.stage = make_stage(self.user)

    def test_任务CRUD打勾与状态筛选(self):
        r = self.client.post(
            "/api/v1/tasks",
            {"title": "复习高数", "priority": "high", "description": "第三章"},
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        tid = r.json()["data"]["id"]

        rt = self.client.patch(f"/api/v1/tasks/{tid}/toggle", format="json")
        self.assertEqual(rt.json()["data"]["status"], 1)
        self.assertIsNotNone(rt.json()["data"]["completed_at"])

        done_list = self.client.get("/api/v1/tasks?status=1").json()["data"]
        todo_list = self.client.get("/api/v1/tasks?status=0").json()["data"]
        self.assertEqual(len(done_list), 1)
        self.assertEqual(len(todo_list), 0)

        ru = self.client.patch(f"/api/v1/tasks/{tid}", {"title": "复习高数第二章", "priority": "low"}, format="json")
        self.assertEqual(ru.json()["data"]["title"], "复习高数第二章")

        rd = self.client.delete(f"/api/v1/tasks/{tid}")
        self.assertEqual(rd.status_code, 200)
        self.assertEqual(Task.objects.count(), 0)

    def test_空标题与非法优先级返回40001(self):
        for body in ({"title": "   "}, {"title": "a", "priority": "urgent"}, {}):
            r = self.client.post("/api/v1/tasks", body, format="json")
            self.assertEqual(r.status_code, 400)
            self.assertEqual(r.json()["code"], 40001)

    def test_越权访问他人任务返回40302(self):
        other = make_user("task_victim")
        other_task = Task.objects.create(user_id=other.id, stage_id=make_stage(other).pk, title="他人任务")
        for method in ("patch", "delete"):
            resp = getattr(self.client, method)(f"/api/v1/tasks/{other_task.id}", {}, format="json")
            self.assertEqual(resp.status_code, 403)
            self.assertEqual(resp.json()["code"], 40302)
        rt = self.client.patch(f"/api/v1/tasks/{other_task.id}/toggle", format="json")
        self.assertEqual(rt.json()["code"], 40302)

    def test_XSS脚本字符串作为纯文本JSON返回(self):
        payload = '<script>alert("xss")</script>'
        r = self.client.post("/api/v1/tasks", {"title": payload}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertIn("application/json", r.headers["Content-Type"])
        self.assertEqual(r.json()["data"]["title"], payload)

    def test_专注计时扣暂停有效时长与放弃及串行重复开始互斥(self):
        r1 = self.client.post("/api/v1/focus-sessions", {}, format="json")
        self.assertEqual(r1.status_code, 201)
        sid = r1.json()["data"]["id"]

        # 有未结束专注时再次开始 → 40001
        r_dup = self.client.post("/api/v1/focus-sessions", {}, format="json")
        self.assertEqual(r_dup.status_code, 400)
        self.assertEqual(r_dup.json()["code"], 40001)

        # 注入开始时间为 30 分钟前，暂停 5 分钟，上报有效时长 25
        FocusSession.objects.filter(pk=sid).update(
            start_time=timezone.now() - timedelta(minutes=30)
        )
        rp = self.client.patch(f"/api/v1/focus-sessions/{sid}/pause", {"action": "pause"}, format="json")
        self.assertEqual(rp.json()["data"]["status"], "paused")
        self.client.patch(f"/api/v1/focus-sessions/{sid}/pause", {"action": "resume"}, format="json")

        rf = self.client.patch(
            f"/api/v1/focus-sessions/{sid}/finish", {"duration_min": 25, "paused_min": 5}, format="json"
        )
        self.assertEqual(rf.status_code, 200)
        self.assertEqual(rf.json()["data"]["status"], "finished")
        self.assertEqual(rf.json()["data"]["duration_min"], 25)

        # 重复结束已结束的专注 → 40001
        rf_again = self.client.patch(f"/api/v1/focus-sessions/{sid}/finish", {}, format="json")
        self.assertEqual(rf_again.status_code, 400)

        # 放弃的一段不计入 finished 历史
        s_ab = FocusSession.objects.create(
            user_id=self.user.id,
            stage_id=self.stage.id,
            start_time=timezone.now(),
            status="running",
        )
        self.client.patch(f"/api/v1/focus-sessions/{s_ab.id}/finish", {"abandon": True}, format="json")
        hist = self.client.get("/api/v1/focus-sessions/history").json()["data"]
        self.assertEqual(len(hist), 1)
        self.assertEqual(hist[0]["duration_min"], 25)


class TaskExtraCoverageTests(APITestCase):
    def setUp(self):
        self.user = make_user("task_extra_u")
        self.client = auth_client(self.user)
        self.stage = make_stage(self.user)

    def test_专注历史日期过滤与非法日期及暂停状态异常分支(self):
        from apps.tasks.models import FocusSession
        from django.utils import timezone as tz

        FocusSession.objects.create(
            user_id=self.user.id, stage_id=self.stage.id,
            start_time=tz.now(), duration_min=20, status="finished",
        )
        today_s = tz.localdate().isoformat()
        r1 = self.client.get(f"/api/v1/focus-sessions/history?date={today_s}")
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(len(r1.json()["data"]), 1)

        r2 = self.client.get("/api/v1/focus-sessions/history?date=2026-13-40")
        self.assertEqual(r2.status_code, 400)
        self.assertEqual(r2.json()["code"], 40001)

        rg = self.client.get("/api/v1/focus-sessions")
        self.assertEqual(rg.status_code, 200)

        # 未运行记录执行 pause -> 400
        s = FocusSession.objects.create(
            user_id=self.user.id, stage_id=self.stage.id, start_time=tz.now(), status="paused"
        )
        rp = self.client.patch(f"/api/v1/focus-sessions/{s.id}/pause", {"action": "pause"}, format="json")
        self.assertEqual(rp.status_code, 400)
        rb = self.client.patch(f"/api/v1/focus-sessions/{s.id}/pause", {"action": "bad"}, format="json")
        self.assertEqual(rb.status_code, 400)

    def test_任务关联课程归属与归档阶段禁止打勾删除(self):
        from apps.courses.models import Course

        other = make_user("other_course_o")
        other_stage = make_stage(other, "他人阶段", current=True)
        other_course = Course.objects.create(stage_id=other_stage.id, name="别人课")
        r_forbid = self.client.post(
            "/api/v1/tasks", {"title": "关联他人课程", "course_id": other_course.id}, format="json"
        )
        self.assertEqual(r_forbid.status_code, 403)
        self.assertEqual(r_forbid.json()["code"], 40302)

        t = self.client.post("/api/v1/tasks", {"title": "归档测试任务"}, format="json").json()["data"]["id"]
        self.stage.status = "archived"
        self.stage.save(update_fields=["status"])
        # 归档后当前活跃阶段为空，打勾仍按任务原阶段归档拦截
        rt = self.client.patch(f"/api/v1/tasks/{t}/toggle", format="json")
        self.assertEqual(rt.status_code, 422)
        self.assertEqual(rt.json()["code"], 42201)


class ReviewRegressionTasksTests(APITestCase):
    def setUp(self):
        self.user = make_user("rev_tasks")
        self.client = auth_client(self.user)
        self.stage = make_stage(self.user)

    def test_非法查询与表单参数返回40001而非500(self):
        for url in (
            "/api/v1/tasks?status=abc",
            "/api/v1/tasks?stage_id=abc",
            "/api/v1/tasks?course_id=abc",
            "/api/v1/tasks?due_date=not-a-date",
            "/api/v1/focus-sessions?status=bad",
            "/api/v1/focus-sessions?date=bad-date",
        ):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 400, f"{url} 应返回 400，实际 {r.status_code}")
            self.assertEqual(r.json()["code"], 40001)

        r_start = self.client.post("/api/v1/focus-sessions", {"task_id": "abc"}, format="json")
        self.assertEqual(r_start.status_code, 400)
        self.assertEqual(r_start.json()["code"], 40001)

        # "false" 字符串不能被 bool() 误判为 True
        s = self.client.post("/api/v1/focus-sessions", {}, format="json").json()["data"]
        rf = self.client.patch(
            f"/api/v1/focus-sessions/{s['id']}/finish", {"abandon": "false", "duration_min": True}, format="json"
        )
        self.assertEqual(rf.status_code, 400)
        rf2 = self.client.patch(f"/api/v1/focus-sessions/{s['id']}/finish", {"abandon": "false"}, format="json")
        self.assertEqual(rf2.status_code, 200)
        self.assertEqual(rf2.json()["data"]["status"], "finished")


class FocusConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    def test_多线程并发开始专注仅一条成功(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        from django.db import connections
        from rest_framework.test import APIClient
        from rest_framework_simplejwt.tokens import AccessToken

        u = make_user("conc_focus_user")
        stage = make_stage(u)
        token = str(AccessToken.for_user(u))
        barrier = Barrier(2, timeout=10)

        def worker():
            try:
                barrier.wait()
                c = APIClient()
                c.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
                r = c.post("/api/v1/focus-sessions", {}, format="json")
                return r.status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(pool.map(lambda _: worker(), range(2)))

        self.assertEqual(codes, [201, 400], f"并发开始专注返回码不符合预期: {codes}")
        self.assertEqual(
            FocusSession.objects.filter(user_id=u.id, status__in=["running", "paused"]).count(), 1
        )
        self.assertTrue(Stage.objects.filter(pk=stage.id).exists())
