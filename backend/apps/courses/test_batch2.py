"""第二批随堂教室单测：周次/课表解析导入、课件页图与文本、批注 CRUD 与导出 PDF（含安全与越权矩阵）。"""
import importlib.util
import io
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.common.test_utils import auth_client, make_stage, make_user

from .models import Course, Resource, ResourceNote, ScheduleItem
from .timetable_parser import (
    build_timetable_template_xlsx,
    canonical_weeks,
    item_week_set,
    parse_timetable_matrix,
    parse_week_set,
    read_sheet_matrix,
)

TEMP_MEDIA = tempfile.mkdtemp(prefix="sp_b2_media_")
NEED_PDF_LIBS = all(importlib.util.find_spec(m) for m in ("fitz", "pptx", "PIL"))


def _xlsx_bytes(rows: list[list]) -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _sample_band_grid() -> list[list[str]]:
    return [
        ["学生个人课表", "学年学期：2025-2026-1", "", "", "", ""],
        ["节次/时间", "星期一", "星期二", "星期三", "星期四", "星期五"],
        [
            "第1-2节\n08:00-09:50",
            "高等数学(下)\n李教授\n1-16周\n教A101\n\n线性代数\n王老师\n1-8周\n教B202",
            "大学英语\n赵老师\n1,3-12周\n外语楼201",
            "",
            "体育3\n(乒乓球20)\n1-16周\n体育馆",
            "",
        ],
        [
            "第3-4节\n10:10-12:00",
            "体育3\n(乒乓球20)\n1-16周\n体育馆",
            "",
            "操作系统\n周老师\n1-16周\n教C301",
            "",
            "",
        ],
        ["备注：课表仅供参考", "", "", "", "", ""],
    ]


class TimetableParserTests(APITestCase):
    def test_周次集合解析与压缩边界(self):
        self.assertEqual(parse_week_set("1,3-12"), {1} | set(range(3, 13)))
        self.assertEqual(parse_week_set("1，3 - 4"), {1, 3, 4})
        self.assertEqual(parse_week_set("1"), {1})
        self.assertEqual(parse_week_set("60"), {60})
        for bad in ("", "0", "61", "5-3", "abc", "1,,2", "1-2-3"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_week_set(bad)
        self.assertEqual(canonical_weeks({1, 3, 4, 5, 12}), "1,3-5,12")
        self.assertEqual(canonical_weeks(set()), "")
        self.assertEqual(canonical_weeks(set(range(2, 61, 2))), "2-60")

    def test_排课有效周次集合优先weeks字段回退区间(self):
        self.assertEqual(item_week_set("1,3-4", 1, 16), {1, 3, 4})
        self.assertEqual(item_week_set("", 2, 4), {2, 3, 4})
        self.assertEqual(item_week_set("bad", 1, 2), {1, 2})

    def test_样例大节网格解析多课程块副标题不连续周与合并(self):
        term, rows, errs = parse_timetable_matrix(_sample_band_grid())
        self.assertEqual(term, "2025-2026-1")
        self.assertEqual(errs, [])
        by_name = {r["course_name"]: r for r in rows}
        # 周一第3-4节与第1-2节同课程不同时间不会误合并；体育课在周一1-2与周一3-4分别为1条
        pe_rows = [r for r in rows if r["course_name"] == "体育3(乒乓球20)"]
        self.assertEqual(len(pe_rows), 2)
        self.assertEqual(by_name["大学英语"]["weeks"], "1,3-12")
        self.assertEqual(by_name["大学英语"]["teacher"], "赵老师")
        # 合并验证：同课程教师同星期同时间地点的 1-8 周与 9-16 周合并成 1-16
        grid = _sample_band_grid()
        grid[2][1] = "线性代数\n王老师\n1-8周\n教B202\n\n线性代数\n王老师\n9-16周\n教B202"
        _, merged_rows, _ = parse_timetable_matrix(grid)
        la = [r for r in merged_rows if r["course_name"] == "线性代数"]
        self.assertEqual(len(la), 1)
        self.assertEqual(la[0]["_wset"], set(range(1, 17)))

    def test_网格坏块进入错误明细且其余正常导入(self):
        grid = _sample_band_grid()
        grid[2][3] = "只有课程名没有周次行的课"
        term, rows, errs = parse_timetable_matrix(grid)
        self.assertEqual(term, "2025-2026-1")
        self.assertEqual(len(errs), 1)
        self.assertEqual(errs[0]["row"], 3)
        self.assertEqual(errs[0]["weekday"], 3)
        self.assertTrue(any(r["course_name"] == "大学英语" for r in rows))

    def test_矩阵异常路径_空表无表头与超200条(self):
        with self.assertRaises(Exception):
            parse_timetable_matrix([])
        with self.assertRaises(Exception) as ctx:
            parse_timetable_matrix([["随意文本", "abc"]])
        self.assertEqual(getattr(ctx.exception, "code", 40001), 40001)
        big_grid = [
            ["课程名称", "星期", "开始时间", "结束时间", "周次"],
            *[[f"课{i}", "周一", "08:00", "09:40", "1-16"] for i in range(201)],
        ]
        with self.assertRaises(Exception) as ctx2:
            parse_timetable_matrix(big_grid)
        self.assertEqual(getattr(ctx2.exception, "code", 40001), 40001)

    def test_标准模板矩阵列映射与逐行容错(self):
        grid = [
            ["课程名称", "教师", "星期", "开始时间", "结束时间", "周次起", "周次止", "周次", "地点"],
            ["高等数学", "张老师", "星期一", "08:00", "09:50", 1, 16, "2,4-6", "教A101"],
            ["坏星期课", "李老师", "礼拜八", "08:00", "09:50", 1, 16, "", ""],
            ["时间倒挂课", "王老师", "周二", "10:00", "09:00", 1, 16, "", ""],
        ]
        term, rows, errs = parse_timetable_matrix(grid)
        self.assertIsNone(term)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["weeks"], "2,4-6")
        self.assertEqual(rows[0]["weekday"], 1)
        self.assertEqual(len(errs), 2)

    def test_xlsx读写矩阵展开合并单元格与标准模板(self):
        raw = _xlsx_bytes([
            ["课程名称", "教师", "星期", "开始时间", "结束时间", "周次起", "周次止", "地点"],
            ["信号与系统", "陈老师", "星期三", "14:00", "15:50", 1, 12, "教D101"],
        ])
        grid = read_sheet_matrix(raw, ".xlsx")
        self.assertEqual(grid[1][0], "信号与系统")
        _, rows, errs = parse_timetable_matrix(grid)
        self.assertEqual(errs, [])
        self.assertEqual(rows[0]["week_start"], 1)
        self.assertEqual(rows[0]["week_end"], 12)

        tpl_grid = read_sheet_matrix(build_timetable_template_xlsx(), ".xlsx")
        _, tpl_rows, _ = parse_timetable_matrix(tpl_grid)
        self.assertEqual(len(tpl_rows), 2)
        with self.assertRaises(Exception) as ctx:
            read_sheet_matrix(b"not a zip xlsx", ".xlsx")
        self.assertEqual(getattr(ctx.exception, "code", None), 40001)

    def test_xls分支读取xlrd单元格与合并展开及损坏拦截(self):
        fake_cell_num = mock.Mock(ctype=2, value=3.0)
        fake_cell_txt = mock.Mock(ctype=1, value="课程名称")

        def cell(r, c):
            if r == 0:
                return fake_cell_txt if c == 0 else mock.Mock(ctype=1, value="星期")
            return fake_cell_num if c == 1 else mock.Mock(ctype=0, value="")

        fake_sheet = mock.Mock(nrows=2, ncols=2, merged_cells=[(0, 1, 0, 2)], cell=cell)
        fake_wb = mock.Mock(sheets=lambda: [fake_sheet])
        fake_xlrd = mock.Mock(XL_CELL_NUMBER=2, XL_CELL_EMPTY=0, XL_CELL_BLANK=6,
                              open_workbook=mock.Mock(return_value=fake_wb))
        with mock.patch.dict("sys.modules", {"xlrd": fake_xlrd}):
            grid = read_sheet_matrix(b"fake-ole", ".xls")
            self.assertEqual(grid[0][0], "课程名称")
            self.assertEqual(grid[0][1], "课程名称")
            self.assertEqual(grid[1][1], "3")

        fake_xlrd.open_workbook.side_effect = ValueError("bad ole")
        with mock.patch.dict("sys.modules", {"xlrd": fake_xlrd}):
            with self.assertRaises(Exception) as ctx:
                read_sheet_matrix(b"broken", ".xls")
            self.assertEqual(getattr(ctx.exception, "code", None), 40001)

    @override_settings(MEDIA_ROOT=TEMP_MEDIA)
    def test_真实xls样本若环境具备xlrd则解析非空(self):
        if not importlib.util.find_spec("xlrd"):
            self.skipTest("xlrd 未安装")
        sample = Path(r"C:\Users\Lenovo\Downloads\学生个人课表_3242241073.xls")
        if not sample.exists():
            self.skipTest("用户本机样例课表不在默认路径，改用脱敏矩阵验证")
        term, rows, errs = parse_timetable_matrix(read_sheet_matrix(sample.read_bytes(), ".xls"))
        self.assertTrue(rows)


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class TimetableImportApiTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.user = make_user("tt_import_u1")
        self.client = auth_client(self.user)
        self.stage = make_stage(self.user)

    def _upload(self, raw: bytes, filename="timetable.xlsx", stage_id=None):
        data = {"file": SimpleUploadedFile(filename, raw)}
        if stage_id is not None:
            data["stage_id"] = str(stage_id)
        return self.client.post("/api/v1/schedules/import", data)

    def test_模板下载接口返回可读xlsx(self):
        r = self.client.get("/api/v1/schedules/import-template")
        self.assertEqual(r.status_code, 200)
        grid = read_sheet_matrix(b"".join(r), ".xlsx")
        self.assertEqual(grid[0][0], "课程名称")

    def test_课表导入创建课程排课与幂等及跨课程冲突与空壳清理(self):
        rows = [
            ["课程名称", "教师", "星期", "开始时间", "结束时间", "周次起", "周次止", "周次", "地点"],
            ["课程甲", "甲老师", "周一", "08:00", "09:50", 1, 16, "1-8", "A101"],
            ["课程甲", "甲老师", "周一", "08:00", "09:50", 1, 16, "9-16", "A101"],
            ["课程乙", "乙老师", "周一", "09:00", "10:50", 1, 16, "5-12", "B202"],
            ["课程丙", "丙老师", "周一", "09:00", "10:50", 1, 16, "1-4", "C303"],
        ]
        r1 = self._upload(_xlsx_bytes(rows))
        self.assertEqual(r1.status_code, 200, r1.content)
        d1 = r1.json()["data"]
        # 课程甲两段互补周次在解析期合并为 1-16；乙/丙时间重叠且周次相交判跨课程冲突并清理空壳课程
        self.assertEqual(d1["created"], 1)
        self.assertEqual(d1["courses_created"], 1)
        self.assertEqual(d1["skipped_conflict"], 2)
        self.assertEqual(d1["stage_id"], self.stage.id)
        self.assertFalse(Course.objects.filter(name__in=["课程乙", "课程丙"]).exists())
        jia = Course.objects.get(name="课程甲", stage_id=self.stage.id)
        self.assertEqual(
            list(ScheduleItem.objects.filter(course_id=jia.id).values_list("weeks", flat=True)),
            ["1-16"],
        )

        # 再次导入同一文件 → 已存在周次块幂等跳过，不重复建课或排课
        r2 = self._upload(_xlsx_bytes(rows))
        self.assertEqual(r2.status_code, 200, r2.content)
        d2 = r2.json()["data"]
        self.assertEqual(d2["created"], 0)
        self.assertEqual(d2["skipped_duplicate"], 1)
        self.assertEqual(ScheduleItem.objects.filter(course_id=jia.id).count(), 1)

    def test_导入权限与状态拦截(self):
        other = make_user("tt_other")
        other_stage = make_stage(other)
        self.assertEqual(self._upload(b"x", "a.txt").json()["code"], 41501)
        self.assertEqual(self._upload(b"x", "a.csv").status_code, 415)
        r_other = self._upload(_xlsx_bytes(build_timetable_template_rows()), stage_id=other_stage.id)
        self.assertEqual((r_other.status_code, r_other.json()["code"]), (404, 40401))

        self.stage.status = "archived"
        self.stage.save(update_fields=["status"])
        r_arch = self._upload(_xlsx_bytes(build_timetable_template_rows()), stage_id=self.stage.id)
        self.assertEqual((r_arch.status_code, r_arch.json()["code"]), (422, 42201))

        unauth = self.client.__class__()
        self.assertEqual(unauth.get("/api/v1/schedules/import-template").status_code, 401)

    def test_导入文件大小超限拦截(self):
        raw = _xlsx_bytes(build_timetable_template_rows())
        with override_settings():
            with mock.patch("apps.courses.services.TIMETABLE_MAX_BYTES", 10):
                r = self._upload(raw)
                self.assertEqual((r.status_code, r.json()["code"]), (413, 41301))

    def test_无可用当前阶段时报业务错误(self):
        from apps.stages.models import Stage

        # 仅有归档阶段且未显式指定 stage_id：get_current_stage 只找 active 阶段 → 无可导入阶段
        Stage.objects.filter(user_id=self.user.id).update(status="archived")
        r = self._upload(_xlsx_bytes(build_timetable_template_rows()))
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["code"], 40001)
        # 完全没有任何阶段的新用户
        fresh = make_user("tt_no_stage_user")
        r_fresh = auth_client(fresh).post(
            "/api/v1/schedules/import",
            {"file": SimpleUploadedFile("t.xlsx", _xlsx_bytes(build_timetable_template_rows()))},
        )
        self.assertEqual(r_fresh.json()["code"], 40001)


def build_timetable_template_rows():
    return [
        ["课程名称", "教师", "星期", "开始时间", "结束时间", "周次"],
        ["信号处理", "孙老师", "星期三", "08:00", "09:50", "1-16"],
    ]


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class CoursewareNotesApiTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.user = make_user("cw_u1")
        self.other = make_user("cw_u2")
        self.client = auth_client(self.user)
        self.other_client = auth_client(self.other)
        self.course = Course.objects.create(stage_id=make_stage(self.user).id, name="操作系统")

    def _make_pdf_resource(self, title="操作系统讲义", owner=None, pages=2) -> Resource:
        import fitz

        rel = f"resources/{title}_{Resource.objects.count()}.pdf"
        abs_p = Path(TEMP_MEDIA) / rel
        abs_p.parent.mkdir(parents=True, exist_ok=True)
        doc = fitz.open()
        for i in range(pages):
            page = doc.new_page(width=595, height=842)
            page.insert_textbox(
                fitz.Rect(40, 40, 550, 200),
                f"第{i + 1}页 进程与线程调度核心概念 scheduling",
                fontname="china-s", fontsize=16,
            )
        abs_p.write_bytes(doc.tobytes())
        doc.close()
        return Resource.objects.create(
            course_id=self.course.id,
            owner_id=self.user.id if owner is None else owner,
            title=title, file_type="pdf", file_path=rel,
            file_size=abs_p.stat().st_size, status=1, edu_level="college",
        )

    def _skip_if_missing(self):
        if not NEED_PDF_LIBS:
            self.skipTest("PyMuPDF / python-pptx / Pillow 尚未安装")

    def test_页图缓存文本提取与路径穿越防护(self):
        self._skip_if_missing()
        r = self._make_pdf_resource()
        res1 = self.client.get(f"/api/v1/resources/{r.id}/pages")
        self.assertEqual(res1.status_code, 200)
        d1 = res1.json()["data"]
        self.assertEqual(d1["page_count"], 2)
        self.assertFalse(d1["cached"])
        self.assertEqual(d1["pages"][0], {"page_no": 1, "url": f"/media/courseware_pages/{r.id}/p1.png"})
        self.assertNotIn("texts", d1)
        self.assertNotIn(TEMP_MEDIA.replace("\\", "\\\\"), res1.content.decode("utf-8", "ignore"))
        self.assertNotIn(str(Path(TEMP_MEDIA).resolve()), res1.content.decode("utf-8", "ignore"))

        d2 = self.client.get(f"/api/v1/resources/{r.id}/pages").json()["data"]
        self.assertTrue(d2["cached"])
        t1 = self.client.get(f"/api/v1/resources/{r.id}/text", {"page_no": 1})
        self.assertEqual(t1.status_code, 200)
        self.assertIn("进程与线程", t1.json()["data"]["text"])
        self.assertEqual(self.client.get(f"/api/v1/resources/{r.id}/text", {"page_no": 99}).json()["code"], 40001)
        self.assertEqual(self.client.get(f"/api/v1/resources/{r.id}/text", {"page_no": 0}).status_code, 400)

        evil = Resource.objects.create(
            owner_id=self.user.id, title="越界路径", file_type="pdf",
            file_path="../../.env", file_size=1, status=1,
        )
        r_evil = self.client.get(f"/api/v1/resources/{evil.id}/pages")
        self.assertIn(r_evil.status_code, (400, 404))
        ext_link = Resource.objects.create(
            owner_id=self.user.id, title="外链", file_type="pdf",
            file_path="https://example.com/a.pdf", file_size=0, status=1,
        )
        self.assertEqual(self.client.get(f"/api/v1/resources/{ext_link.id}/pages").status_code, 400)

        corrupt_path = Path(TEMP_MEDIA) / "resources/corrupt.pdf"
        corrupt_path.write_bytes(b"%PDF-1.4 broken content")
        corrupt = Resource.objects.create(
            owner_id=self.user.id, title="坏PDF", file_type="pdf",
            file_path="resources/corrupt.pdf", file_size=10, status=1,
        )
        self.assertEqual(self.client.get(f"/api/v1/resources/{corrupt.id}/pages").status_code, 400)
        # 资料列表批量补充 course_name 字段
        lst = self.client.get("/api/v1/resources").json()["data"]
        row = next(x for x in lst if x["id"] == r.id)
        self.assertEqual(row["course_name"], "操作系统")

    def test_批注CRUD校验边界与用户隔离(self):
        self._skip_if_missing()
        r = self._make_pdf_resource("私有批注课件")
        bad_payloads = [
            {"note_type": "highlight", "page_no": 1},
            {"note_type": "highlight", "page_no": 1, "rects": [[-0.01, 0, 0.2, 0.2]]},
            {"note_type": "highlight", "page_no": 1, "rects": [[0, 0, 1.1, 0.2]]},
            {"note_type": "highlight", "page_no": 1, "rects": [[0, 0, 0.2]]},
            {"note_type": "highlight", "page_no": 1, "rects": [[0, 0, 0.2, 0.2]], "color": "yellow"},
            {"note_type": "highlight", "page_no": 1, "rects": [[0, 0, 0.2, 0.2]], "color": "#fff"},
            {"note_type": "text", "page_no": 0, "content": "x"},
            {"note_type": "unknown", "page_no": 1, "content": "x"},
            {"note_type": "text", "page_no": 1, "content": "   "},
            {"note_type": "text", "page_no": 1, "content": "x" * 2001},
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                self.assertEqual(
                    self.client.post(f"/api/v1/resources/{r.id}/notes", payload, format="json").status_code, 400
                )

        c1 = self.client.post(f"/api/v1/resources/{r.id}/notes", {
            "note_type": "text", "page_no": 1, "content": "我的第一条中文笔记", "color": "#FDE047",
        }, format="json")
        self.assertEqual(c1.status_code, 201)
        self.assertEqual(c1.json()["data"]["color"], "#fde047")
        c2 = self.client.post(f"/api/v1/resources/{r.id}/notes", {
            "note_type": "highlight", "page_no": 2, "rects": [[0.1, 0.1, 0.4, 0.05]],
        }, format="json")
        self.assertEqual(c2.status_code, 201)

        # 他人私有课件完全不可见
        self.assertEqual(self.other_client.get(f"/api/v1/resources/{r.id}/notes").status_code, 404)
        self.assertEqual(
            self.other_client.post(f"/api/v1/resources/{r.id}/notes",
                                   {"note_type": "text", "page_no": 1, "content": "越权"}, format="json").status_code,
            404,
        )

        # 公共课件他人可见资源，但只能看到自己的批注，不能改删他人批注
        pub = self._make_pdf_resource("公共批注课件", owner=None)
        pub.owner_id = None
        pub.status = 1
        pub.save(update_fields=["owner_id", "status"])
        self.client.post(f"/api/v1/resources/{pub.id}/notes",
                         {"note_type": "text", "page_no": 1, "content": "甲的笔记"}, format="json")
        self.other_client.post(f"/api/v1/resources/{pub.id}/notes",
                               {"note_type": "text", "page_no": 1, "content": "乙的笔记"}, format="json")
        notes_a = self.client.get(f"/api/v1/resources/{pub.id}/notes").json()["data"]
        self.assertEqual(len(notes_a), 1)
        self.assertEqual(notes_a[0]["content"], "甲的笔记")
        nid_a = notes_a[0]["id"]
        self.assertEqual(
            self.other_client.patch(f"/api/v1/resource-notes/{nid_a}", {"content": "篡改"}, format="json").status_code,
            404,
        )
        self.assertEqual(self.other_client.delete(f"/api/v1/resource-notes/{nid_a}").status_code, 404)

        up = self.client.patch(f"/api/v1/resource-notes/{nid_a}", {"content": "甲改后笔记", "is_key": True}, format="json")
        self.assertEqual(up.status_code, 200)
        self.assertEqual(up.json()["data"]["content"], "甲改后笔记")
        p2 = self.client.get(f"/api/v1/resources/{r.id}/notes", {"page_no": 2}).json()["data"]
        self.assertEqual(len(p2), 1)
        self.assertEqual(p2[0]["note_type"], "highlight")
        self.assertEqual(self.client.delete(f"/api/v1/resource-notes/{p2[0]['id']}").status_code, 200)
        self.assertEqual(ResourceNote.objects.filter(resource_id=r.id).count(), 1)

    def test_导出批注PDF包含高亮对象与中文打字笔记且按用户隔离(self):
        self._skip_if_missing()
        import fitz

        r = self._make_pdf_resource("导出批注课件")
        self.client.post(f"/api/v1/resources/{r.id}/notes", {
            "note_type": "highlight", "page_no": 1, "color": "#fde047",
            "rects": [[0.06, 0.05, 0.6, 0.05]],
        }, format="json")
        self.client.post(f"/api/v1/resources/{r.id}/notes", {
            "note_type": "text", "page_no": 1, "content": "重点掌握上下文切换开销",
            "rects": [[0.1, 0.2, 0.3, 0.05]],
        }, format="json")
        # 第二用户同课件批注不应混入第一用户的导出
        pub_note_other = ResourceNote.objects.create(
            resource_id=r.id, user_id=self.other.id, page_no=1, note_type="text",
            content="其他用户的私密批注", rects=[[0.1, 0.3, 0.2, 0.05]],
        )
        self.assertIsNotNone(pub_note_other.id)

        resp = self.client.get(f"/api/v1/resources/{r.id}/annotated-pdf")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/pdf")
        raw = b"".join(resp)
        doc = fitz.open(stream=raw, filetype="pdf")
        try:
            self.assertEqual(doc.page_count, 2)
            # 批注依赖所属页面，在读取批注类型前保持页面引用。
            page = doc[0]
            annots = list(page.annots() or [])
            self.assertTrue(any(a.type[1] == "Highlight" for a in annots))
            text_p1 = page.get_text("text")
            self.assertIn("重点掌握上下文切换开销", text_p1)
            self.assertNotIn("其他用户的私密批注", text_p1)
        finally:
            doc.close()
        # 越权导他人私有课件被拒绝
        self.assertEqual(self.other_client.get(f"/api/v1/resources/{r.id}/annotated-pdf").status_code, 404)

    def test_PPTX无LibreOffice回退讲义图渲染及导出批注PDF(self):
        self._skip_if_missing()
        import fitz
        from pptx import Presentation
        from pptx.util import Inches

        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(8), Inches(1))
        box.text_frame.text = "死锁产生的四个必要条件"
        buf = io.BytesIO()
        prs.save(buf)
        rel = "resources/test_slides.pptx"
        abs_p = Path(TEMP_MEDIA) / rel
        abs_p.parent.mkdir(parents=True, exist_ok=True)
        abs_p.write_bytes(buf.getvalue())
        r = Resource.objects.create(
            course_id=self.course.id, owner_id=self.user.id, title="操作系统PPT",
            file_type="pptx", file_path=rel, file_size=abs_p.stat().st_size, status=1,
        )
        with mock.patch("apps.courses.courseware._find_soffice", return_value=None):
            p1 = self.client.get(f"/api/v1/resources/{r.id}/pages").json()["data"]
            self.assertEqual(p1["page_count"], 1)
            t = self.client.get(f"/api/v1/resources/{r.id}/text", {"page_no": 1}).json()["data"]["text"]
            self.assertIn("死锁", t)

        self.client.post(f"/api/v1/resources/{r.id}/notes", {
            "note_type": "highlight", "page_no": 1, "rects": [[0.04, 0.07, 0.5, 0.1]],
        }, format="json")
        out = self.client.get(f"/api/v1/resources/{r.id}/annotated-pdf")
        self.assertEqual(out.status_code, 200)
        doc = fitz.open(stream=b"".join(out), filetype="pdf")
        try:
            self.assertEqual(doc.page_count, 1)
            self.assertTrue(any(a.type[1] == "Highlight" for a in (doc[0].annots() or [])))
        finally:
            doc.close()

    def test_旧版ppt无LibreOffice给出明确提示(self):
        self._skip_if_missing()
        rel = "resources/legacy.ppt"
        abs_p = Path(TEMP_MEDIA) / rel
        abs_p.parent.mkdir(parents=True, exist_ok=True)
        abs_p.write_bytes(b"old ppt placeholder")
        r = Resource.objects.create(
            owner_id=self.user.id, title="旧PPT", file_type="ppt",
            file_path=rel, file_size=20, status=1,
        )
        with mock.patch("apps.courses.courseware._find_soffice", return_value=None):
            resp = self.client.get(f"/api/v1/resources/{r.id}/pages")
            self.assertEqual(resp.status_code, 400)
            self.assertIn("LibreOffice", resp.json()["message"])
