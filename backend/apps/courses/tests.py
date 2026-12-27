"""课程、课表冲突与资料上传单元测试。"""
import shutil
import tempfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, override_settings
from rest_framework.test import APITestCase
from rest_framework.test import APIClient

from apps.common.models import SysLog
from apps.common.test_utils import auth_client, make_stage, make_user

from .models import Course, Resource, ScheduleItem

TEMP_MEDIA = tempfile.mkdtemp(prefix="sp_test_media_")


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class CourseResourceTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.user = make_user("course_user")
        self.client = auth_client(self.user)
        self.stage = make_stage(self.user)

    def _make_course(self, name="高等数学") -> Course:
        return Course.objects.create(stage_id=self.stage.id, name=name, credit=4.0)

    def test_课表时间冲突检测AC03与边界相交规则(self):
        c1 = self._make_course("高等数学")
        r1 = self.client.post(
            "/api/v1/schedules",
            {
                "course_id": c1.id,
                "weekday": 1,
                "start_time": "08:00",
                "end_time": "09:40",
                "week_start": 1,
                "week_end": 16,
            },
            format="json",
        )
        self.assertEqual(r1.status_code, 201)

        # 冲突：时段重叠 + 周次重叠
        r_conflict = self.client.post(
            "/api/v1/schedules",
            {
                "course_id": c1.id,
                "weekday": 1,
                "start_time": "08:30",
                "end_time": "10:00",
                "week_start": 1,
                "week_end": 16,
            },
            format="json",
        )
        self.assertEqual(r_conflict.status_code, 409)
        self.assertEqual(r_conflict.json()["code"], 40902)
        self.assertIn("高等数学", r_conflict.json()["message"])
        self.assertEqual(ScheduleItem.objects.count(), 1)

        # 首尾相接不重叠 → 成功
        r_edge = self.client.post(
            "/api/v1/schedules",
            {"course_id": c1.id, "weekday": 1, "start_time": "09:40", "end_time": "11:20"},
            format="json",
        )
        self.assertEqual(r_edge.status_code, 201)

        # 时段重叠但周次不相交 → 成功
        r_week = self.client.post(
            "/api/v1/schedules",
            {
                "course_id": c1.id,
                "weekday": 1,
                "start_time": "08:30",
                "end_time": "10:00",
                "week_start": 17,
                "week_end": 20,
            },
            format="json",
        )
        self.assertEqual(r_week.status_code, 201)

    def test_课表参数边界与类型校验(self):
        c = self._make_course()
        for wd in (0, 8, -1):
            r = self.client.post(
                "/api/v1/schedules",
                {"course_id": c.id, "weekday": wd, "start_time": "08:00", "end_time": "09:00"},
                format="json",
            )
            self.assertEqual(r.status_code, 400)
            self.assertEqual(r.json()["code"], 40001)

        r_rev = self.client.post(
            "/api/v1/schedules",
            {"course_id": c.id, "weekday": 2, "start_time": "10:00", "end_time": "09:00"},
            format="json",
        )
        self.assertEqual(r_rev.status_code, 400)

    def test_课程归属校验他人课程与归档课程写保护(self):
        other = make_user("course_owner_other")
        other_stage = make_stage(other, "他人学期", current=True)
        other_course = Course.objects.create(stage_id=other_stage.id, name="他人课")
        r_list = self.client.post(
            "/api/v1/schedules",
            {"course_id": other_course.id, "weekday": 3, "start_time": "08:00", "end_time": "09:00"},
            format="json",
        )
        self.assertEqual(r_list.status_code, 403)
        self.assertEqual(r_list.json()["code"], 40302)

        r_del = self.client.delete(f"/api/v1/courses/{other_course.id}")
        self.assertEqual(r_del.status_code, 403)
        r_404 = self.client.get("/api/v1/courses/999999")
        self.assertEqual(r_404.status_code, 404)

        self.stage.status = "archived"
        self.stage.save(update_fields=["status"])
        r_arch = self.client.post("/api/v1/courses", {"stage_id": self.stage.id, "name": "新课"}, format="json")
        self.assertEqual(r_arch.status_code, 422)
        self.assertEqual(r_arch.json()["code"], 42201)

    def test_资料上传安全路径重命名与删除权限(self):
        # 路径穿越文件名：扩展名合法但文件名包含 ../，存储路径必须被 UUID 重命名
        from django.core.files.uploadedfile import SimpleUploadedFile

        f = SimpleUploadedFile("../../evil.pdf", b"hello pdf", content_type="application/pdf")
        r = self.client.post("/api/v1/resources", {"file": f, "title": "测试笔记"}, format="multipart")
        self.assertEqual(r.status_code, 201)
        data = r.json()["data"]
        self.assertNotIn("..", data["file_path"])
        self.assertTrue(data["url"].startswith("/media/resources/"))
        self.assertFalse(data["public"])
        self.assertTrue((Path(TEMP_MEDIA) / data["file_path"]).exists())

        # 他人越权删除 → 40302
        other_client = auth_client(make_user("res_other"))
        r_del_other = other_client.delete(f"/api/v1/resources/{data['id']}")
        self.assertEqual(r_del_other.status_code, 403)
        self.assertEqual(r_del_other.json()["code"], 40302)

    def test_公共资料可见性上架下架与只读约束AC15(self):
        edu = self.user.edu_level
        pub_draft = Resource.objects.create(
            owner_id=None, title="公共草稿资料", file_type="pdf", file_path="public/d.pdf",
            category="四级", edu_level=edu, status=0,
        )
        pub_ok = Resource.objects.create(
            owner_id=None, title="公共上架资料", file_type="pdf", file_path="public/ok.pdf",
            category="四级", edu_level=edu, status=1,
        )
        pub_off = Resource.objects.create(
            owner_id=None, title="公共下架资料", file_type="pdf", file_path="public/off.pdf",
            category="四级", edu_level=edu, status=2,
        )
        ids = [r["id"] for r in self.client.get("/api/v1/resources?scope=public").json()["data"]]
        self.assertIn(pub_ok.id, ids)
        self.assertNotIn(pub_draft.id, ids)
        self.assertNotIn(pub_off.id, ids)

        r_patch = self.client.patch(f"/api/v1/resources/{pub_ok.id}", {"title": "改标题"}, format="json")
        self.assertEqual(r_patch.status_code, 403)
        self.assertEqual(r_patch.json()["code"], 40302)

        r_del = self.client.delete(f"/api/v1/resources/{pub_ok.id}")
        self.assertEqual(r_del.status_code, 403)
        self.assertEqual(r_del.json()["code"], 40302)
        self.assertTrue(Resource.objects.filter(id=pub_off.id).exists())

    def test_学生直接访问公开接口登录保护(self):
        r_anon = APIClient().get("/api/v1/resources")
        self.assertEqual(r_anon.status_code, 401)
        self.assertEqual(r_anon.json()["code"], 40101)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(prefix="sp_course_crud_"))
class CourseCrudCoverageTests(APITestCase):
    def setUp(self):
        self.user = make_user("crud_c_u")
        self.client = auth_client(self.user)
        self.stage = make_stage(self.user)

    def test_课程与资料更新删除全流程(self):
        rc = self.client.post(
            "/api/v1/courses",
            {"stage_id": self.stage.id, "name": "操作系统", "teacher": "张老师", "credit": 3.5},
            format="json",
        )
        self.assertEqual(rc.status_code, 201)
        cid = rc.json()["data"]["id"]
        self.assertEqual(rc.json()["data"]["credit"], 3.5)

        self.client.post(
            "/api/v1/schedules",
            {"course_id": cid, "weekday": 2, "start_time": "10:00", "end_time": "11:40"},
            format="json",
        )
        rlist = self.client.get(f"/api/v1/courses?stage_id={self.stage.id}").json()["data"]
        self.assertEqual(rlist[0]["schedule_count"], 1)
        self.assertEqual(len(self.client.get("/api/v1/schedules?weekday=2").json()["data"]), 1)

        ru = self.client.patch(f"/api/v1/courses/{cid}", {"progress": 40, "teacher": "李老师"}, format="json")
        self.assertEqual(ru.json()["data"]["progress"], 40)
        self.assertEqual(self.client.get(f"/api/v1/courses/{cid}").json()["data"]["teacher"], "李老师")

        from django.core.files.uploadedfile import SimpleUploadedFile

        rf = self.client.post(
            "/api/v1/resources", {"file": SimpleUploadedFile("c.txt", b"abc"), "course_id": cid},
            format="multipart",
        ).json()["data"]
        rupd = self.client.patch(f"/api/v1/resources/{rf['id']}", {"title": "新标题", "course_id": None}, format="json")
        self.assertEqual(rupd.json()["data"]["title"], "新标题")
        self.assertIsNone(rupd.json()["data"]["course_id"])

        # 删除课程：课表级联删除、本人资料解绑
        rd = self.client.delete(f"/api/v1/courses/{cid}")
        self.assertEqual(rd.status_code, 200)
        self.assertEqual(ScheduleItem.objects.count(), 0)
        self.assertEqual(self.client.get(f"/api/v1/courses?stage_id={self.stage.id}").json()["data"], [])
        self.assertEqual(self.client.get("/api/v1/courses").json()["data"], [])


class ReviewRegressionCoursesTests(APITestCase):
    def setUp(self):
        self.user = make_user("rev_course")
        self.client = auth_client(self.user)
        self.stage = make_stage(self.user)

    def test_非法查询与上传表单course_id返回40001(self):
        for url in (
            "/api/v1/courses?stage_id=abc",
            "/api/v1/schedules?stage_id=abc",
            "/api/v1/resources?course_id=abc",
        ):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 400, url)
            self.assertEqual(r.json()["code"], 40001)

        f = SimpleUploadedFile("note.txt", b"hello", content_type="text/plain")
        before = Resource.objects.count()
        r_up = self.client.post("/api/v1/resources", {"file": f, "course_id": "abc"}, format="multipart")
        self.assertEqual(r_up.status_code, 400)
        self.assertEqual(r_up.json()["code"], 40001)
        self.assertEqual(Resource.objects.count(), before)

    def test_归档课程下资料改元信息或删除返回42201(self):
        course = Course.objects.create(stage_id=self.stage.id, name="高数")
        f = SimpleUploadedFile("doc.txt", b"abc", content_type="text/plain")
        r = self.client.post(
            "/api/v1/resources", {"file": f, "course_id": str(course.id)}, format="multipart"
        )
        rid = r.json()["data"]["id"]

        self.stage.status = "archived"
        self.stage.save(update_fields=["status"])

        r_upd = self.client.patch(f"/api/v1/resources/{rid}", {"title": "新标题"}, format="json")
        self.assertEqual(r_upd.status_code, 422)
        self.assertEqual(r_upd.json()["code"], 42201)
        r_del = self.client.delete(f"/api/v1/resources/{rid}")
        self.assertEqual(r_del.status_code, 422)
        self.assertTrue(Resource.objects.filter(pk=rid).exists())

    def test_资料PATCH空字符串清空分类与空标题校验不被吞掉(self):
        course = Course.objects.create(stage_id=self.stage.id, name="英语")
        f = SimpleUploadedFile("doc.txt", b"abc", content_type="text/plain")
        r = self.client.post(
            "/api/v1/resources",
            {"file": f, "course_id": str(course.id), "category": "数学", "title": "原题"},
            format="multipart",
        )
        rid = r.json()["data"]["id"]

        r_clear = self.client.patch(f"/api/v1/resources/{rid}", {"category": ""}, format="json")
        self.assertEqual(r_clear.status_code, 200)
        self.assertEqual(r_clear.json()["data"]["category"], "")

        r_blank_title = self.client.patch(f"/api/v1/resources/{rid}", {"title": ""}, format="json")
        self.assertEqual(r_blank_title.status_code, 400)
        self.assertEqual(r_blank_title.json()["code"], 40001)
        obj = Resource.objects.get(pk=rid)
        self.assertEqual(obj.title, "原题")


class ResourceAdminUploadTests(APITestCase):
    def setUp(self):
        import shutil
        import tempfile

        self.tmp_media = tempfile.mkdtemp(prefix="sp_admin_res_")
        self._override = override_settings(MEDIA_ROOT=self.tmp_media)
        self._override.enable()
        self.addCleanup(shutil.rmtree, self.tmp_media, True)
        self.addCleanup(self._override.disable)

        self.admin_user = make_user("admin_res_u", role="admin")
        self.stu_user = make_user("stu_res_u")
        self.admin_client = Client()
        self.admin_client.force_login(self.admin_user)

    def test_Admin直传公共资料自动落盘填充字段并写上传审计(self):
        from django.urls import reverse

        add_url = reverse("admin:courses_resource_add")
        r_get = self.admin_client.get(add_url)
        self.assertEqual(r_get.status_code, 200)
        self.assertContains(r_get, "upload_file")

        payload = b"%PDF-1.4 admin demo"
        r_post = self.admin_client.post(
            add_url,
            {
                "upload_file": SimpleUploadedFile("guide.pdf", payload, content_type="application/pdf"),
                "title": "公共课件A",
                "file_path": "",
                "file_type": "",
                "file_size": "0",
                "category": "数学",
                "edu_level": "college",
                "status": 0,
            },
        )
        self.assertEqual(r_post.status_code, 302, f"Admin 保存失败: {getattr(r_post, 'context', None) and r_post.context['adminform'].form.errors}")
        obj = Resource.objects.get(title="公共课件A")
        self.assertIsNone(obj.owner_id)
        self.assertEqual(obj.file_type, "pdf")
        self.assertEqual(obj.file_size, len(payload))
        self.assertTrue((Path(self.tmp_media) / obj.file_path).exists())
        self.assertTrue(SysLog.objects.filter(action="content_upload", target_id=obj.id).exists())

        # 非法 MIME 在表单层报错返回 200 而非 500
        r_bad = self.admin_client.post(
            add_url,
            {
                "upload_file": SimpleUploadedFile("bad.pdf", b"x", content_type="text/plain"),
                "title": "坏资料",
                "edu_level": "college",
                "status": 0,
            },
        )
        self.assertEqual(r_bad.status_code, 200)
        self.assertFalse(Resource.objects.filter(title="坏资料").exists())

    def test_公共上下架action只处理公共数据且写审计(self):
        from django.urls import reverse

        pub = Resource.objects.create(
            owner_id=None, title="公共", file_type="txt", file_path="public/a.txt", status=0
        )
        own = Resource.objects.create(
            owner_id=self.stu_user.id, title="私有", file_type="txt", file_path="resources/b.txt", status=0
        )
        url = reverse("admin:courses_resource_changelist")
        r = self.admin_client.post(
            url,
            {"action": "publish_selected", "_selected_action": [str(pub.id), str(own.id)], "index": 0},
        )
        self.assertEqual(r.status_code, 302)
        pub.refresh_from_db()
        own.refresh_from_db()
        self.assertEqual(pub.status, 1)
        self.assertEqual(own.status, 0, "公共上下架 action 不得修改个人私有资料")
        self.assertTrue(SysLog.objects.filter(action="content_publish", target_id=pub.id).exists())
        self.assertFalse(SysLog.objects.filter(action="content_publish", target_id=own.id).exists())
