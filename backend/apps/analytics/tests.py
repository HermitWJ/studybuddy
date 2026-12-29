"""统计分析、导出、健康检查与期次边界单元测试。"""
import csv
import io
from datetime import timedelta

from rest_framework.test import APIClient, APITestCase
from django.utils import timezone

from apps.common.test_utils import auth_client, make_stage, make_user
from apps.tasks.models import FocusSession, Task


class AnalyticsTests(APITestCase):
    def setUp(self):
        self.user = make_user("stats_user")
        self.client = auth_client(self.user)
        self.stage = make_stage(self.user)

    def test_看板聚合阶段隔离与零值边界(self):
        FocusSession.objects.create(
            user_id=self.user.id,
            stage_id=self.stage.id,
            start_time=timezone.now() - timedelta(minutes=40),
            duration_min=30,
            status="finished",
        )
        Task.objects.create(user_id=self.user.id, stage_id=self.stage.id, title="待办1", status=0)
        t_done = Task.objects.create(user_id=self.user.id, stage_id=self.stage.id, title="已完成1", status=0)
        self.client.patch(f"/api/v1/tasks/{t_done.id}/toggle", format="json")

        r = self.client.get("/api/v1/analytics/overview").json()["data"]
        self.assertEqual(r["stage_id"], self.stage.id)
        self.assertEqual(r["week_focus_min"], 30)
        self.assertEqual(r["today_todo"], 1)
        self.assertEqual(r["today_done"], 1)

        # 无当前阶段时返回全零结构而非报错
        self.stage.is_current = False
        self.stage.status = "archived"
        self.stage.save(update_fields=["is_current", "status"])
        r_none = self.client.get("/api/v1/analytics/overview").json()["data"]
        self.assertIsNone(r_none["stage_id"])
        self.assertEqual(r_none["week_focus_min"], 0)
        self.assertEqual(len(r_none["focus_by_day"]), 7)

    def test_导出CSV含BOM且中文不乱码及非法月份返回40001(self):
        FocusSession.objects.create(
            user_id=self.user.id,
            stage_id=self.stage.id,
            start_time=timezone.now(),
            duration_min=25,
            status="finished",
        )
        month = timezone.localdate().strftime("%Y-%m")
        resp = self.client.get(f"/api/v1/reports/export?month={month}&format=csv")
        self.assertEqual(resp.status_code, 200)
        raw = b"".join(resp.streaming_content) if hasattr(resp, "streaming_content") else resp.content
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "CSV 必须带 UTF-8 BOM")
        self.assertIn("attachment", resp.headers["Content-Disposition"])

        text = raw.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text)))
        self.assertIn("专注总时长(分钟)", rows[0])
        total_row = [r for r in rows if len(r) > 2 and r[1] == "合计"][0]
        self.assertEqual(int(total_row[3]), 25)

        for bad in ("2026-13", "2026/12", "bad"):
            rb = self.client.get(f"/api/v1/reports/export?month={bad}")
            self.assertEqual(rb.status_code, 400)
            self.assertEqual(rb.json()["code"], 40001)

    def test_新健康检查公开访问且字段正确(self):
        r = APIClient().get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["code"], 0)
        self.assertTrue(r.json()["data"]["db"])
        self.assertTrue(r.json()["data"]["media_writable"])

    def test_旧脚手架健康检查保持兼容且匿名可用(self):
        r = APIClient().get("/api/health/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")
        self.assertTrue(r.json()["database"]["connected"])
        from django.db import connection

        self.assertEqual(r.json()["database"]["engine"], connection.vendor)
        self.assertTrue(r.json()["database"]["version"])

    def test_搜索与打印接口一期未开放返回40402(self):
        for url in ("/api/v1/search", "/api/v1/reports/print"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 404)
            self.assertEqual(r.json()["code"], 40402)
            rp = self.client.post(url, {}, format="json")
            self.assertEqual(rp.status_code, 404)
            self.assertEqual(rp.json()["code"], 40402)

    def test_无阶段goal为零值对象且极端年份月份返回40001(self):
        self.stage.status = "archived"
        self.stage.is_current = False
        self.stage.save(update_fields=["status", "is_current"])
        r = self.client.get("/api/v1/analytics/overview").json()["data"]
        self.assertEqual(
            r["goal"], {"target_score": 0, "weekly_minutes": 0, "vocab_goal": 0}
        )
        for bad_month in ("0000-01", "9999-12"):
            rb = self.client.get(f"/api/v1/reports/export?month={bad_month}")
            self.assertEqual(rb.status_code, 400)
            self.assertEqual(rb.json()["code"], 40001)
