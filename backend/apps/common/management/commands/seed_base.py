"""初始化种子数据：管理员/学生账号、2 本内置词书、示例题库与示例公共资料（幂等）。"""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.courses.models import Resource
from apps.exams.models import Question
from apps.users.models import User, UserSetting
from apps.vocab.models import Word, WordBook

ADMIN_INIT_PASSWORD = "Admin@123456"
STUDENT_INIT_PASSWORD = "Student@123456"

CET4_WORDS = [
    ("abandon", "/əˈbændən/", "v. 放弃；抛弃", "They had to abandon the plan."),
    ("ability", "/əˈbɪləti/", "n. 能力；才能", "She has the ability to solve complex problems."),
    ("absorb", "/əbˈzɔːrb/", "v. 吸收；理解", "Plants absorb water from the soil."),
    ("abstract", "/ˈæbstrækt/", "adj. 抽象的；n. 摘要", "It is hard to understand the abstract concept."),
    ("academic", "/ˌækəˈdemɪk/", "adj. 学术的；学院的", "Academic performance matters."),
    ("access", "/ˈækses/", "n. 通道；使用权；v. 访问", "Students can access online resources."),
    ("accomplish", "/əˈkɑːmplɪʃ/", "v. 完成；实现", "We can accomplish the task on time."),
    ("accurate", "/ˈækjərət/", "adj. 精确的；准确的", "The report gave an accurate description."),
    ("achieve", "/əˈtʃiːv/", "v. 达到；取得", "You can achieve your goals with effort."),
    ("acknowledge", "/əkˈnɒlɪdʒ/", "v. 承认；感谢", "He acknowledged his mistake."),
]

KAOYAN_WORDS = [
    ("adapt", "/əˈdæpt/", "v. 适应；改编", "We must adapt to the new environment."),
    ("benefit", "/ˈbenɪfɪt/", "n. 益处；v. 有益于", "Regular exercise benefits health."),
    ("capacity", "/kəˈpæsəti/", "n. 容量；能力", "The hall has a seating capacity of 500."),
    ("challenge", "/ˈtʃælɪndʒ/", "n./v. 挑战", "This project is a real challenge."),
    ("consequence", "/ˈkɒnsɪkwəns/", "n. 结果；后果", "Consider the consequences before acting."),
    ("contribute", "/kənˈtrɪbjuːt/", "v. 贡献；促成", "Everyone can contribute to the team."),
    ("derive", "/dɪˈraɪv/", "v. 获得；源于", "We derive knowledge from practice."),
    ("distinguish", "/dɪˈstɪŋɡwɪʃ/", "v. 区分；辨别", "It is important to distinguish facts from opinions."),
    ("efficient", "/ɪˈfɪʃnt/", "adj. 高效的", "An efficient schedule saves time."),
    ("evaluate", "/ɪˈvæljueɪt/", "v. 评估；评价", "We need to evaluate the results carefully."),
]

PUBLIC_QUESTIONS = [
    {
        "qtype": "single",
        "stem": "下列哪一项是 Python 列表推导式的语法？",
        "options": {"A": "[x for x in xs]", "B": "{x for x in xs}", "C": "(x for x in xs)", "D": "list[x in xs]"},
        "answer": "A",
        "analysis": "方括号表示列表推导式，花括号为集合推导式，圆括号生成器表达式。",
        "difficulty": "easy",
        "chapter": "Python基础",
    },
    {
        "qtype": "multiple",
        "stem": "以下哪些属于关系型数据库？",
        "options": {"A": "MySQL", "B": "PostgreSQL", "C": "Redis", "D": "SQLite"},
        "answer": "A,B,D",
        "analysis": "Redis 是键值型非关系数据库，其余三项均为关系型数据库。",
        "difficulty": "easy",
        "chapter": "数据库基础",
    },
    {
        "qtype": "judge",
        "stem": "在 Django ORM 中，transaction.atomic() 可以保证内部操作要么全部提交，要么全部回滚。",
        "options": {"A": "正确", "B": "错误"},
        "answer": "A",
        "analysis": "atomic 装饰器/上下文管理器将内部数据库操作包裹在同一个事务中。",
        "difficulty": "easy",
        "chapter": "Django框架",
    },
]


class Command(BaseCommand):
    """管理命令：seed_base（可重复执行）。"""

    help = "初始化管理员/学生账号、2 本内置词书、示例题库与示例公共资料"

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        admin = self._ensure_user("admin", ADMIN_INIT_PASSWORD, "admin", "管理员")
        self._ensure_user("student", STUDENT_INIT_PASSWORD, "student", "示例同学")

        self._seed_books(admin.id)
        self._seed_questions(admin.id)
        self._seed_resources(admin.id)
        self.stdout.write(self.style.SUCCESS("seed_base 完成：账号 / 2 本内置词书 / 示例题库 / 示例公共资料已就绪"))

    def _ensure_user(self, username: str, password: str, role: str, nickname: str) -> User:
        user, created = User.objects.get_or_create(
            username=username,
            defaults={"role": role, "is_active": True, "nickname": nickname},
        )
        if created:
            user.set_password(password)
            user.save(update_fields=["password"])
        UserSetting.objects.get_or_create(user_id=user.id)
        return user

    def _seed_books(self, admin_id: int) -> None:
        for title, desc, words in [
            ("四级核心词", "大学英语四级高频词汇（内置）", CET4_WORDS),
            ("考研基础词", "考研英语基础词汇（内置）", KAOYAN_WORDS),
        ]:
            book = WordBook.objects.filter(owner_id__isnull=True, source="builtin", title=title).first()
            if book is None:
                book = WordBook.objects.create(
                    owner_id=None,
                    creator_id=admin_id,
                    title=title,
                    description=desc,
                    source="builtin",
                    edu_level="college",
                    status=1,
                )
            for sp, phon, meaning, ex in words:
                Word.objects.get_or_create(
                    book_id=book.id,
                    spelling=sp,
                    defaults={"phonetic": phon, "meaning": meaning, "example": ex},
                )

    def _seed_questions(self, admin_id: int) -> None:
        for q in PUBLIC_QUESTIONS:
            Question.objects.get_or_create(
                owner_id=None,
                stem=q["stem"],
                defaults={
                    "creator_id": admin_id,
                    "edu_level": "college",
                    "status": 1,
                    "qtype": q["qtype"],
                    "options": q["options"],
                    "answer": q["answer"],
                    "analysis": q["analysis"],
                    "difficulty": q["difficulty"],
                    "chapter": q["chapter"],
                },
            )

    def _seed_resources(self, admin_id: int) -> None:
        pub_dir = Path(settings.MEDIA_ROOT) / "public"
        pub_dir.mkdir(parents=True, exist_ok=True)
        rel_path = "public/cet4_intro.txt"
        abs_path = pub_dir / "cet4_intro.txt"
        if not abs_path.exists():
            abs_path.write_text(
                "大学英语四级考试简介（学程 StudyPath 示例公共资料）\n"
                "一、考试结构：写作、听力理解、阅读理解、翻译。\n"
                "二、备考建议：每天背诵核心词汇 30 个，每周完成一套真题。\n",
                encoding="utf-8",
            )
        size = abs_path.stat().st_size
        obj = Resource.objects.filter(owner_id__isnull=True, title="四级考试说明（示例）").first()
        if obj is None:
            Resource.objects.create(
                owner_id=None,
                creator_id=admin_id,
                course_id=None,
                category="四级资料",
                edu_level="college",
                status=1,
                title="四级考试说明（示例）",
                file_type="txt",
                file_path=rel_path,
                file_size=size,
            )
        elif obj.file_size != size:
            obj.file_size = size
            obj.save(update_fields=["file_size", "updated_at"])
