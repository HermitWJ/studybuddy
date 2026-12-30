"""题库测评与事务交卷单元测试。"""
from unittest import mock

from rest_framework.test import APITestCase

from apps.common.test_utils import auth_client, make_stage, make_user

from .models import AnswerRecord, Paper, Question, WrongBook


class ExamTests(APITestCase):
    def setUp(self):
        self.user = make_user("exam_user")
        self.client = auth_client(self.user)
        self.stage = make_stage(self.user)
        self.questions = []
        for i in range(10):
            self.questions.append(
                Question.objects.create(
                    owner_id=None, creator_id=self.user.pk, status=1, edu_level="college",
                    qtype="single", stem=f"单选题{i}", options={"A": "对", "B": "错"},
                    answer="A", analysis="解析", difficulty="easy",
                )
            )

    def test_手动与随机组卷分值总和恒为100且顺序保持(self):
        ids = [self.questions[i].id for i in (4, 2, 9)]
        r = self.client.post("/api/v1/papers", {"title": "手动卷", "question_ids": ids}, format="json")
        self.assertEqual(r.status_code, 201)
        d = r.json()["data"]
        self.assertEqual(d["total_score"], 100)
        self.assertEqual(sum(q["score"] for q in d["questions"]), 100)
        self.assertEqual([q["question_id"] for q in d["questions"]], ids)
        # draft 状态不泄露答案
        self.assertTrue(all("answer" not in item for item in d["questions"]))

        r_rand = self.client.post("/api/v1/papers", {"title": "随机7题", "count": 7}, format="json")
        self.assertEqual(sum(q["score"] for q in r_rand.json()["data"]["questions"]), 100)

    def test_空题目或不可见题目组卷报错(self):
        r_empty = self.client.post("/api/v1/papers", {"title": "空卷", "question_ids": [999999]}, format="json")
        self.assertEqual(r_empty.status_code, 400)
        self.assertEqual(r_empty.json()["code"], 40001)

        # 用不存在的课程 ID 过滤真实查询得到空题池（不 mock 内部 helper），返回 42203
        r_no = self.client.post(
            "/api/v1/papers", {"title": "随机无题", "count": 5, "course_id": 99999999}, format="json"
        )
        self.assertEqual(r_no.status_code, 422)
        self.assertEqual(r_no.json()["code"], 42203)

    def test_自动判分正确率错题本首次计数为1及重复交卷42202(self):
        qids = [q.id for q in self.questions[:10]]
        r = self.client.post("/api/v1/papers", {"title": "十题卷", "question_ids": qids}, format="json")
        pid = r.json()["data"]["id"]

        # 前 7 题答对(A)，后 3 题答错(B)
        answers = {str(qid): ("A" if idx < 7 else "B") for idx, qid in enumerate(qids)}
        rs = self.client.post(f"/api/v1/papers/{pid}/submit", {"answers": answers}, format="json")
        self.assertEqual(rs.status_code, 200)
        res = rs.json()["data"]
        self.assertEqual(res["score"], 70)
        self.assertEqual(res["correct_rate"], 0.7)
        self.assertEqual(res["wrong_count"], 3)

        wbs = list(WrongBook.objects.filter(user_id=self.user.id))
        self.assertEqual(len(wbs), 3)
        self.assertTrue(all(w.wrong_count == 1 for w in wbs), "首次答错 wrong_count 必须为 1")

        # 重复交卷 → 42202
        r_dup = self.client.post(f"/api/v1/papers/{pid}/submit", {"answers": answers}, format="json")
        self.assertEqual(r_dup.status_code, 422)
        self.assertEqual(r_dup.json()["code"], 42202)

        # 已交卷后详情包含答案、解析与我的作答
        detail = self.client.get(f"/api/v1/papers/{pid}").json()["data"]
        self.assertEqual(detail["status"], "submitted")
        self.assertIn("answer", detail["questions"][0])
        self.assertEqual(detail["questions"][0]["score_got"], 10)

    def test_空白卷42203与草稿暂存合并且不触发唯一约束冲突(self):
        qids = [self.questions[0].id, self.questions[1].id]
        r = self.client.post("/api/v1/papers", {"title": "草稿卷", "question_ids": qids}, format="json")
        pid = r.json()["data"]["id"]

        r_blank = self.client.post(f"/api/v1/papers/{pid}/submit", {"answers": {}}, format="json")
        self.assertEqual(r_blank.status_code, 422)
        self.assertEqual(r_blank.json()["code"], 42203)

        # 暂存两题草稿
        draft_ans = {str(self.questions[0].id): "A", str(self.questions[1].id): "B"}
        rd = self.client.put(f"/api/v1/papers/{pid}/draft", {"answers": draft_ans}, format="json")
        self.assertEqual(rd.status_code, 200)
        self.assertEqual(rd.json()["data"]["answered_count"], 2)

        # 直接交卷时提交部分答案也应与草稿合并，且不因已有 answer_record 撞唯一索引
        sub_ans = {str(self.questions[0].id): "A"}
        rs = self.client.post(f"/api/v1/papers/{pid}/submit", {"answers": sub_ans}, format="json")
        self.assertEqual(rs.status_code, 200)
        self.assertEqual(rs.json()["data"]["score"], 50)
        self.assertEqual(AnswerRecord.objects.filter(paper_id=pid).count(), 2)

        # 交卷后再暂存草稿 → 42202
        again = {str(self.questions[0].id): "B"}
        rd2 = self.client.put(f"/api/v1/papers/{pid}/draft", {"answers": again}, format="json")
        self.assertEqual(rd2.status_code, 422)
        self.assertEqual(rd2.json()["code"], 42202)

    def test_交卷中途写错题表异常整体回滚AC08(self):
        qids = [q.id for q in self.questions[:2]]
        r = self.client.post("/api/v1/papers", {"title": "回滚测试卷", "question_ids": qids}, format="json")
        pid = r.json()["data"]["id"]

        from django.db import IntegrityError

        # 在第 1 题写完 answer_record 后，第 2 题写错题本时人为注入数据库异常（外部存储层故障）
        orig_get_or_create = WrongBook.objects.get_or_create
        calls = {"n": 0}

        def flaky_get_or_create(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise IntegrityError("simulated wrong_book storage failure")
            return orig_get_or_create(*args, **kwargs)

        with mock.patch.object(WrongBook.objects, "get_or_create", side_effect=flaky_get_or_create):
            resp = self.client.post(
                f"/api/v1/papers/{pid}/submit",
                {"answers": {str(qids[0]): "B", str(qids[1]): "B"}},
                format="json",
            )
        self.assertEqual(resp.status_code, 500)
        self.assertEqual(resp.json()["code"], 50001)
        self.assertEqual(AnswerRecord.objects.filter(paper_id=pid).count(), 0, "回滚后不得残留 answer_record")
        p = Paper.objects.get(pk=pid)
        self.assertEqual(p.status, "draft")
        self.assertIsNone(p.score)
        self.assertEqual(WrongBook.objects.filter(user_id=self.user.id).count(), 0)

    def test_越权查看或提交他人试卷40302及多选填空判分规则(self):
        other = make_user("exam_other")
        p_other = Paper.objects.create(user_id=other.id, stage_id=make_stage(other).pk, title="他人卷")
        self.assertEqual(self.client.get(f"/api/v1/papers/{p_other.id}").json()["code"], 40302)
        self.assertEqual(
            self.client.post(f"/api/v1/papers/{p_other.id}/submit", {"answers": {}}, format="json").json()["code"],
            40302,
        )

        from apps.exams.models import Question as Q
        from apps.exams.services import judge_objective

        mq = Q(qtype="multiple", answer="A,B,C")
        self.assertTrue(judge_objective(mq, "c, a ,B"))
        self.assertFalse(judge_objective(mq, "A,B"))

        bq = Q(qtype="blank", answer="Hello")
        self.assertTrue(judge_objective(bq, "  hello "))
        self.assertFalse(judge_objective(bq, None))

    def test_公共题库只读与错题本标记掌握及错题重组成卷(self):
        pub_q = self.questions[0]
        self.assertEqual(self.client.delete(f"/api/v1/questions/{pub_q.id}").status_code, 403)
        self.assertEqual(
            self.client.patch(f"/api/v1/questions/{pub_q.id}", {"stem": "改"}, format="json").json()["code"],
            40302,
        )

        wrong_q = self.questions[1]
        WrongBook.objects.create(user_id=self.user.id, question_id=wrong_q.id, wrong_count=2)
        r_list = self.client.get("/api/v1/wrong-book").json()["data"]
        self.assertEqual(len(r_list), 1)
        self.assertEqual(r_list[0]["question"]["stem"], wrong_q.stem)

        r_t = self.client.post(f"/api/v1/wrong-book/{wrong_q.id}/toggle-mastered", format="json")
        self.assertTrue(r_t.json()["data"]["is_mastered"])

        WrongBook.objects.filter(user_id=self.user.id).update(is_mastered=False)
        r_paper = self.client.post("/api/v1/papers", {"title": "错题重做", "from_wrong": True, "count": 5}, format="json")
        self.assertEqual(r_paper.status_code, 201)
        self.assertEqual(len(r_paper.json()["data"]["questions"]), 1)


class ExamExtraCoverageTests(APITestCase):
    def setUp(self):
        self.user = make_user("exam_extra_u")
        self.client = auth_client(self.user)
        self.stage = make_stage(self.user)

    def test_自建题目增改删与被试卷引用后软下架(self):
        from apps.courses.models import Course

        course = Course.objects.create(stage_id=self.stage.id, name="数据结构", credit=3)
        r = self.client.post(
            "/api/v1/questions",
            {
                "qtype": "single", "stem": "二叉树层序遍历用哪种结构？",
                "options": {"A": "栈", "B": "队列"}, "answer": "B",
                "course_id": course.id, "chapter": "树", "difficulty": "medium",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        qid = r.json()["data"]["id"]

        ru = self.client.patch(f"/api/v1/questions/{qid}", {"analysis": "队列先进先出", "chapter": "二叉树"}, format="json")
        self.assertEqual(ru.status_code, 200)
        self.assertEqual(ru.json()["data"]["analysis"], "队列先进先出")

        # 被试卷引用后删除 -> 软下架（hidden=True），列表不再出现
        self.client.post("/api/v1/papers", {"title": "引用卷", "question_ids": [qid]}, format="json")
        rd = self.client.delete(f"/api/v1/questions/{qid}")
        self.assertEqual(rd.json()["data"]["deleted"], False)
        self.assertTrue(rd.json()["data"]["hidden"])
        listed_ids = [q["id"] for q in self.client.get("/api/v1/questions?scope=mine").json()["data"]]
        self.assertNotIn(qid, listed_ids)

        # 未被引用题目直接物理删除
        r2 = self.client.post(
            "/api/v1/questions",
            {"qtype": "judge", "stem": "临时判断题", "answer": "A"},
            format="json",
        ).json()["data"]["id"]
        rd2 = self.client.delete(f"/api/v1/questions/{r2}")
        self.assertTrue(rd2.json()["data"]["deleted"])

    def test_条件随机组卷与历史试卷列表过滤(self):
        from apps.courses.models import Course

        course = Course.objects.create(stage_id=self.stage.id, name="线代", credit=3)
        for i in range(3):
            Question.objects.create(
                owner_id=self.user.id, status=1, edu_level="college", course_id=course.id,
                chapter="矩阵", qtype="single", stem=f"线代题{i}", answer="A",
            )
        rp = self.client.post(
            "/api/v1/papers",
            {"title": "条件卷", "course_id": course.id, "qtype": "single", "chapter": "矩阵", "count": 2},
            format="json",
        )
        self.assertEqual(rp.status_code, 201)
        pid = rp.json()["data"]["id"]
        self.assertEqual(len(rp.json()["data"]["questions"]), 2)

        lst = self.client.get(f"/api/v1/papers?status=draft&stage_id={self.stage.id}").json()["data"]
        self.assertEqual(len(lst), 1)
        self.assertEqual(lst[0]["id"], pid)
        self.assertEqual(lst[0]["question_count"], 2)


class ReviewRegressionExamsTests(APITestCase):
    def setUp(self):
        self.user = make_user("rev_exam")
        self.client = auth_client(self.user)
        self.stage = make_stage(self.user)
        self.q = Question.objects.create(
            owner_id=self.user.id, creator_id=self.user.id, status=1, edu_level="college",
            qtype="multiple", stem="多选", options={"A": "1", "B": "2", "C": "3"},
            answer="A,B,C", difficulty="easy",
        )

    def test_手动空question_ids拒绝且上限100不创建脏卷(self):
        before = Paper.objects.count()
        r_empty = self.client.post("/api/v1/papers", {"title": "空手动", "question_ids": []}, format="json")
        self.assertEqual(r_empty.status_code, 400)
        self.assertEqual(r_empty.json()["code"], 40001)
        self.assertEqual(Paper.objects.count(), before)

        r_over = self.client.post(
            "/api/v1/papers", {"title": "超百", "question_ids": [i + 1 for i in range(101)]}, format="json"
        )
        self.assertEqual(r_over.status_code, 400)
        self.assertEqual(Paper.objects.count(), before)

    def test_多选空格或中英文逗号分隔判分一致(self):
        from apps.exams.services import judge_objective

        self.assertTrue(judge_objective(self.q, "A B C"))
        self.assertTrue(judge_objective(self.q, "c, b，A"))
        self.assertFalse(judge_objective(self.q, "A,B"))
        self.assertFalse(judge_objective(self.q, "ABC"))

    def test_题库与试卷非法查询参数返回40001(self):
        for url in ("/api/v1/questions?course_id=abc", "/api/v1/papers?stage_id=abc", "/api/v1/papers?status=bad"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 400, url)
            self.assertEqual(r.json()["code"], 40001)

    def test_多次部分暂存与空暂存的已答未答计数准确(self):
        qs = [
            Question.objects.create(
                owner_id=self.user.id, creator_id=self.user.id, status=1, edu_level="college",
                qtype="single", stem=f"题{i}", options={"A": "对", "B": "错"},
                answer="A", difficulty="easy",
            )
            for i in range(3)
        ]
        pid = self.client.post(
            "/api/v1/papers", {"title": "部分暂存卷", "question_ids": [q.id for q in qs]}, format="json"
        ).json()["data"]["id"]
        url = f"/api/v1/papers/{pid}/draft"

        r1 = self.client.put(url, {"answers": {str(qs[0].id): "A"}}, format="json").json()["data"]
        self.assertEqual((r1["answered_count"], r1["unanswered_count"]), (1, 2))

        r2 = self.client.put(url, {"answers": {str(qs[1].id): "B"}}, format="json").json()["data"]
        self.assertEqual((r2["answered_count"], r2["unanswered_count"]), (2, 1))

        # 本次未携带第一题、空 dict 暂存都不能丢失历史计数；清空某题空串则计数减少
        r3 = self.client.put(url, {"answers": {}}, format="json").json()["data"]
        self.assertEqual((r3["answered_count"], r3["unanswered_count"]), (2, 1))
        detail = self.client.get(f"/api/v1/papers/{pid}").json()["data"]
        self.assertEqual(detail["answered_count"], r3["answered_count"])

        r4 = self.client.put(url, {"answers": {str(qs[1].id): ""}}, format="json").json()["data"]
        self.assertEqual((r4["answered_count"], r4["unanswered_count"]), (1, 2))
