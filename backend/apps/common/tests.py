"""公共能力层单元测试：信封、状态码、分页、上传校验、权限与敏感信息保护。"""
import json
import logging
import time
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory
from rest_framework.test import APIClient, APITestCase

from apps.common.exceptions import BusinessException, ValidationError
from apps.common.handler import custom_exception_handler
from apps.common.models import SysLog
from apps.common.pagination import StandardPagination
from apps.common.validators import MAX_UPLOAD_BYTES, validate_upload
from apps.users.models import User

from .test_utils import auth_client, make_user


class CommonApiTests(APITestCase):
    def setUp(self):
        self.user = make_user("alice")
        self.client = auth_client(self.user)

    def test_信封与RequestID请求头一致(self):
        response = self.client.get("/api/v1/users/me", HTTP_X_REQUEST_ID="req-fixed-001")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["code"], 0)
        self.assertEqual(response.json()["request_id"], "req-fixed-001")
        self.assertEqual(response.headers.get("X-Request-Id"), "req-fixed-001")
        self.assertIn("timestamp", response.json())

    def test_未携带令牌返回40101(self):
        resp = APIClient().get("/api/v1/tasks")
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.json()["code"], 40101)
        self.assertNotIn("traceback", resp.json())

    def test_过期令牌返回40102(self):
        from rest_framework_simplejwt.tokens import AccessToken

        token = AccessToken.for_user(self.user)
        token["exp"] = int(time.time()) - 3600
        resp = APIClient().get("/api/v1/tasks", HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.json()["code"], 40102)

    def test_伪造签名令牌返回40102(self):
        resp = APIClient().get("/api/v1/tasks", HTTP_AUTHORIZATION="Bearer abc.def.invalid")
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.json()["code"], 40102)

    def test_未知API路由返回JSON信封40402(self):
        resp = self.client.get("/api/v1/not-exist-endpoint")
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.json()["code"], 40402)
        self.assertIn("request_id", resp.json())

    def test_方法不允许返回40501(self):
        resp = self.client.delete("/api/v1/auth/login")
        self.assertEqual(resp.status_code, 405)
        self.assertEqual(resp.json()["code"], 40501)

    def test_分页越界参数返回40002(self):
        paginator = StandardPagination()
        for bad in ({"page": "0"}, {"page": "abc"}, {"page_size": "0"}, {"page_size": "101"}):
            req = RequestFactory().get("/api/v1/tasks", bad)
            req.request_id = "test-pag"
            with self.assertRaises(BusinessException) as ctx:
                paginator.paginate_queryset(User.objects.all(), req)
            self.assertEqual(getattr(ctx.exception, "code", None), 40002)

    def test_业务异常与未捕获异常均返回统一信封且不暴露敏感信息(self):
        rid = "err-rid-999"
        req = RequestFactory().get("/api/v1/test-error")
        req.user = None
        req.request_id = rid
        ctx = {"request": req}
        with mock.patch.object(logging.getLogger("studypath"), "exception", return_value=None):
            r1 = custom_exception_handler(Exception("DB password=secret123"), ctx)
        self.assertEqual(r1.status_code, 500)
        self.assertEqual(r1.data["code"], 50002)
        self.assertEqual(r1.data["request_id"], rid)
        self.assertNotIn("secret123", json.dumps(r1.data, ensure_ascii=False))

        r2 = custom_exception_handler(ValidationError("字段格式非法"), ctx)
        self.assertEqual(r2.status_code, 400)
        self.assertEqual(r2.data["code"], 40001)

    def test_上传白名单与20MB临界边界(self):
        exact = SimpleUploadedFile("notes.PDF", b"a", content_type="application/pdf")
        exact.size = MAX_UPLOAD_BYTES
        self.assertEqual(validate_upload(exact), ".pdf")

        over = SimpleUploadedFile("notes.pdf", b"a", content_type="application/pdf")
        over.size = MAX_UPLOAD_BYTES + 1
        with self.assertRaises(Exception) as ctx:
            validate_upload(over)
        self.assertEqual(getattr(ctx.exception, "code", None), 41301)

        no_ext = SimpleUploadedFile("malware", b"x")
        with self.assertRaises(Exception) as ctx2:
            validate_upload(no_ext)
        self.assertEqual(getattr(ctx2.exception, "code", None), 41501)

    def test_文件上传超限与类型通过API返回41301和41501(self):
        with mock.patch("apps.common.validators.MAX_UPLOAD_BYTES", 1024):
            big = SimpleUploadedFile("big.pdf", b"0" * 1025)
            resp = self.client.post("/api/v1/resources", {"file": big}, format="multipart")
            self.assertEqual(resp.status_code, 413)
            self.assertEqual(resp.json()["code"], 41301)

        exe = SimpleUploadedFile("evil.exe", b"MZ")
        resp2 = self.client.post("/api/v1/resources", {"file": exe}, format="multipart")
        self.assertEqual(resp2.status_code, 415)
        self.assertEqual(resp2.json()["code"], 41501)


class ReviewRegressionCommonTests(APITestCase):
    def setUp(self):
        self.user = make_user("rev_common")
        self.client = auth_client(self.user)

    def test_超长或全空格XRequestId规范化登录审计不报错(self):
        long_rid = "r" * 200
        r = self.client.get("/api/v1/users/me", HTTP_X_REQUEST_ID=long_rid)
        self.assertEqual(r.status_code, 200)
        rid = r.json()["request_id"]
        self.assertEqual(rid, "r" * 64)
        self.assertEqual(r.headers["X-Request-Id"], rid)

        r_blank = self.client.get("/api/v1/users/me", HTTP_X_REQUEST_ID="   ")
        self.assertEqual(r_blank.status_code, 200)
        self.assertTrue(36 <= len(r_blank.json()["request_id"]) <= 64)

        login = self.client.post(
            "/api/v1/auth/login",
            {"username": "rev_common", "password": "Passw0rd!"},
            format="json",
            HTTP_X_REQUEST_ID="z" * 300,
        )
        self.assertEqual(login.status_code, 200)
        self.assertTrue(SysLog.objects.filter(action="login_success").exists())

    def test_非DEBUG模式下非API路径404返回JSON信封而非500(self):
        from django.test import override_settings

        with override_settings(DEBUG=False):
            r1 = self.client.get("/nonexistent-page")
            self.assertEqual(r1.status_code, 404)
            self.assertEqual(r1.json()["code"], 40402)
            r2 = self.client.get("/favicon.ico")
            self.assertEqual(r2.status_code, 404)
            self.assertEqual(r2.json()["code"], 40402)

    def test_上传MIME与扩展名不匹配返回41501(self):
        bad = SimpleUploadedFile("fake.pdf", b"plain text", content_type="text/plain")
        r = self.client.post("/api/v1/resources", {"file": bad}, format="multipart")
        self.assertEqual(r.status_code, 415)
        self.assertEqual(r.json()["code"], 41501)

    def test_结构化业务异常日志extra含rid与状态码(self):
        with mock.patch.object(logging.getLogger("studypath"), "warning") as m_warn:
            r = self.client.get("/api/v1/words?book_id=abc", HTTP_X_REQUEST_ID="log-extra-rid-1")
        self.assertEqual(r.json()["code"], 40001)
        extras = [kw.get("extra", {}) for _, kw in m_warn.call_args_list]
        matched = [e for e in extras if e.get("biz_code") == 40001 and e.get("rid") == "log-extra-rid-1"]
        self.assertTrue(matched, f"日志未携带结构化 rid/biz_code: {extras}")
        self.assertEqual(matched[0]["status"], 400)
