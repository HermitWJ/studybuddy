"""阶段、目标与打卡单元测试。"""
from datetime import timedelta

from django.db import IntegrityError
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.common.test_utils import auth_client, make_stage, make_user
from apps.tasks.models import FocusSession

from .models import CheckIn, Stage


class StageCheckinTests(APITestCase):
    def setUp(self):
        self.user = make_user("stage_user")
        self.client = auth_client(self.user)

    def test_首阶段自动设为当前且重复年级学期返回40903(self):
        r1 = self.client.post(
            "/api/v1/stages",
            {"grade": "大一", "semester": "上学期", "name": "大一上", "first_monday": "2026-09-07"},
            format="json",
        )
        self.assertEqual(r1.status_code, 201)
        self.assertTrue(r1.json()["data"]["is_current"])
        listing = self.client.get("/api/v1/stages")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json()["data"], [r1.json()["data"]])

        r2 = self.client.post(
            "/api/v1/stages",
            {"grade": "大一", "semester": "上学期", "name": "重名", "first_monday": "2026-09-07"},
            format="json",
        )
        self.assertEqual(r2.status_code, 409)
        self.assertEqual(r2.json()["code"], 40903)
        self.assertEqual(Stage.objects.filter(user_id=self.user.id).count(), 1)

    def test_新建阶段不能缺少有效的第一周周一(self):
        base = {"grade": "大一", "semester": "上", "name": "大一上"}
        for extra in [{}, {"first_monday": None}, {"first_monday": "2026-09-08"}, {"first_monday": "bad"}]:
            with self.subTest(extra=extra):
                r = self.client.post("/api/v1/stages", {**base, **extra}, format="json")
                self.assertEqual(r.status_code, 400)
                self.assertEqual(r.json()["code"], 40001)
        self.assertFalse(Stage.objects.filter(user_id=self.user.id).exists())

    def test_旧阶段补录和归档保护(self):
        stage = make_stage(self.user)
        url = f"/api/v1/stages/{stage.pk}/calendar"
        self.assertIsNone(self.client.get("/api/v1/stages").json()["data"][0]["first_monday"])
        self.assertEqual(self.client.put(url, {}, format="json").status_code, 400)
        for _ in range(2):
            response = self.client.put(url, {"first_monday": "2026-09-07"}, format="json")
            self.assertEqual(response.json()["data"]["first_monday"], "2026-09-07")
        self.client.post(f"/api/v1/stages/{stage.pk}/archive", {}, format="json")
        response = self.client.put(url, {"first_monday": "2026-09-14"}, format="json")
        self.assertEqual(response.status_code, 422)
        stage.refresh_from_db()
        self.assertEqual(stage.first_monday.isoformat(), "2026-09-07")

    def test_教学周起点只允许本人设置周一(self):
        r = self.client.post(
            "/api/v1/stages",
            {"grade": "大一", "semester": "上学期", "name": "大一上", "first_monday": "2026-09-07"},
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        data = r.json()["data"]
        self.assertEqual(data["first_monday"], "2026-09-07")
        self.assertIsNone(data["end_date"])
        url = f"/api/v1/stages/{data['id']}/calendar"
        for day in [None, "2026-09-08"]:
            self.assertEqual(self.client.put(url, {"first_monday": day}, format="json").status_code, 400)
        payload = {"first_monday": "2026-08-31"}
        other = auth_client(make_user("other_calendar"))
        self.assertEqual(other.put(url, payload, format="json").status_code, 403)
        self.assertEqual(self.client.put(url, payload, format="json").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/stages").json()["data"][0]["first_monday"], "2026-08-31")

    def test_阶段切换隔离任务且回切完整可见(self):
        s1 = make_stage(self.user, "大一上", "大一", "上学期")
        self.client.post("/api/v1/tasks", {"title": "高数作业"}, format="json")
        r_new = self.client.post(
            "/api/v1/stages",
            {"grade": "大二", "semester": "上学期", "name": "大二上", "first_monday": "2026-09-07"},
            format="json",
        )
        s2_id = r_new.json()["data"]["id"]
        self.client.post(f"/api/v1/stages/{s2_id}/activate", format="json")

        empty_tasks = self.client.get("/api/v1/tasks").json()["data"]
        self.assertEqual(empty_tasks, [])

        r_back = self.client.post(f"/api/v1/stages/{s1.id}/activate", format="json")
        self.assertEqual(r_back.status_code, 200)
        back_tasks = self.client.get("/api/v1/tasks").json()["data"]
        self.assertEqual(len(back_tasks), 1)
        self.assertEqual(back_tasks[0]["title"], "高数作业")

    def test_越权切换或修改他人阶段返回40302不存在返回40401(self):
        other = make_user("other_stage_user")
        other_stage = make_stage(other, "他人阶段")
        r_forbid = self.client.post(f"/api/v1/stages/{other_stage.id}/activate", format="json")
        self.assertEqual(r_forbid.status_code, 403)
        self.assertEqual(r_forbid.json()["code"], 40302)

        r_goal = self.client.put(f"/api/v1/stages/{other_stage.id}/goal", {"target_score": 90}, format="json")
        self.assertEqual(r_goal.status_code, 403)
        self.assertEqual(r_goal.json()["code"], 40302)

        r_404 = self.client.post("/api/v1/stages/999999/activate", format="json")
        self.assertEqual(r_404.status_code, 404)
        self.assertEqual(r_404.json()["code"], 40401)

    def test_目标设置与归档阶段禁止写入42201(self):
        stage = make_stage(self.user)
        r_goal = self.client.put(
            f"/api/v1/stages/{stage.id}/goal",
            {"target_score": 85, "weekly_minutes": 600, "vocab_goal": 300},
            format="json",
        )
        self.assertEqual(r_goal.status_code, 200)
        self.assertEqual(r_goal.json()["data"]["target_score"], 85)
        r_neg = self.client.put(f"/api/v1/stages/{stage.id}/goal", {"target_score": -1}, format="json")
        self.assertEqual(r_neg.status_code, 400)

        r_arch = self.client.post(f"/api/v1/stages/{stage.id}/archive", format="json")
        self.assertEqual(r_arch.status_code, 200)
        self.assertEqual(r_arch.json()["data"]["status"], "archived")

        r_locked = self.client.put(f"/api/v1/stages/{stage.id}/goal", {"target_score": 95}, format="json")
        self.assertEqual(r_locked.status_code, 422)
        self.assertEqual(r_locked.json()["code"], 42201)

    def test_打卡唯一性与幂等重复打卡40904(self):
        stage = make_stage(self.user)
        r1 = self.client.post("/api/v1/checkins", {"stage_id": stage.id}, format="json")
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r1.json()["data"]["streak"]["current"], 1)

        r2 = self.client.post("/api/v1/checkins", {"stage_id": stage.id}, format="json")
        self.assertEqual(r2.status_code, 409)
        self.assertEqual(r2.json()["code"], 40904)
        self.assertEqual(CheckIn.objects.filter(user_id=self.user.id).count(), 1)

        with self.assertRaises(IntegrityError):
            CheckIn.objects.create(user_id=self.user.id, stage_id=stage.id, checkin_date=timezone.localdate())

    def test_连续打卡天数跨天连续计算(self):
        today = timezone.localdate()
        # 构造前天、昨天、今天连续 3 天，以及 10 天前孤立的 1 天
        from apps.common.test_utils import make_stage

        stage = make_stage(self.user)
        for delta in (0, 1, 2, 10):
            CheckIn.objects.create(
                user_id=self.user.id,
                stage_id=stage.pk,
                checkin_date=today - timedelta(days=delta),
            )
        from apps.stages.services import check_in_streak

        s = check_in_streak(self.user.id)
        self.assertEqual(s["current"], 3)
        self.assertEqual(s["longest"], 3)
        self.assertEqual(s["total"], 4)


class StageExtraTests(APITestCase):
    def setUp(self):
        self.user = make_user("stage_extra_u")
        self.client = auth_client(self.user)

    def test_无阶段打卡40401与月历查询参数校验(self):
        r0 = self.client.post("/api/v1/checkins", {}, format="json")
        self.assertEqual(r0.status_code, 404)
        r_bad = self.client.get("/api/v1/checkins?month=2026-99")
        self.assertEqual(r_bad.status_code, 400)

        make_stage(self.user)
        r1 = self.client.post("/api/v1/checkins", {}, format="json")
        self.assertEqual(r1.status_code, 201)
        month = timezone.localdate().strftime("%Y-%m")
        cal = self.client.get(f"/api/v1/checkins?month={month}").json()["data"]
        self.assertTrue(cal["checked_today"])
        self.assertEqual(len(cal["dates"]), 1)
        st = Stage.objects.filter(user_id=self.user.id).first()
        self.assertEqual(self.client.get(f"/api/v1/stages/{st.id}/goal").json()["data"]["target_score"], 0)


class ReviewRegressionStagesTests(APITestCase):
    def setUp(self):
        self.user = make_user("rev_stages")
        self.client = auth_client(self.user)

    def test_归档阶段不可激活且当前阶段标记不混乱(self):
        s1 = make_stage(self.user, "大一上", "大一", "上学期")
        s2 = make_stage(self.user, "大二上", "大二", "上学期")
        r_arch = self.client.post(f"/api/v1/stages/{s1.id}/archive", format="json")
        self.assertEqual(r_arch.status_code, 200)

        r_act = self.client.post(f"/api/v1/stages/{s1.id}/activate", format="json")
        self.assertEqual(r_act.status_code, 422)
        self.assertEqual(r_act.json()["code"], 42201)
        s1.refresh_from_db()
        s2.refresh_from_db()
        self.assertFalse(s1.is_current)
        self.assertTrue(s2.is_current)

    def test_归档自动结算进行中专注并可直接在新阶段开始(self):
        from apps.tasks.models import FocusSession

        s1 = make_stage(self.user, "大一上", "大一", "上学期")
        s2 = make_stage(self.user, "大二上", "大二", "上学期", current=False)
        r_start = self.client.post("/api/v1/focus-sessions", {}, format="json")
        self.assertEqual(r_start.status_code, 201)
        fid = r_start.json()["data"]["id"]

        r_arch = self.client.post(f"/api/v1/stages/{s1.id}/archive", format="json")
        self.assertEqual(r_arch.status_code, 200)
        s = FocusSession.objects.get(pk=fid)
        self.assertEqual(s.status, "finished")
        self.assertIsNotNone(s.end_time)

        # 当前阶段自动回退到 s2，新专注立即可开始（不再死锁）
        r_new = self.client.post("/api/v1/focus-sessions", {}, format="json")
        self.assertEqual(r_new.status_code, 201)
        self.assertEqual(r_new.json()["data"]["stage_id"], s2.id)

        # paused 会话在归档时按 abandoned(0 分钟) 结算，不把整段暂停墙钟时间计入学习时长
        self.client.patch(
            f"/api/v1/focus-sessions/{r_new.json()['data']['id']}/pause", {"action": "pause"}, format="json"
        )
        self.client.post(f"/api/v1/stages/{s2.id}/archive", format="json")
        paused_settled = FocusSession.objects.get(pk=r_new.json()["data"]["id"])
        self.assertEqual(paused_settled.status, "abandoned")
        self.assertEqual(paused_settled.duration_min, 0)

    def test_打卡stage_id空字符串返回40001(self):
        r = self.client.post("/api/v1/checkins", {"stage_id": ""}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["code"], 40001)

    def test_非法学段日期范围与打卡参数返回40001(self):
        r_lvl = self.client.post(
            "/api/v1/stages", {
                "grade": "大一", "semester": "上", "name": "大一上",
                "first_monday": "2026-09-07", "edu_level": "invalid-lv",
            }, format="json"
        )
        self.assertEqual(r_lvl.status_code, 400)
        self.assertEqual(r_lvl.json()["code"], 40001)

        r_date = self.client.post(
            "/api/v1/stages",
            {
                "grade": "大一", "semester": "上", "name": "大一上", "first_monday": "2026-09-07",
                "start_date": "2026-10-01", "end_date": "2026-09-01",
            },
            format="json",
        )
        self.assertEqual(r_date.status_code, 400)

        r_ck = self.client.post("/api/v1/checkins", {"stage_id": "abc"}, format="json")
        self.assertEqual(r_ck.status_code, 400)
        self.assertEqual(r_ck.json()["code"], 40001)
        self.assertEqual(self.client.get("/api/v1/checkins?month=0000-01").status_code, 400)


class ArchiveStartConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    def test_并发归档与开始专注结束后不留归档阶段未结束专注(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        from django.db import connections
        from rest_framework.test import APIClient
        from rest_framework_simplejwt.tokens import AccessToken

        for attempt in range(3):
            u = make_user(f"arch_race_u{attempt}")
            s1 = make_stage(u, "大一上", "大一", "上学期")
            s2 = make_stage(u, "大二上", "大二", "上学期", current=False)
            token = str(AccessToken.for_user(u))
            barrier = Barrier(2, timeout=10)

            def archive_worker():
                try:
                    barrier.wait()
                    c = APIClient()
                    c.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
                    return c.post(f"/api/v1/stages/{s1.id}/archive", {}, format="json").status_code
                finally:
                    connections.close_all()

            def start_worker():
                try:
                    barrier.wait()
                    c = APIClient()
                    c.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
                    return c.post("/api/v1/focus-sessions", {}, format="json").status_code
                finally:
                    connections.close_all()

            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(archive_worker)
                f2 = pool.submit(start_worker)
                self.assertEqual(f1.result(), 200)
                self.assertEqual(f2.result(), 201)
            s1.refresh_from_db()
            self.assertEqual(s1.status, "archived")

            # 无论谁先拿锁，归档阶段都不应残留未结束专注记录
            self.assertFalse(
                FocusSession.objects.filter(stage_id=s1.id, status__in=["running", "paused"]).exists()
            )
            # 用户也不应出现卡死：可正常在当前活跃阶段开始/结束
            leftover = FocusSession.objects.filter(user_id=u.id, status__in=["running", "paused"]).first()
            if leftover is not None:
                FocusSession.objects.filter(pk=leftover.pk).update(status="abandoned")
            Stage.objects.filter(user_id=u.id).exclude(pk=s2.id).update(status="archived")
            Stage.objects.filter(pk=s2.id).update(status="active", is_current=True)
