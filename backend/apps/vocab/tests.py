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
            owner_id=None, created_by=1, title="公共书", source="public",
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
