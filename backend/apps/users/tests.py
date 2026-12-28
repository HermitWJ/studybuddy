"""用户与认证域单元测试。"""
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.common.models import SysLog

from .models import User, UserSetting
from apps.common.test_utils import auth_client, make_user

FAIL_LIMIT = 10


class UsersAuthTests(APITestCase):
    def test_注册成功自动创建设置且密码为bcrypt哈希(self):
        resp = self.client.post(
            "/api/v1/auth/register",
            {"username": "test01", "password": "Secret@123"},
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertEqual(body["code"], 0)
        self.assertEqual(body["data"]["user"]["role"], "student")
        self.assertIn("token", body["data"])
        self.assertIn("refresh", body["data"])

        user = User.objects.get(username="test01")
        self.assertTrue(user.password.startswith("bcrypt$"), f"密码必须经 bcrypt 哈希，实际前缀: {user.password[:12]}")
        self.assertNotIn("Secret@123", user.password)
        self.assertNotIn("password_hash", body["data"]["user"])
        self.assertTrue(UserSetting.objects.filter(user_id=user.id).exists())

    def test_重复用户名注册返回40901(self):
        make_user("dup_user")
        resp = self.client.post(
            "/api/v1/auth/register",
            {"username": "dup_user", "password": "Secret@123"},
            format="json",
        )
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["code"], 40901)

    def test_密码过短或缺字段返回40001含field_errors(self):
        r1 = self.client.post("/api/v1/auth/register", {"username": "abc", "password": "123"}, format="json")
        self.assertEqual(r1.status_code, 400)
        self.assertEqual(r1.json()["code"], 40001)
        self.assertIn("field_errors", r1.json()["data"])

        r2 = self.client.post("/api/v1/auth/register", {"username": None}, format="json")
        self.assertEqual(r2.status_code, 400)
        self.assertEqual(r2.json()["code"], 40001)

    def test_登录成功与错误密码统一文案且不暴露账号存在性(self):
        make_user("student_a", "RightPass1!")
        ok = self.client.post("/api/v1/auth/login", {"username": "student_a", "password": "RightPass1!"}, format="json")
        self.assertEqual(ok.status_code, 200)
        self.assertIn("token", ok.json()["data"])

        bad_pw = self.client.post(
            "/api/v1/auth/login", {"username": "student_a", "password": "WrongPass"}, format="json"
        )
        no_user = self.client.post(
            "/api/v1/auth/login", {"username": "ghost_user", "password": "WrongPass"}, format="json"
        )
        self.assertEqual(bad_pw.status_code, 401)
        self.assertEqual(bad_pw.json()["code"], 40103)
        self.assertEqual(bad_pw.json()["message"], no_user.json()["message"])
        self.assertNotIn("ghost_user 不存在", str(no_user.data))

    def test_禁用账号登录返回40104(self):
        make_user("disabled_u", "RightPass1!", is_active=False)
        resp = self.client.post(
            "/api/v1/auth/login", {"username": "disabled_u", "password": "RightPass1!"}, format="json"
        )
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.json()["code"], 40104)

    def test_同一IP连续10次登录失败后返回42901(self):
        make_user("brute_u", "RightPass1!")
        for i in range(FAIL_LIMIT):
            r = self.client.post("/api/v1/auth/login", {"username": "brute_u", "password": f"bad-{i}"}, format="json")
            self.assertEqual(r.json()["code"], 40103)
        blocked = self.client.post(
            "/api/v1/auth/login", {"username": "brute_u", "password": "RightPass1!"}, format="json"
        )
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(blocked.json()["code"], 42901)

    def test_刷新令牌换取新token与非法刷新令牌返回40102(self):
        u = make_user("refresh_u")
        login = self.client.post(
            "/api/v1/auth/login", {"username": "refresh_u", "password": "Passw0rd!"}, format="json"
        ).json()
        refresh_val = login["data"]["refresh"]
        r_ok = self.client.post("/api/v1/auth/refresh", {"refresh": refresh_val}, format="json")
        self.assertEqual(r_ok.status_code, 200)
        self.assertIn("token", r_ok.json()["data"])

        r_bad = self.client.post("/api/v1/auth/refresh", {"refresh": "not.a.token"}, format="json")
        self.assertEqual(r_bad.status_code, 401)
        self.assertEqual(r_bad.json()["code"], 40102)
        del u

    def test_名片与设置更新及角色字段只读(self):
        u = make_user("card_u")
        client = auth_client(u)
        resp = client.put(
            "/api/v1/users/me",
            {
                "nickname": "小明",
                "major": "软件工程",
                "role": "admin",
                "setting": {"weekly_goal_min": 800, "notify_enabled": True},
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["data"]
        self.assertEqual(data["user"]["nickname"], "小明")
        self.assertEqual(data["user"]["role"], "student", "角色不允许前端自行提权")
        self.assertEqual(data["setting"]["weekly_goal_min"], 800)
        self.assertTrue(data["setting"]["notify_enabled"])
        self.assertTrue(UserSetting.objects.filter(user_id=u.id, weekly_goal_min=800).exists())

    def test_SQL注入型用户名不会绕过登录(self):
        make_user("sql_u", "RightPass1!")
        resp = self.client.post(
            "/api/v1/auth/login",
            {"username": "' OR '1'='1", "password": "' OR 1=1--"},
            format="json",
        )
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.json()["code"], 40103)
        self.assertEqual(SysLog.objects.filter(action="login_failed").count(), 1)


class ReviewRegressionUsersTests(APITestCase):
    def test_登录后账号被禁用有效token返回40104(self):
        u = make_user("disable_later", "RightPass1!")
        login = self.client.post(
            "/api/v1/auth/login", {"username": "disable_later", "password": "RightPass1!"}, format="json"
        ).json()["data"]
        user_model = User.objects.get(pk=u.id)
        user_model.is_active = False
        user_model.save(update_fields=["is_active"])

        r_me = self.client.get(
            "/api/v1/users/me", HTTP_AUTHORIZATION=f"Bearer {login['token']}"
        )
        self.assertEqual(r_me.status_code, 401)
        self.assertEqual(r_me.json()["code"], 40104)
        r_ref = self.client.post("/api/v1/auth/refresh", {"refresh": login["refresh"]}, format="json")
        self.assertEqual(r_ref.json()["code"], 40104)

    def test_PUT_me_setting校验失败名片原子回滚(self):
        u = make_user("atomic_me", nickname="原名")
        client = auth_client(u)
        r = client.put(
            "/api/v1/users/me",
            {"nickname": "不应落库", "setting": {"weekly_goal_min": -5}},
            format="json",
        )
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["code"], 40001)
        u.refresh_from_db()
        self.assertEqual(u.nickname, "原名")

        r_bad = client.put("/api/v1/users/me", {"setting": "not-a-dict"}, format="json")
        self.assertEqual(r_bad.status_code, 400)

    def test_admin_log_user外键在全新测试库指向users表(self):
        from django.db import connection

        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT REFERENCED_TABLE_NAME FROM information_schema.KEY_COLUMN_USAGE
                WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'django_admin_log'
                  AND COLUMN_NAME = 'user_id' AND REFERENCED_TABLE_NAME IS NOT NULL
                """
            )
            refs = [row[0] for row in cursor.fetchall()]
        self.assertIn("users", refs)


class AvatarUploadTests(APITestCase):
    @classmethod
    def setUpClass(cls):
        import shutil
        import tempfile

        cls._tmp_media = tempfile.mkdtemp(prefix="sp_avatar_test_")
        cls._override = override_settings(MEDIA_ROOT=cls._tmp_media)
        cls._override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        import shutil

        super().tearDownClass()
        cls._override.disable()
        shutil.rmtree(cls._tmp_media, ignore_errors=True)

    def test_头像拒绝PDF与伪造图片接受合法PNG(self):
        from base64 import b64decode

        from django.core.files.uploadedfile import SimpleUploadedFile

        u = make_user("avatar_u")
        client = auth_client(u)
        r_pdf = client.post(
            "/api/v1/users/avatar",
            {"file": SimpleUploadedFile("avatar.pdf", b"%PDF-1.4", content_type="application/pdf")},
            format="multipart",
        )
        self.assertEqual(r_pdf.status_code, 415)
        self.assertEqual(r_pdf.json()["code"], 41501)

        fake_png = SimpleUploadedFile("fake.png", b"not a real png", content_type="image/png")
        r_fake = client.post("/api/v1/users/avatar", {"file": fake_png}, format="multipart")
        self.assertEqual(r_fake.status_code, 415)
        self.assertEqual(r_fake.json()["code"], 41501)

        png_bytes = b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        )
        ok_file = SimpleUploadedFile("ok.png", png_bytes, content_type="image/png")
        r_ok = client.post("/api/v1/users/avatar", {"file": ok_file}, format="multipart")
        self.assertEqual(r_ok.status_code, 200)
        self.assertTrue(r_ok.json()["data"]["avatar"].endswith(".png"))


class TrustedProxyThrottleTests(APITestCase):
    def test_受信代理下按真实客户端IP限流且不影响其他客户端(self):
        make_user("proxy_brute", "RightPass1!")
        for _ in range(10):
            r = self.client.post(
                "/api/v1/auth/login",
                {"username": "proxy_brute", "password": "wrong"},
                format="json",
                REMOTE_ADDR="127.0.0.1",
                HTTP_X_REAL_IP="203.0.113.55",
            )
            self.assertEqual(r.json()["code"], 40103)

        # 相同代理 IP、同一真实客户端 IP 被限流 42901
        blocked = self.client.post(
            "/api/v1/auth/login",
            {"username": "proxy_brute", "password": "RightPass1!"},
            format="json",
            REMOTE_ADDR="127.0.0.1",
            HTTP_X_REAL_IP="203.0.113.55",
        )
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(blocked.json()["code"], 42901)

        # 审计落库 IP 与限流统计 IP 一致
        self.assertEqual(SysLog.objects.filter(action="login_failed", ip="203.0.113.55").count(), 10)

        # 同一代理下另一个客户端 IP 不受影响
        other = self.client.post(
            "/api/v1/auth/login",
            {"username": "proxy_brute", "password": "RightPass1!"},
            format="json",
            REMOTE_ADDR="127.0.0.1",
            HTTP_X_REAL_IP="203.0.113.99",
        )
        self.assertEqual(other.status_code, 200)

    def test_非受信直连伪造XRealIP不生效(self):
        make_user("direct_u", "RightPass1!")
        for _ in range(3):
            self.client.post(
                "/api/v1/auth/login",
                {"username": "direct_u", "password": "bad"},
                format="json",
                REMOTE_ADDR="198.51.100.20",
                HTTP_X_REAL_IP="1.2.3.4",
            )
        self.assertEqual(SysLog.objects.filter(action="login_failed", ip="198.51.100.20").count(), 3)
        self.assertEqual(SysLog.objects.filter(action="login_failed", ip="1.2.3.4").count(), 0)


class UserAiDefaultConfigTests(APITestCase):
    def test_注册成功默认AI配置行与UserSetting同事务创建且失败整体回滚(self):
        from apps.ai.models import UserAiConfig

        resp = self.client.post(
            "/api/v1/auth/register",
            {"username": "ai_default_u", "password": "Secret@123"},
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        u = User.objects.get(username="ai_default_u")
        cfg = UserAiConfig.objects.get(user_id=u.id)
        self.assertEqual(cfg.provider, "deepseek")
        self.assertEqual(cfg.api_key_cipher, "")
        self.assertTrue(UserSetting.objects.filter(user_id=u.id).exists())

        # 重名注册冲突 → 不会给已存在用户重复建 AI 配置行
        before = UserAiConfig.objects.count()
        resp2 = self.client.post(
            "/api/v1/auth/register",
            {"username": "ai_default_u", "password": "Secret@123"},
            format="json",
        )
        self.assertEqual(resp2.json()["code"], 40901)
        self.assertEqual(UserAiConfig.objects.count(), before)
