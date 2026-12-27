"""AI 预留表结构验证（一期只建表、不启用接口）。"""
from django.test import TestCase

from .models import AiCallLog


class AiTableTests(TestCase):
    def test_ai_call_log表存在且字段完整(self):
        log = AiCallLog.objects.create(
            user_id=1,
            stage_id=None,
            biz_type="explain",
            status="error",
            error_code="50302",
            request_id="rid-ai-1",
        )
        self.assertIsNotNone(log.id)
        self.assertEqual(log.prompt_tokens, 0)
        self.assertEqual(log.error_code, "50302")
