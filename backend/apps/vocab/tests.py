"""词汇学习域单元测试。"""
from django.test import TransactionTestCase
from rest_framework.test import APITestCase

from apps.common.test_utils import auth_client, make_stage, make_user

from .models import ReviewLog, UserWord, Word, WordBook


class VocabTests(APITestCase):
    def setUp(self):
        self.user = make_user("vocab_user")
        self.client = auth_client(self.user)
        make_stage(self.user)
        self.pub_book = WordBook.objects.create(
            owner_id=None, title="公共四级词书", source="builtin", status=1, edu_level="college"
        )
        for i in range(5):
            Word.objects.create(book_id=self.pub_book.id, spelling=f"word{i}", meaning=f"释义{i}")

    def test_公共与自建词书可见性及下架隐藏保留学习记录AC15(self):
        draft = WordBook.objects.create(owner_id=None, title="草稿词书", source="public", status=0, edu_level="college")
        books = self.client.get("/api/v1/word-books?scope=public").json()["data"]
        ids = [b["id"] for b in books]
        self.assertIn(self.pub_book.id, ids)
        self.assertNotIn(draft.id, ids)

        # 学习一个单词后下架词书：词书列表隐藏，但 user_word 保留
        wid = Word.objects.filter(book_id=self.pub_book.id).first().id
        rr = self.client.post(f"/api/v1/words/{wid}/review", {"mastery": "unknown", "correct": False}, format="json")
        self.assertEqual(rr.status_code, 200)
        self.pub_book.status = 2
        self.pub_book.save(update_fields=["status"])
        books_after = self.client.get("/api/v1/word-books?scope=public").json()["data"]
        self.assertNotIn(self.pub_book.id, [b["id"] for b in books_after])
        self.assertTrue(UserWord.objects.filter(user_id=self.user.id, word_id=wid).exists())

    def test_掌握度写入生词本筛选与复习日志追加AC06(self):
        words = list(Word.objects.filter(book_id=self.pub_book.id))
        w_a, w_b = words[0], words[1]
        self.client.post(f"/api/v1/words/{w_a.id}/review", {"mastery": "unknown", "correct": False}, format="json")
        self.client.post(f"/api/v1/words/{w_b.id}/review", {"mastery": "clear", "correct": True}, format="json")
        self.client.post(f"/api/v1/words/{w_b.id}/review", {"mastery": "clear", "correct": False}, format="json")
        self.client.post(f"/api/v1/words/{w_b.id}/review", {"mastery": "clear", "correct": False}, format="json")

        wrong = self.client.get("/api/v1/words/wrong-book").json()["data"]
        self.assertEqual(len(wrong), 1)
        self.assertEqual(wrong[0]["spelling"], w_a.spelling)
        self.assertEqual(wrong[0]["mastery"], "unknown")
        self.assertEqual(wrong[0]["meaning"], w_a.meaning)

        uw_b = UserWord.objects.get(user_id=self.user.id, word_id=w_b.id)
        self.assertEqual(uw_b.mastery, "clear")
        self.assertEqual(uw_b.review_count, 3)
        self.assertEqual(uw_b.correct_count, 1)
        self.assertEqual(ReviewLog.objects.filter(user_id=self.user.id).count(), 4)

    def test_复习队列优先级顺序不认识模糊未学清晰(self):
        ws = list(Word.objects.filter(book_id=self.pub_book.id).order_by("id"))
        self.client.post(f"/api/v1/words/{ws[0].id}/review", {"mastery": "clear", "correct": True}, format="json")
        self.client.post(f"/api/v1/words/{ws[1].id}/review", {"mastery": "fuzzy", "correct": False}, format="json")
        self.client.post(f"/api/v1/words/{ws[2].id}/review", {"mastery": "unknown", "correct": False}, format="json")

        q = self.client.get(f"/api/v1/words?book_id={self.pub_book.id}&limit=20").json()["data"]
        self.assertEqual(q[0]["mastery"], "unknown")
        self.assertEqual(q[1]["mastery"], "fuzzy")
        self.assertIsNone(q[2]["mastery"], "第三位应为未学词")
        self.assertEqual(q[-1]["mastery"], "clear")

    def test_公共词书只读与非法参数边界(self):
        r_del = self.client.delete(f"/api/v1/word-books/{self.pub_book.id}")
        self.assertEqual(r_del.status_code, 403)
        self.assertEqual(r_del.json()["code"], 40302)

        r_add_pub_word = self.client.post(
            f"/api/v1/word-books/{self.pub_book.id}/words",
            {"spelling": "hack", "meaning": "x"},
            format="json",
        )
        self.assertEqual(r_add_pub_word.status_code, 403)
        self.assertEqual(r_add_pub_word.json()["code"], 40302)

        wid = Word.objects.filter(book_id=self.pub_book.id).first().id
        for bad in ({"mastery": "bad"}, {"mastery": None}, {"mastery": "clear", "mode": "bad"}):
            rb = self.client.post(f"/api/v1/words/{wid}/review", bad, format="json")
            self.assertEqual(rb.status_code, 400)
            self.assertEqual(rb.json()["code"], 40001)

        r_missing = self.client.get("/api/v1/words")
        self.assertEqual(r_missing.status_code, 400)

    def test_自建词书增词批量与修改删除(self):
        rb = self.client.post("/api/v1/word-books", {"title": "我的词书", "description": "测试"}, format="json")
        bid = rb.json()["data"]["id"]
        r_add = self.client.post(
            f"/api/v1/word-books/{bid}/words",
            {"items": [{"spelling": "alpha", "meaning": "阿尔法"}, {"spelling": "beta", "meaning": "贝塔"}]},
            format="json",
        )
        self.assertEqual(r_add.status_code, 201)
        self.assertEqual(r_add.json()["data"]["created"], 2)

        words_list = self.client.get(f"/api/v1/word-books/{bid}/words").json()["data"]
        self.assertEqual(len(words_list), 2)

        r_upd = self.client.patch(f"/api/v1/word-books/{bid}", {"title": "改名后"}, format="json")
        self.assertEqual(r_upd.json()["data"]["title"], "改名后")

        r_del = self.client.delete(f"/api/v1/word-books/{bid}")
        self.assertEqual(r_del.status_code, 200)
        self.assertFalse(WordBook.objects.filter(pk=bid).exists())
        self.assertEqual(Word.objects.filter(book_id=bid).count(), 0)


class ReviewRegressionVocabTests(APITestCase):
    def setUp(self):
        self.user = make_user("rev_vocab", edu_level="high")
        self.client = auth_client(self.user)

    def test_非法book_id返回40001(self):
        self.assertEqual(self.client.get("/api/v1/words?book_id=abc").json()["code"], 40001)
        self.assertEqual(self.client.get("/api/v1/words/wrong-book?book_id=abc").json()["code"], 40001)

    def test_自建词书默认跟随用户学段与批量超限整体拒绝(self):
        rb = self.client.post("/api/v1/word-books", {"title": "高中自建词书"}, format="json")
        self.assertEqual(rb.status_code, 201)
        bid = rb.json()["data"]["id"]
        self.assertEqual(rb.json()["data"]["edu_level"], "high")

        items = [{"spelling": f"w{i}", "meaning": f"词{i}"} for i in range(501)]
        r_over = self.client.post(f"/api/v1/word-books/{bid}/words", {"items": items}, format="json")
        self.assertEqual(r_over.status_code, 400)
        self.assertEqual(r_over.json()["code"], 40001)
        self.assertEqual(Word.objects.filter(book_id=bid).count(), 0)

        r_ok = self.client.post(f"/api/v1/word-books/{bid}/words", {"items": items[:500]}, format="json")
        self.assertEqual(r_ok.status_code, 201)
        self.assertEqual(Word.objects.filter(book_id=bid).count(), 500)


class ReviewWordConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    def test_并发复习同一公共词用户进度计数不丢失(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        from django.db import connections
        from rest_framework.test import APIClient
        from rest_framework_simplejwt.tokens import AccessToken

        u = make_user("vw_conc_user")
        make_stage(u)
        book = WordBook.objects.create(
            owner_id=None, creator_id=u.pk, title="公共书", source="public",
            edu_level="college", status=1,
        )
        w = Word.objects.create(book_id=book.id, spelling="apple", meaning="苹果")
        token = str(AccessToken.for_user(u))
        n_threads = 6
        barrier = Barrier(n_threads, timeout=10)

        def worker():
            try:
                barrier.wait()
                c = APIClient()
                c.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
                r = c.post(f"/api/v1/words/{w.id}/review", {"mastery": "clear", "correct": True}, format="json")
                return r.status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=n_threads) as pool:
            codes = list(pool.map(lambda _: worker(), range(n_threads)))

        self.assertEqual(codes, [200] * n_threads, codes)
        uw = UserWord.objects.get(user_id=u.id, word_id=w.id)
        self.assertEqual(uw.review_count, n_threads)
        self.assertEqual(uw.correct_count, n_threads)
        self.assertEqual(ReviewLog.objects.filter(user_id=u.id).count(), n_threads)


class VocabPhase2Tests(APITestCase):
    """二期词书升级：生词生成词书、公共词书全学段可见、管理员批量上传词书。"""

    def setUp(self):
        self.user = make_user("v2_student", edu_level="high")
        self.admin = make_user("v2_admin", role="admin")
        self.client = auth_client(self.user)
        self.admin_client = auth_client(self.admin)

    def _csv_file(self, text: str, name: str = "words.csv"):
        from django.core.files.uploadedfile import SimpleUploadedFile

        return SimpleUploadedFile(name, text.encode("utf-8-sig"), content_type="text/csv")

    def test_公共词书跨学段可见可学但不可改删(self):
        book = WordBook.objects.create(
            owner_id=None, creator_id=self.admin.id, title="大学公共词书", source="public",
            edu_level="college", status=1,
        )
        w = Word.objects.create(book_id=book.id, spelling="abandon", meaning="放弃")
        for scope in ("all", "public"):
            ids = [b["id"] for b in self.client.get("/api/v1/word-books", {"scope": scope}).json()["data"]]
            self.assertIn(book.id, ids)
        words = self.client.get(f"/api/v1/word-books/{book.id}/words").json()["data"]
        self.assertEqual(len(words), 1)
        queue = self.client.get("/api/v1/words", {"book_id": book.id}).json()["data"]
        self.assertEqual(len(queue), 1)
        r = self.client.post(f"/api/v1/words/{w.id}/review", {"mastery": "fuzzy"}, format="json")
        self.assertEqual(r.status_code, 200)
        patch_r = self.client.patch(f"/api/v1/word-books/{book.id}", {"title": "改名"}, format="json")
        self.assertEqual(patch_r.json()["code"], 40302)

    def test_下架公共词书全学段不可见(self):
        book = WordBook.objects.create(
            owner_id=None, creator_id=self.admin.id, title="草稿词书", source="public",
            edu_level="college", status=0,
        )
        r = self.client.get(f"/api/v1/word-books/{book.id}/words")
        self.assertEqual(r.json()["code"], 40401)
        ids = [b["id"] for b in self.client.get("/api/v1/word-books", {"scope": "public"}).json()["data"]]
        self.assertNotIn(book.id, ids)

    def test_从生词本生成我的词书复制快照不动原学习记录(self):
        b1 = WordBook.objects.create(owner_id=self.user.id, title="原书", source="custom", status=1)
        for i in range(3):
            w = Word.objects.create(book_id=b1.id, spelling=f"w{i}", meaning=f"义{i}", example=f"ex{i}")
            UserWord.objects.create(user_id=self.user.id, word_id=w.id, mastery="unknown" if i % 2 == 0 else "fuzzy")
        w_clear = Word.objects.create(book_id=b1.id, spelling="clearw", meaning="已掌握")
        UserWord.objects.create(user_id=self.user.id, word_id=w_clear.id, mastery="clear")
        w_other = Word.objects.create(book_id=b1.id, spelling="other", meaning="他人未学")

        r = self.client.post(
            "/api/v1/word-books",
            {"title": "我的生词精选", "from_wrong_book": True},
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        data = r.json()["data"]
        self.assertEqual(data["word_count"], 3)
        self.assertTrue(data["can_edit"])
        new_words = list(Word.objects.filter(book_id=data["id"]).values_list("spelling", flat=True))
        self.assertEqual(set(new_words), {"w0", "w1", "w2"})
        # 原词书与 UserWord 不变
        self.assertEqual(Word.objects.filter(book_id=b1.id).count(), 5)
        self.assertEqual(UserWord.objects.filter(user_id=self.user.id).count(), 4)
        self.assertIsNotNone(w_other)

    def test_按来源词书筛选生词生成及空生词40001(self):
        empty_book = WordBook.objects.create(owner_id=self.user.id, title="无词书", source="custom", status=1)
        r = self.client.post(
            "/api/v1/word-books",
            {"title": "空词书", "from_wrong_book": True, "source_book_id": empty_book.id},
            format="json",
        )
        self.assertEqual((r.status_code, r.json()["code"]), (400, 40001))
        self.assertFalse(WordBook.objects.filter(title="空词书").exists())

    def test_旧创建参数不带from_wrong_book时行为不变(self):
        r = self.client.post("/api/v1/word-books", {"title": "普通词书"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["data"]["word_count"], 0)
        # PATCH 不接受 from_wrong_book 触发副作用
        bid = r.json()["data"]["id"]
        r2 = self.client.patch(f"/api/v1/word-books/{bid}", {"title": "改名"}, format="json")
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(WordBook.objects.get(id=bid).title, "改名")

    def test_普通用户上传公共词书返回40301且不建数据(self):
        r = self.client.post(
            "/api/v1/word-books/import-public",
            {"title": "越权词书", "file": self._csv_file("apple,苹果\n")},
            format="multipart",
        )
        self.assertEqual((r.status_code, r.json()["code"]), (403, 40301))
        self.assertFalse(WordBook.objects.filter(title="越权词书").exists())

    def test_管理员上传CSV公共词书默认上架且全学段学生可用(self):
        csv_text = "拼写,释义,音标,例句\napple,苹果,/ˈæpəl/,I eat an apple.\napple,苹果,重复行应跳过,\norange,橙子,,"
        r = self.admin_client.post(
            "/api/v1/word-books/import-public",
            {"title": "管理员CSV词书", "file": self._csv_file(csv_text)},
            format="multipart",
        )
        self.assertEqual(r.status_code, 201, r.content)
        data = r.json()["data"]
        self.assertTrue(data["public"])
        self.assertEqual((data["word_count"], data["created"], data["skipped"]), (2, 2, 1))
        high_ids = [b["id"] for b in self.client.get("/api/v1/word-books", {"scope": "public"}).json()["data"]]
        self.assertIn(data["id"], high_ids)

    def test_管理员上传XLSX词表及非支持格式与坏行回滚(self):
        import io
        from openpyxl import Workbook
        from django.core.files.uploadedfile import SimpleUploadedFile

        wb = Workbook()
        ws = wb.active
        ws.append(["spelling", "meaning", "phonetic", "example"])
        ws.append(["level", "水平", "/ˈlevl/", ""])
        ws.append(["serene", "宁静的", "", ""])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        f = SimpleUploadedFile(
            "w.xlsx", buf.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        r = self.admin_client.post(
            "/api/v1/word-books/import-public", {"title": "XLSX词书", "file": f}, format="multipart"
        )
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["data"]["word_count"], 2)

        bad_ext = self.admin_client.post(
            "/api/v1/word-books/import-public",
            {"title": "坏扩展", "file": SimpleUploadedFile("evil.exe", b"MZ")},
            format="multipart",
        )
        self.assertEqual(bad_ext.json()["code"], 41501)

        bad_row = self.admin_client.post(
            "/api/v1/word-books/import-public",
            {"title": "坏行词书", "file": self._csv_file("good,好\nonly_spelling_no_meaning,\n")},
            format="multipart",
        )
        self.assertEqual((bad_row.status_code, bad_row.json()["code"]), (400, 40001))
        self.assertFalse(WordBook.objects.filter(title="坏行词书").exists())
