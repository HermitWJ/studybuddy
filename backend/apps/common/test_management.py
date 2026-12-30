from tempfile import TemporaryDirectory

from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from rest_framework.test import APITestCase, APIClient

from apps.common.models import SysLog
from apps.common.test_utils import auth_client, make_user
from apps.courses.models import Resource
from apps.exams.models import Question
from apps.users.models import User
from apps.vocab.models import WordBook, Word

ROOT = "/api/v1/manage/"


class ManagementTests(APITestCase):
    def setUp(self):
        self.admin = make_user("manager", role="admin")
        self.client = auth_client(self.admin)

    def snapshot(self):
        response = auth_client(self.admin).get(ROOT + "dashboard")
        self.assertEqual(response.status_code, 200)
        return response.json()["data"]

    def test_register_login_disable_and_read_again(self):
        credentials = {"username": "newstudent", "password": "Study9876!"}
        guest = APIClient()
        self.assertEqual(guest.post("/api/v1/auth/register", credentials, format="json").status_code, 201)
        user = User.objects.get(username=credentials["username"])
        self.assertTrue(user.check_password(credentials["password"]))
        self.assertEqual(guest.post("/api/v1/auth/login", credentials, format="json").status_code, 200)
        user.refresh_from_db()
        self.assertIsNotNone(user.last_login)
        student = auth_client(user)
        row = next(u for u in self.snapshot()["users"] if u["id"] == user.pk)
        self.assertNotIn("password", row)
        self.assertTrue(row["lastLogin"])
        url = ROOT + f"users/{user.pk}"
        body = dict(role="student", is_active=False, edu_level="high", version=row["version"])
        self.assertEqual(student.patch(url, body, format="json").status_code, 403)
        self.assertEqual(self.client.patch(url, body, format="json").status_code, 200)
        user.refresh_from_db()
        self.assertFalse(user.is_active)
        self.assertEqual(user.edu_level, "high")
        self.assertFalse(next(u for u in self.snapshot()["users"] if u["id"] == user.pk)["active"])
        self.assertEqual(student.get("/api/v1/users/me").status_code, 401)
        self.assertEqual(self.client.patch(url, body, format="json").status_code, 409)
        self.assertTrue(SysLog.objects.filter(target_id=user.pk, action="更新账号").exists())

    def test_dashboard_identifies_active_database(self):
        self.assertEqual(self.snapshot()["database"], connection.vendor)

    def test_permissions(self):
        self.assertEqual(APIClient().get(ROOT + "dashboard").status_code, 401)
        student = auth_client(make_user("normal"))
        self.assertEqual(student.get(ROOT + "dashboard").status_code, 403)
        self.assertEqual(student.post(ROOT + "resources/book", {}).status_code, 403)
        body = dict(role="student", is_active=True, edu_level="college", version=self.admin.updated_at.isoformat())
        self.assertEqual(self.client.patch(ROOT + f"users/{self.admin.pk}", body, format="json").status_code, 400)

    def test_resources_and_rollback(self):
        body = dict(title="学程", detail="学习", status=0, edu_level="college")
        for kind in ("book", "question"):
            response = self.client.post(ROOT + "resources/" + kind, body, format="multipart")
            self.assertEqual(response.status_code, 200)
        book = WordBook.objects.get()
        question = Question.objects.get()
        private = Resource.objects.create(owner_id=self.admin.pk, title="私有资料")
        ids = [f"book:{book.pk}", f"question:{question.pk}"]
        self.assertCountEqual([r["id"] for r in self.snapshot()["resources"]], ids)
        invalid = dict(ids=ids + [f"file:{private.pk}"], status=1)
        self.assertEqual(self.client.post(ROOT + "publish", invalid, format="json").status_code, 404)
        book.refresh_from_db()
        self.assertEqual(book.status, 0)
        self.assertFalse(SysLog.objects.filter(action="调整发布状态").exists())
        response = self.client.post(ROOT + "publish", dict(ids=ids, status=1), format="json")
        self.assertEqual(len(response.json()["data"]), 2)
        self.assertTrue(all(r["status"] == 1 for r in self.snapshot()["resources"]))
        book.refresh_from_db()
        data = dict(body, version=book.updated_at.isoformat(), words="study 学习", title="词书")
        url = ROOT + f"resources/book/{book.pk}"
        self.assertEqual(self.client.put(url, data, format="multipart").status_code, 200)
        self.assertEqual(Word.objects.get(book_id=book.pk).meaning, "学习")
        self.assertEqual(WordBook.objects.get(pk=book.pk).title, "词书")

    def test_grant_then_revoke_role_without_relogin(self):
        user = make_user("assistant1")
        client = auth_client(user)
        url = ROOT + f"users/{user.pk}"
        for role, expected in [("admin", 200), ("student", 403)]:
            body = dict(role=role, is_active=True, edu_level="college", version=user.updated_at.isoformat())
            self.assertEqual(self.client.patch(url, body, format="json").status_code, 200)
            user.refresh_from_db()
            self.assertEqual(user.role, role)
            self.assertEqual(client.get(ROOT + "dashboard").status_code, expected)

    def test_bad_word_rolls_back_book_and_audit(self):
        body = dict(title="测试", detail="", words="study 学习\ninvalid", status=0, edu_level="college")
        response = self.client.post(ROOT + "resources/book", body, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(WordBook.objects.exists())
        self.assertFalse(Word.objects.exists())
        self.assertFalse(SysLog.objects.filter(action="新增资源").exists())

    def test_upload(self):
        with TemporaryDirectory() as folder, self.settings(MEDIA_ROOT=folder):
            data = dict(title="课件", detail="分类", edu_level="college", status=1)
            data["file"] = SimpleUploadedFile("notes.txt", b"demo", content_type="text/plain")
            response = self.client.post(ROOT + "resources/file", data, format="multipart")
            self.assertEqual(response.status_code, 200)
            row = Resource.objects.get()
            self.assertIsNone(row.owner_id)
            with default_storage.open(row.file_path) as upload:
                self.assertEqual(upload.read(), b"demo")
            self.assertEqual(self.snapshot()["resources"][0]["title"], "课件")
