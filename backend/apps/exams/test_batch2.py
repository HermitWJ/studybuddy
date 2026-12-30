"""第二批学测评估单测：多本错题本册 CRUD/幂等/越权/一致性 与 批量题目入库严格校验与原子回滚。"""
from rest_framework.test import APITestCase

from apps.common.test_utils import auth_client, make_stage, make_user
from apps.courses.models import Course

from .models import Question, WrongBook, WrongCollection, WrongCollectionItem


class WrongCollectionTests(APITestCase):
    def setUp(self):
        self.user = make_user("wc_u1")
        self.other = make_user("wc_u2")
        self.client = auth_client(self.user)
        self.other_client = auth_client(self.other)

    def _question(self, owner_id=None, stem="进程同步经典题", status=1, edu_level="college"):
        return Question.objects.create(
            owner_id=self.user.id if owner_id is None else owner_id,
            creator_id=self.user.id,
            status=status, edu_level=edu_level, qtype="single",
            stem=stem, options={"A": "互斥", "B": "并行", "C": "死锁", "D": "饥饿"},
            answer="A", analysis="临界资源需互斥访问", difficulty="easy",
        )

    def _create_coll(self, title="高数错题集", description=""):
        return self.client.post(
            "/api/v1/wrong-collections", {"title": title, "description": description}, format="json"
        )

    def test_错题本册CRUD同名约束与跨用户同名允许(self):
        c1 = self._create_coll("数学错题本", "大一上")
        self.assertEqual(c1.status_code, 201)
        cid = c1.json()["data"]["id"]
        self.assertEqual(c1.json()["data"]["question_count"], 0)

        dup = self._create_coll("  数学错题本  ")
        self.assertEqual(dup.status_code, 400)
        self.assertEqual(dup.json()["code"], 40001)

        # 别的用户可以用相同名字建册
        c_other = self.other_client.post("/api/v1/wrong-collections", {"title": "数学错题本"}, format="json")
        self.assertEqual(c_other.status_code, 201)
        self.assertNotEqual(c_other.json()["data"]["id"], cid)

        up = self.client.patch(f"/api/v1/wrong-collections/{cid}", {"description": "期末复习专用"}, format="json")
        self.assertEqual(up.status_code, 200)
        self.assertEqual(up.json()["data"]["description"], "期末复习专用")

        lst = self.client.get("/api/v1/wrong-collections").json()["data"]
        self.assertEqual(len(lst), 1)
        other_lst = self.other_client.get("/api/v1/wrong-collections").json()["data"]
        self.assertEqual(len(other_lst), 1)

        # 边界：空标题/超长标题/超长描述/空数组参数
        for bad in ({"title": ""}, {"title": "x" * 65}, {"title": "ok", "description": "d" * 256}):
            self.assertEqual(
                self.client.post("/api/v1/wrong-collections", bad, format="json").status_code, 400
            )
        self.assertEqual(self.client.post(
            f"/api/v1/wrong-collections/{cid}/items", {"question_ids": []}, format="json"
        ).status_code, 400)

    def test_一题进多册幂等去重与不可见题目跳过(self):
        qa = self._create_coll("第一册").json()["data"]["id"]
        qb = self._create_coll("第二册").json()["data"]["id"]
        q1 = self._question()
        q2 = self._question(stem="第二题")
        hidden_q = self._question(owner_id=self.other.id, stem="他人私有题")  # owner 非本人不可见（非公共）
        public_q = self._question(owner_id=None, stem="公共题")

        r1 = self.client.post(f"/api/v1/wrong-collections/{qa}/items",
                              {"question_ids": [q1.id, q2.id, hidden_q.id, 999999]}, format="json")
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["data"], {"added": 2, "skipped": 2})

        # 幂等重复添加：全部跳过
        r2 = self.client.post(f"/api/v1/wrong-collections/{qa}/items",
                              {"question_ids": [q1.id, q2.id]}, format="json")
        self.assertEqual(r2.json()["data"], {"added": 0, "skipped": 2})

        # 请求内重复 id 被去重
        r3 = self.client.post(f"/api/v1/wrong-collections/{qa}/items",
                              {"question_ids": [public_q.id, public_q.id]}, format="json")
        self.assertEqual(r3.json()["data"], {"added": 1, "skipped": 0})

        # 同一题同时进入第二册
        r4 = self.client.post(f"/api/v1/wrong-collections/{qb}/items",
                              {"question_ids": [q1.id]}, format="json")
        self.assertEqual(r4.json()["data"], {"added": 1, "skipped": 0})

        qs_a = self.client.get(f"/api/v1/wrong-collections/{qa}/questions").json()["data"]
        self.assertEqual(len(qs_a), 3)
        self.assertIn("stem", qs_a[0]["question"])
        self.assertFalse(qs_a[0]["is_mastered"])

    def test_移出与删册不影响其他册题目本体与自动错题池(self):
        qa = self._create_coll("册A").json()["data"]["id"]
        qb = self._create_coll("册B").json()["data"]["id"]
        q = self._question()
        wb = WrongBook.objects.create(user_id=self.user.id, question_id=q.id, wrong_count=3)
        for cid in (qa, qb):
            self.client.post(f"/api/v1/wrong-collections/{cid}/items",
                             {"question_ids": [q.id]}, format="json")
        # 掌握状态从自动池同步展示
        wb.is_mastered = True
        wb.save(update_fields=["is_mastered"])
        mastered_rows = self.client.get(
            f"/api/v1/wrong-collections/{qa}/questions", {"is_mastered": 1}
        ).json()["data"]
        self.assertEqual(len(mastered_rows), 1)
        self.assertTrue(mastered_rows[0]["is_mastered"])
        self.assertEqual(self.client.get(
            f"/api/v1/wrong-collections/{qa}/questions", {"is_mastered": 0}
        ).json()["data"], [])
        self.assertEqual(
            self.client.get(f"/api/v1/wrong-collections/{qa}/questions", {"is_mastered": "bad"}).status_code, 400
        )
        # 加题入参 100 条上界与 101 条越界
        many_ids = list(range(1, 102))
        self.assertEqual(
            self.client.post(f"/api/v1/wrong-collections/{qa}/items",
                             {"question_ids": many_ids}, format="json").status_code,
            400,
        )
        self.assertEqual(
            self.client.post(f"/api/v1/wrong-collections/{qa}/items",
                             {"question_ids": many_ids[:100]}, format="json").status_code,
            200,
        )

        # 从册A移出（重复移出也幂等成功）
        self.assertEqual(
            self.client.delete(f"/api/v1/wrong-collections/{qa}/items/{q.id}").status_code, 200
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/wrong-collections/{qa}/items/{q.id}").status_code, 200
        )
        self.assertEqual(len(self.client.get(f"/api/v1/wrong-collections/{qa}/questions").json()["data"]), 0)
        self.assertEqual(len(self.client.get(f"/api/v1/wrong-collections/{qb}/questions").json()["data"]), 1)

        # 删除册B：关联项清理，但题目与自动错题池保留
        self.assertEqual(self.client.delete(f"/api/v1/wrong-collections/{qb}").status_code, 200)
        self.assertFalse(WrongCollection.objects.filter(pk=qb).exists())
        self.assertFalse(WrongCollectionItem.objects.filter(collection_id=qb).exists())
        self.assertTrue(Question.objects.filter(pk=q.id).exists())
        self.assertTrue(WrongBook.objects.filter(pk=wb.pk).exists())

    def test_越权操作他人错题本册全部40401与未登录401(self):
        cid = self._create_coll("私有错题册").json()["data"]["id"]
        q = self._question()
        self.client.post(f"/api/v1/wrong-collections/{cid}/items",
                         {"question_ids": [q.id]}, format="json")
        self.assertEqual(self.other_client.get(
            f"/api/v1/wrong-collections/{cid}/questions").status_code, 404)
        self.assertEqual(self.other_client.patch(
            f"/api/v1/wrong-collections/{cid}", {"title": "篡改"}, format="json").status_code, 404)
        self.assertEqual(self.other_client.delete(f"/api/v1/wrong-collections/{cid}").status_code, 404)
        self.assertEqual(self.other_client.post(
            f"/api/v1/wrong-collections/{cid}/items", {"question_ids": [q.id]}, format="json").status_code, 404)
        self.assertEqual(self.other_client.delete(
            f"/api/v1/wrong-collections/{cid}/items/{q.id}").status_code, 404)
        from rest_framework.test import APIClient

        anon = APIClient()
        self.assertEqual(anon.get("/api/v1/wrong-collections").status_code, 401)
        self.assertEqual(anon.post("/api/v1/wrong-collections", {}, format="json").status_code, 401)
        self.assertEqual(WrongCollection.objects.get(pk=cid).title, "私有错题册")


class QuestionBatchCreateTests(APITestCase):
    def setUp(self):
        self.user = make_user("qb_u1")
        self.other = make_user("qb_u2")
        self.client = auth_client(self.user)
        self.other_client = auth_client(self.other)
        self.course = Course.objects.create(stage_id=make_stage(self.user).id, name="数据结构")

    def test_批量建题四种题型规范化与source筛选与默认兼容(self):
        items = [
            {"qtype": "single", "stem": "单选题1", "options": ["栈", "队列", "树", "图"],
             "answer": "a", "course_id": self.course.id, "difficulty": "easy"},
            {"qtype": "multiple", "stem": "多选题1", "options": {"A": "入栈", "B": "出栈", "C": "删除"},
             "answer": "B,a,b", "difficulty": "medium"},
            {"qtype": "judge", "stem": "判断题1", "answer": "正确"},
            {"qtype": "essay", "stem": "简答题1", "answer": "先进后出", "options": {"should": "be cleared"}},
        ]
        r = self.client.post("/api/v1/questions/batch-create", {"items": items}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        data = r.json()["data"]
        self.assertEqual(data["created"], 4)
        qs = {q["qtype"]: q for q in data["questions"]}
        self.assertEqual(qs["single"]["options"]["A"], "栈")
        self.assertEqual(qs["single"]["answer"], "A")
        self.assertTrue(all(q["source"] == "ai" for q in data["questions"]))
        self.assertEqual(qs["multiple"]["answer"], "A,B")
        self.assertEqual(qs["judge"]["options"], {"A": "正确", "B": "错误"})
        self.assertEqual(qs["judge"]["answer"], "A")
        self.assertIsNone(qs["essay"]["options"])

        self.assertTrue(all(q["can_edit"] for q in data["questions"]))
        self.assertEqual(
            Question.objects.filter(id__in=[q["id"] for q in data["questions"]], owner_id=self.user.id).count(), 4
        )

        ai_only = self.client.get("/api/v1/questions", {"source": "ai"}).json()["data"]
        self.assertEqual(len(ai_only), 4)
        manual_default = self.client.post("/api/v1/questions", {
            "qtype": "single", "stem": "手动建题", "options": {"A": "是", "B": "否"}, "answer": "A",
        }, format="json").json()["data"]
        self.assertEqual(manual_default["source"], "manual")
        manual_only = self.client.get("/api/v1/questions", {"source": "manual", "scope": "mine"}).json()["data"]
        self.assertEqual([q["stem"] for q in manual_only], ["手动建题"])

    def test_批量建题严格参数校验九类异常(self):
        base = {"qtype": "single", "stem": "正常题", "options": {"A": "甲", "B": "乙"}, "answer": "A"}
        bad_items = [
            {**base, "answer": "C"},
            {**base, "answer": "A,B"},
            {**base, "options": {"A": "只有一项"}, "answer": "A"},
            {**base, "qtype": "multiple", "answer": "A"},
            {**base, "qtype": "multiple", "answer": "A,X"},
            {**base, "qtype": "judge", "answer": "不确定"},
            {**base, "stem": "   "},
            {**base, "qtype": "unknown"},
            {**base, "difficulty": "impossible"},
        ]
        for it in bad_items:
            with self.subTest(item=it):
                r = self.client.post("/api/v1/questions/batch-create", {"items": [it]}, format="json")
                self.assertEqual(r.status_code, 400)
                self.assertEqual(r.json()["code"], 40001)

        self.assertEqual(
            self.client.post("/api/v1/questions/batch-create", {"items": []}, format="json").status_code, 400
        )
        self.assertEqual(
            self.client.post("/api/v1/questions/batch-create",
                             {"items": [base] * 31}, format="json").status_code, 400
        )
        # 恰好 30 条上界通过；伪造 owner_id / status 被忽略，强制本人私有上架
        r30 = self.client.post("/api/v1/questions/batch-create", {
            "items": [{**base, "stem": f"批量第{i}题", "owner_id": self.other.id, "status": 0} for i in range(30)]
        }, format="json")
        self.assertEqual(r30.status_code, 201)
        rows30 = Question.objects.filter(id__in=[q["id"] for q in r30.json()["data"]["questions"]])
        self.assertEqual(rows30.filter(owner_id=self.user.id, status=1).count(), 30)
        self.assertEqual(self.client.post("/api/v1/questions/batch-create", {"items": base}, format="json").status_code, 400)

    def test_批量建题中途业务失败整批回滚与越权course_id(self):
        other_course = Course.objects.create(stage_id=make_stage(self.other).id, name="他人私有课")
        before = Question.objects.filter(owner_id=self.user.id).count()
        good = {"qtype": "single", "stem": "本该成功的一题", "options": {"A": "1", "B": "2"}, "answer": "A"}
        bad_course_item = {**good, "stem": "引用他人课程的题", "course_id": other_course.id}
        r = self.client.post(
            "/api/v1/questions/batch-create", {"items": [good, bad_course_item]}, format="json"
        )
        # owner_course 对越权课程沿用项目既有 DataNotOwnedError（40302），且整批回滚
        self.assertEqual((r.status_code, r.json()["code"]), (403, 40302))
        self.assertEqual(Question.objects.filter(owner_id=self.user.id).count(), before)

    def test_批量建题安全注入字符串按字面存储且不泄露跨用户(self):
        xss = "<script>alert(1)</script>"
        sqli = "1' OR '1'='1"
        r = self.client.post("/api/v1/questions/batch-create", {
            "items": [{"qtype": "single", "stem": f"{xss} {sqli}", "options": {"A": "正常", "B": "选项"}, "answer": "B"}]
        }, format="json")
        self.assertEqual(r.status_code, 201)
        row = r.json()["data"]["questions"][0]
        self.assertIn(xss, row["stem"])
        self.assertIn(sqli, row["stem"])
        # 他人即使按 id 直接查详情也不能修改本人私有题
        r_patch = self.other_client.patch(f"/api/v1/questions/{row['id']}",
                                          {"stem": "越权改"}, format="json")
        self.assertIn(r_patch.status_code, (403, 404))
