"""第二批 AI 单测：课件多轮答疑（resource_id）与 AI 生成题库草稿（Mock 上游，不联网、不落草稿库）。"""
import json
from unittest import mock

from django.test import override_settings
from rest_framework.test import APITestCase

from apps.common.test_utils import auth_client, make_stage, make_user
from apps.courses.models import Course, Resource, ScheduleItem
from apps.exams.models import Question

from . import crypto
from .exceptions import AiTimeoutError, AiUpstreamError
from .models import AiCallLog, UserAiConfig

TEST_KEY = "sk-" + "b" * 32


def _draft_item(qtype="single", **over):
    d = {
        "qtype": qtype, "chapter": "第1章",
        "stem": "以下哪个是数据结构中的先进后出结构？", "options": {"A": "栈", "B": "队列"},
        "answer": "A", "analysis": "栈后进先出", "difficulty": "easy",
    }
    d.update(over)
    return d


def _save_test_ai_key(user_id: int) -> None:
    UserAiConfig.objects.update_or_create(
        user_id=user_id,
        defaults={
            "provider": "deepseek", "model": "deepseek-chat",
            "api_key_cipher": crypto.encrypt_api_key(TEST_KEY),
            "key_mask": crypto.mask_api_key(TEST_KEY),
            "is_enabled": True, "verify_status": "unknown",
        },
    )


@override_settings(AI_ENABLED=True, AI_DAILY_QUOTA=30)
class AiResourceQaTests(APITestCase):
    def setUp(self):
        self.user = make_user("ai_rqa_u1")
        self.other = make_user("ai_rqa_u2")
        self.client = auth_client(self.user)
        self.other_client = auth_client(self.other)
        self._save_key()

    def _save_key(self):
        return _save_test_ai_key(self.user.id)

    def _resource(self, owner_id=None, status=1) -> Resource:
        return Resource.objects.create(
            owner_id=owner_id if owner_id is not None else self.user.id,
            title="操作系统课件", file_type="pdf", file_path="resources/qa_r.pdf",
            status=status, edu_level="college",
        )

    def test_课件答疑参数二选一与非法组合校验(self):
        r = self._resource()
        msgs = [{"role": "user", "content": "这一页讲了什么？"}]
        # 两者都不传 / 两者都传均 40001
        r_none = self.client.post("/api/v1/ai/qa", {"messages": msgs}, format="json")
        self.assertEqual((r_none.status_code, r_none.json()["code"]), (400, 40001))
        r_both = self.client.post(
            "/api/v1/ai/qa", {"resource_id": r.id, "question_id": 1, "messages": msgs}, format="json"
        )
        self.assertEqual((r_both.status_code, r_both.json()["code"]), (400, 40001))
        # 空对话 / 首条非 user / 末条非 user / 相邻同角色仍按原契约拒绝
        for bad_msgs in (
            [],
            [{"role": "assistant", "content": "hi"}, {"role": "user", "content": "q"}],
            [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}],
            [{"role": "user", "content": "q1"}, {"role": "user", "content": "q2"}],
        ):
            rr = self.client.post(
                "/api/v1/ai/qa", {"resource_id": r.id, "messages": bad_msgs}, format="json"
            )
            self.assertEqual(rr.status_code, 400, bad_msgs)

    def test_课件答疑走上下文流式输出并可指定页文本或后端抽文本(self):
        r = self._resource()
        fake = mock.MagicMock()
        fake.chat_stream.return_value = iter([
            {"type": "delta", "text": "这页讲进程"},
            {"type": "usage", "usage": {"prompt_tokens": 10, "completion_tokens": 5}},
            {"type": "done"},
        ])
        # 1) 显式传 context_text
        with mock.patch("apps.ai.services.get_client", return_value=fake):
            resp = self.client.post("/api/v1/ai/qa", {
                "resource_id": r.id, "page_no": 2, "context_text": "进程状态转换图",
                "messages": [{"role": "user", "content": "解释一下"}],
            }, format="json")
            self.assertEqual(resp.status_code, 200)
            body = b"".join(resp.streaming_content).decode("utf-8")
        self.assertIn("event: delta", body)
        self.assertIn("event: done", body)
        sent_msgs = fake.chat_stream.call_args.args[1]
        self.assertIn("进程状态转换图", sent_msgs[0]["content"])
        self.assertIn("操作系统课件", sent_msgs[0]["content"])
        self.assertEqual(AiCallLog.objects.filter(user_id=self.user.id, biz_type="qa", status="success").count(), 1)

        # 2) 未传 context_text 时回退调用后端 get_page_text(resource, page_no)
        fake.chat_stream.reset_mock()
        fake.chat_stream.return_value = iter([{"type": "delta", "text": "ok"}, {"type": "done"}])
        with mock.patch("apps.courses.courseware.get_page_text", return_value="第3页进程调度算法正文") as gp, \
                mock.patch("apps.ai.services.get_client", return_value=fake):
            resp2 = self.client.post("/api/v1/ai/qa", {
                "resource_id": r.id, "page_no": 3,
                "messages": [{"role": "user", "content": "第3页讲了什么"}],
            }, format="json")
            self.assertEqual(resp2.status_code, 200)
            b"".join(resp2.streaming_content)
        gp.assert_called_once()
        self.assertEqual(gp.call_args.args[1], 3)
        sent_msgs2 = fake.chat_stream.call_args.args[1]
        self.assertIn("第3页进程调度算法正文", sent_msgs2[0]["content"])

    def test_课件答疑越权访问他人未上架或私有课件返回40401且不调用上游(self):
        secret_r = self._resource(owner_id=self.other.id, status=1)
        fake = mock.MagicMock()
        with mock.patch("apps.ai.services.get_client", return_value=fake) as factory:
            r = self.client.post("/api/v1/ai/qa", {
                "resource_id": secret_r.id, "context_text": "x",
                "messages": [{"role": "user", "content": "hi"}],
            }, format="json")
            self.assertEqual((r.status_code, r.json()["code"]), (404, 40401))
        factory.assert_not_called()
        fake.chat_stream.assert_not_called()

        # 管理员上架同学段公共资源他人可用
        pub_r = Resource.objects.create(
            owner_id=None, created_by=self.other.id, title="公共讲义", file_type="pdf",
            file_path="resources/pub_qa.pdf", status=1, edu_level="college",
        )
        fake.chat_stream.return_value = iter([{"type": "delta", "text": "ok"}, {"type": "done"}])
        with mock.patch("apps.courses.courseware.get_page_text", return_value="公共页文本"), \
                mock.patch("apps.ai.services.get_client", return_value=fake):
            r_ok = self.client.post("/api/v1/ai/qa", {
                "resource_id": pub_r.id, "page_no": 1,
                "messages": [{"role": "user", "content": "总结本页"}],
            }, format="json")
            self.assertEqual(r_ok.status_code, 200)
            self.assertIn("event: done", b"".join(r_ok.streaming_content).decode("utf-8"))

    def test_老版题目答疑question_id向后兼容不受影响(self):
        q = Question.objects.create(
            owner_id=self.user.id, created_by=self.user.id, status=1, edu_level="college",
            qtype="single", stem="二叉树中序遍历顺序？", options={"A": "左根右", "B": "根左右"},
            answer="A", difficulty="easy",
        )
        fake = mock.MagicMock()
        fake.chat_stream.return_value = iter([{"type": "delta", "text": "左根右"}, {"type": "done"}])
        with mock.patch("apps.ai.services.get_client", return_value=fake):
            resp = self.client.post("/api/v1/ai/qa", {
                "question_id": q.id, "messages": [{"role": "user", "content": "为什么"}],
            }, format="json")
            self.assertEqual(resp.status_code, 200)
            self.assertIn("event: done", b"".join(resp.streaming_content).decode("utf-8"))


@override_settings(AI_ENABLED=True, AI_DAILY_QUOTA=30, AI_GEN_MAX_OUTPUT_TOKENS=3072)
class AiGenerateQuestionsTests(APITestCase):
    def setUp(self):
        self.user = make_user("genq_u1")
        self.other = make_user("genq_u2")
        self.client = auth_client(self.user)
        self.stage = make_stage(self.user)
        self.course = Course.objects.create(stage_id=self.stage.id, name="数据结构")
        _save_test_ai_key(self.user.id)

    def test_入参边界校验与越权课程课件在调用AI前拦截(self):
        for bad in (
            {},  # 三要素皆空
            {"prompt": "出题", "count": 0},
            {"prompt": "出题", "count": 16},
            {"prompt": "出题", "qtypes": ["unknown"]},
            {"prompt": "出题", "qtypes": []},
            {"prompt": "出题", "course_ids": [self.course.id] * 11},
            {"prompt": "出题", "difficulty": "extreme"},
        ):
            with self.subTest(bad=bad):
                r = self.client.post("/api/v1/ai/generate-questions", bad, format="json")
                self.assertEqual(r.status_code, 400)

        other_course = Course.objects.create(
            stage_id=make_stage(self.other).id, name="他人课程"
        )
        other_res = Resource.objects.create(
            owner_id=self.other.id, title="他人私有课件", file_type="pdf",
            file_path="resources/secret_gen.pdf", status=1, edu_level="college",
        )
        with mock.patch("apps.ai.quiz.get_client") as factory:
            r1 = self.client.post("/api/v1/ai/generate-questions",
                                  {"course_ids": [other_course.id]}, format="json")
            self.assertEqual((r1.status_code, r1.json()["code"]), (404, 40401))
            r2 = self.client.post("/api/v1/ai/generate-questions",
                                  {"resource_ids": [other_res.id]}, format="json")
            self.assertEqual((r2.status_code, r2.json()["code"]), (404, 40401))
            r3 = self.client.post("/api/v1/ai/generate-questions",
                                  {"course_id": other_course.id, "prompt": "出题"}, format="json")
            # target course_id 走 owner_course（40302），course_ids 上下文走 40401
            self.assertEqual((r3.status_code, r3.json()["code"]), (403, 40302))
        factory.assert_not_called()
        self.assertEqual(AiCallLog.objects.filter(biz_type="gen_quiz").count(), 0)

    def test_基于课程与课件生成草稿过滤坏题且不直接写题库并记录gen_quiz日志(self):
        ScheduleItem.objects.create(
            course_id=self.course.id, weekday=1, start_time="08:00", end_time="09:40",
            week_start=1, week_end=16, weeks="1-16",
        )
        ai_items = [
            _draft_item(stem="有效第1题"),
            _draft_item(stem="无效单选答案E", answer="E"),
            _draft_item(stem="有效第2题"),
        ]
        fake = mock.MagicMock()
        fake.chat.return_value = (f"```json\n{json.dumps(ai_items, ensure_ascii=False)}\n```", {"prompt_tokens": 20, "completion_tokens": 30})
        with mock.patch("apps.ai.quiz.get_client", return_value=fake):
            r = self.client.post("/api/v1/ai/generate-questions", {
                "course_ids": [self.course.id], "course_id": self.course.id,
                "count": 2, "qtypes": ["single"], "prompt": "重点考察栈与队列",
            }, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()["data"]
        self.assertEqual(len(d["drafts"]), 2)
        self.assertEqual(d["dropped_count"], 1)
        self.assertEqual(d["drafts"][0]["course_id"], self.course.id)
        self.assertTrue(all(dq["stem"] in ("有效第1题", "有效第2题") for dq in d["drafts"]))
        # 预览草稿绝不直接写入题库
        self.assertEqual(Question.objects.filter(owner_id=self.user.id).count(), 0)
        log = AiCallLog.objects.get(biz_type="gen_quiz")
        self.assertEqual((log.status, log.biz_type, log.provider, log.model), ("success", "gen_quiz", "deepseek", "deepseek-chat"))
        self.assertEqual(log.completion_tokens, 30)

    def test_纯提示词生成非JSON围栏内容也可解析草稿(self):
        fake = mock.MagicMock()
        fake.chat.return_value = (json.dumps([_draft_item(), "坏元素", {"qtype": "single"}]), {})
        with mock.patch("apps.ai.quiz.get_client", return_value=fake):
            r = self.client.post("/api/v1/ai/generate-questions", {
                "prompt": "出2道栈的单选题", "count": 1,
            }, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()["data"]["drafts"]), 1)
        self.assertIsNone(r.json()["data"]["drafts"][0]["course_id"])
        sent_user_prompt = fake.chat.call_args.args[1][1]["content"]
        self.assertIn("出2道栈的单选题", sent_user_prompt)

    def test_生成题目上游超时Key失效与坏输出异常分支(self):
        fake = mock.MagicMock()
        with mock.patch("apps.ai.quiz.get_client", return_value=fake):
            fake.chat.side_effect = AiTimeoutError("超时", data={"reason": "TIMEOUT"})
            r1 = self.client.post("/api/v1/ai/generate-questions", {"prompt": "出栈题"}, format="json")
            self.assertEqual((r1.status_code, r1.json()["code"]), (504, 50401))
            self.assertEqual(AiCallLog.objects.filter(biz_type="gen_quiz", status="timeout").count(), 1)

            fake.chat.side_effect = AiUpstreamError("密钥无效", data={"reason": "KEY_INVALID"})
            r2 = self.client.post("/api/v1/ai/generate-questions", {"prompt": "出栈题"}, format="json")
            self.assertEqual((r2.status_code, r2.json()["code"]), (502, 50201))
            self.assertEqual(UserAiConfig.objects.get(user_id=self.user.id).verify_status, "failed")

            fake.chat.side_effect = None
            fake.chat.return_value = ("这不是 JSON 数组", {})
            r3 = self.client.post("/api/v1/ai/generate-questions", {"prompt": "出栈题"}, format="json")
            self.assertEqual((r3.status_code, r3.json()["code"]), (502, 50201))
            self.assertEqual(r3.json()["data"]["reason"], "BAD_OUTPUT")

            fake.chat.return_value = (json.dumps([{"bad": "格式"}]), {})
            r4 = self.client.post("/api/v1/ai/generate-questions", {"prompt": "出栈题"}, format="json")
            self.assertEqual((r4.status_code, r4.json()["code"]), (502, 50201))
            self.assertEqual(r4.json()["data"]["reason"], "BAD_OUTPUT")
        self.assertEqual(Question.objects.filter(owner_id=self.user.id).count(), 0)
        self.assertEqual(AiCallLog.objects.filter(biz_type="gen_quiz", status="error").count(), 3)

    def test_配额耗尽返回42902且不调用上游(self):
        AiCallLog.objects.bulk_create([
            AiCallLog(user_id=self.user.id, biz_type="explain", status="success", provider="deepseek")
            for _ in range(30)
        ])
        with override_settings(AI_DAILY_QUOTA=30), mock.patch("apps.ai.quiz.get_client") as factory:
            r = self.client.post("/api/v1/ai/generate-questions", {"prompt": "出题"}, format="json")
            self.assertEqual((r.status_code, r.json()["code"]), (429, 42902))
        factory.assert_not_called()

    def test_生成题目count上下界与课件长文本上下文预算截断(self):
        r = self._resource_with_text("长文本课件")
        fake = mock.MagicMock()
        fake.chat.return_value = (json.dumps([_draft_item()]), {})
        with mock.patch("apps.ai.quiz.get_resource_text", return_value="甲" * 20000) as grt, \
                mock.patch("apps.ai.quiz.get_client", return_value=fake):
            # count=15 上界 + 长文本均分预算截断（context_chars <= 12000）
            r1 = self.client.post("/api/v1/ai/generate-questions", {
                "resource_ids": [r.id], "count": 15,
            }, format="json")
        self.assertEqual(r1.status_code, 200, r1.content)
        self.assertLessEqual(r1.json()["data"]["context_chars"], 12000)
        self.assertLessEqual(grt.call_args.kwargs["max_chars"], 12000)

        # count=1 下界且只返回 1 条
        fake.chat.return_value = (json.dumps([_draft_item(), _draft_item(stem="第二题")]), {})
        with mock.patch("apps.ai.quiz.get_client", return_value=fake):
            r2 = self.client.post("/api/v1/ai/generate-questions", {
                "prompt": "出1道题", "count": 1,
            }, format="json")
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(len(r2.json()["data"]["drafts"]), 1)

    def _resource_with_text(self, title="课件"):
        return Resource.objects.create(
            owner_id=self.user.id, course_id=self.course.id, title=title, file_type="pdf",
            file_path="resources/gen_long.pdf", status=1, edu_level="college",
        )

    def test_生成草稿与批量入库端到端串联(self):
        fake = mock.MagicMock()
        fake.chat.return_value = (json.dumps([_draft_item()]), {})
        with mock.patch("apps.ai.quiz.get_client", return_value=fake):
            r = self.client.post("/api/v1/ai/generate-questions", {
                "course_ids": [self.course.id], "count": 1,
            }, format="json")
        draft = r.json()["data"]["drafts"][0]
        r_save = self.client.post("/api/v1/questions/batch-create", {"items": [draft]}, format="json")
        self.assertEqual(r_save.status_code, 201)
        self.assertEqual(r_save.json()["data"]["questions"][0]["source"], "ai")
        self.assertEqual(r_save.json()["data"]["questions"][0]["course_id"], self.course.id)
