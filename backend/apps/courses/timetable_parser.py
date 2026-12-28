"""课表解析：支持学校「星期×大节」网格格式与标准模板格式（.xls / .xlsx）。"""
import io
import re
from datetime import date, datetime, time

from apps.common.exceptions import ServiceError, ValidationError

MIN_WEEK = 1
MAX_WEEK = 60
MAX_PARSE_ROWS = 200
MAX_SHEET_ROWS = 205
MAX_SHEET_COLS = 40
MAX_MERGED_ROWS = 12

WEEKDAY_CHARS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7, "天": 7}
WEEKDAY_RE = re.compile(r"^(?:星期|周)([一二三四五六日天1-7])$")
TIME_RANGE_RE = re.compile(r"(\d{1,2}:\d{2})\s*[-–—~]\s*(\d{1,2}:\d{2})")
HHMM_RE = re.compile(r"^\d{1,2}:\d{2}(?::\d{2})?$")
WEEK_LINE_RE = re.compile(r"^([\d,，\-\s]+)\s*\(\s*\[?\s*周\]?\s*\)\s*(?:\[([\d\-\s]+)节\])?$")
TERM_RE = re.compile(r"\d{4}\s*-\s*\d{4}\s*-\s*\d")


def parse_week_set(expr: str) -> set[int]:
    """把 '1,3-12' 解析成 {1,3,...,12} 整数集合（限制 1~60 周）。"""
    text = (expr or "").strip().replace("，", ",").replace("—", "-").replace("–", "-").replace("~", "-").replace(" ", "")
    if not text:
        raise ValueError("周次表达式为空")
    result: set[int] = set()
    for part in text.split(","):
        if not part:
            raise ValueError(f"周次片段为空：{expr}")
        if "-" in part:
            bits = part.split("-")
            if len(bits) != 2 or not all(b.isdigit() for b in bits):
                raise ValueError(f"周次区间格式不正确：{part}")
            a, b = int(bits[0]), int(bits[1])
        else:
            if not part.isdigit():
                raise ValueError(f"周次格式不正确：{part}")
            a = b = int(part)
        if a < MIN_WEEK or b > MAX_WEEK or a > b:
            raise ValueError(f"周次超出 {MIN_WEEK}~{MAX_WEEK} 范围：{part}")
        result.update(range(a, b + 1))
    if not result:
        raise ValueError("周次集合为空")
    return result


def canonical_weeks(wset: set[int]) -> str:
    """把周次集合压缩为 '1,3-12' 紧凑格式（超长时回退最小-最大区间保证 ≤64 字符）。"""
    if not wset:
        return ""
    nums = sorted(wset)
    parts = []
    start = prev = nums[0]
    for n in nums[1:]:
        if n == prev + 1:
            prev = n
            continue
        parts.append(str(start) if start == prev else f"{start}-{prev}")
        start = prev = n
    parts.append(str(start) if start == prev else f"{start}-{prev}")
    text = ",".join(parts)
    if len(text) > 64:
        return f"{nums[0]}-{nums[-1]}"
    return text


def item_week_set(weeks: str, week_start: int, week_end: int) -> set[int]:
    """读取排课条目的有效周次集合：优先精确 weeks 字符串，缺失回退连续区间。"""
    if weeks:
        try:
            return parse_week_set(weeks)
        except ValueError:
            pass
    return set(range(max(MIN_WEEK, int(week_start)), min(MAX_WEEK, int(week_end)) + 1))


def _cell_text(value) -> str:
    """把 Excel 单元格值统一转为字符串（时间转 HH:MM、整数去 .0、保留内部换行）。"""
    if value is None:
        return ""
    if isinstance(value, (datetime, time)):
        return value.strftime("%H:%M")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else str(value)
    return str(value).replace("\r\n", "\n").replace("\r", "\n").strip()


def _fill_merged(grid: list[list[str]], ranges) -> None:
    for rlo, rhi, clo, chi in ranges:
        if rlo >= len(grid):
            continue
        top = grid[rlo][clo] if clo < len(grid[rlo]) else ""
        for r in range(rlo, min(rhi, len(grid))):
            for c in range(clo, min(chi, len(grid[r]))):
                grid[r][c] = top


def read_sheet_matrix(raw: bytes, ext: str) -> list[list[str]]:
    """读取 .xls / .xlsx 首个非空 sheet 为二维字符串矩阵并展开合并单元格。"""
    ext = (ext or "").lower()
    if ext == ".xls":
        try:
            import xlrd
        except ImportError as exc:
            raise ServiceError("解析 .xls 所需的 xlrd 尚未安装，请先安装 requirements.txt") from exc
        try:
            wb = xlrd.open_workbook(file_contents=raw)
            sheets = [s for s in wb.sheets() if s.nrows > 0]
            if not sheets:
                raise ValidationError("Excel 中没有工作表数据")
            sh = sheets[0]
            nrows, ncols = min(sh.nrows, MAX_SHEET_ROWS), min(sh.ncols, MAX_SHEET_COLS)
            grid = []
            for r in range(nrows):
                row = []
                for c in range(ncols):
                    cell = sh.cell(r, c)
                    if cell.ctype == xlrd.XL_CELL_NUMBER:
                        row.append(_cell_text(cell.value))
                    elif cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                        row.append("")
                    else:
                        row.append(_cell_text(cell.value))
                grid.append(row)
            _fill_merged(grid, [(rlo, min(rhi, nrows), clo, min(chi, ncols)) for rlo, rhi, clo, chi in sh.merged_cells])
            return grid
        except ValidationError:
            raise
        except Exception as exc:
            raise ValidationError("无法读取 .xls 文件，请确认文件未损坏且确为 Excel 格式") from exc
    if ext == ".xlsx":
        try:
            from openpyxl import load_workbook
        except ImportError as exc:
            raise ServiceError("解析 .xlsx 所需的 openpyxl 尚未安装，请先安装 requirements.txt") from exc
        try:
            wb = load_workbook(io.BytesIO(raw), data_only=True, read_only=False)
            try:
                ws = wb.worksheets[0]
                rows = list(ws.iter_rows(values_only=True, max_row=MAX_SHEET_ROWS, max_col=MAX_SHEET_COLS))
                grid = [[_cell_text(c) for c in (row or ())] for row in rows]
                ranges = []
                for rng in ws.merged_cells.ranges:
                    ranges.append((rng.min_row - 1, rng.max_row, rng.min_col - 1, rng.max_col))
                _fill_merged(grid, ranges)
            finally:
                wb.close()
            if not any(any(r) for r in grid):
                raise ValidationError("Excel 中没有工作表数据")
            return grid
        except ValidationError:
            raise
        except Exception as exc:
            raise ValidationError("无法读取 .xlsx 文件，请确认文件未损坏且确为 Excel 格式") from exc
    raise ValidationError("仅支持 .xls 或 .xlsx 课表文件")


def _parse_weekday(val: str) -> int | None:
    text = (val or "").strip()
    m = WEEKDAY_RE.match(text)
    if m:
        token = m.group(1)
        return int(token) if token.isdigit() else WEEKDAY_CHARS[token]
    if text.isdigit() and 1 <= int(text) <= 7:
        return int(text)
    return None


def _norm_hhmm(text: str) -> str:
    t = (text or "").strip()
    if not HHMM_RE.match(t):
        raise ValueError(f"时间格式应为 HH:MM，实际：{text}")
    parts = t.split(":")
    hh, mm = int(parts[0]), int(parts[1])
    if hh > 23 or mm > 59:
        raise ValueError(f"时间超出范围：{text}")
    return f"{hh:02d}:{mm:02d}"


def _norm_course_block(raw_lines: list[str], weekday: int, start: str, end: str, row_no: int) -> dict:
    """解析单个课程块：课程名(+副标题)、教师、周次表达式、地点。"""
    lines = [ln.strip() for ln in raw_lines if ln and ln.strip()]
    wi = next((i for i, ln in enumerate(lines) if WEEK_LINE_RE.match(ln)), -1)
    if wi < 0:
        wi = next(
            (i for i, ln in enumerate(lines) if "周" in ln and re.search(r"\d", ln) and not ln.startswith("【")),
            -1,
        )
    if wi < 0:
        raise ValueError(f"未找到周次行：{' / '.join(lines)[:60]}")
    week_match = re.search(r"([\d,，\-]+)", lines[wi])
    if not week_match:
        raise ValueError(f"周次行缺少数字：{lines[wi]}")
    wset = parse_week_set(week_match.group(1))
    pre = lines[:wi]
    if not pre:
        raise ValueError("周次行前缺少课程名称")
    if len(pre) >= 2 and not pre[-1].startswith(("(", "（")):
        teacher = pre[-1][:64]
        course_name = "".join(pre[:-1])[:100]
    else:
        teacher = ""
        course_name = "".join(pre)[:100]
    if not course_name:
        raise ValueError("课程名称为空")
    location = " ".join(lines[wi + 1:])[:100]
    return {
        "course_name": course_name,
        "teacher": teacher,
        "weekday": weekday,
        "start_time": start,
        "end_time": end,
        "week_start": min(wset),
        "week_end": max(wset),
        "weeks": canonical_weeks(wset),
        "location": location,
        "_wset": wset,
        "_row": row_no,
    }


def _merge_candidates(candidates: list[dict]) -> list[dict]:
    """合并课程名/教师/星期/时间/地点相同的周次块，周次集合取并集。"""
    grouped: dict[tuple, dict] = {}
    for item in candidates:
        key = (
            item["course_name"], item["teacher"], item["weekday"],
            item["start_time"], item["end_time"], item["location"],
        )
        if key not in grouped:
            grouped[key] = dict(item, _wset=set(item["_wset"]))
        else:
            grouped[key]["_wset"] |= item["_wset"]
            grouped[key]["_row"] = min(grouped[key]["_row"], item["_row"])
    merged = []
    for item in grouped.values():
        wset = item["_wset"]
        item["week_start"] = min(wset)
        item["week_end"] = max(wset)
        item["weeks"] = canonical_weeks(wset)
        merged.append(item)
    merged.sort(key=lambda x: (x["weekday"], x["start_time"], x["_row"], x["course_name"]))
    if not merged:
        raise ValidationError("未从课表文件中解析到有效排课，请检查文件或下载标准模板")
    if len(merged) > MAX_PARSE_ROWS:
        raise ValidationError(f"单次最多解析导入 {MAX_PARSE_ROWS} 条排课")
    return merged


def _find_template_header(grid: list[list[str]]) -> int:
    for r in range(min(8, len(grid))):
        cells = [c.strip() for c in grid[r]]
        has_name = any(c in ("课程名称", "课程名") for c in cells)
        has_day = any(c == "星期" for c in cells)
        if has_name and has_day:
            return r
    return -1


def _parse_template(grid: list[list[str]], header_row: int) -> tuple[str | None, list[dict], list[dict]]:
    header = [c.strip() for c in grid[header_row]]
    col_map = {}
    aliases = {
        "name": ("课程名称", "课程名"),
        "teacher": ("教师", "授课教师"),
        "weekday": ("星期", "星期几"),
        "start": ("开始时间", "上课时间"),
        "end": ("结束时间", "下课时间"),
        "ws": ("周次起", "起始周"),
        "we": ("周次止", "结束周"),
        "weeks": ("周次", "周次说明"),
        "location": ("地点", "教室", "上课地点"),
    }
    for field, names in aliases.items():
        for idx, label in enumerate(header):
            if label in names:
                col_map[field] = idx
                break
    candidates: list[dict] = []
    errors: list[dict] = []
    for r in range(header_row + 1, len(grid)):
        row = grid[r]
        if not any((c or "").strip() for c in row):
            continue
        try:
            def get(key: str) -> str:
                idx = col_map.get(key)
                return row[idx].strip() if idx is not None and idx < len(row) else ""

            name = get("name")[:100]
            if not name:
                raise ValueError("课程名称不能为空")
            weekday = _parse_weekday(get("weekday"))
            if weekday is None:
                raise ValueError(f"星期格式不正确：{get('weekday')}")
            start, end = _norm_hhmm(get("start")), _norm_hhmm(get("end"))
            if start >= end:
                raise ValueError("开始时间必须早于结束时间")
            if get("weeks"):
                wset = parse_week_set(get("weeks"))
            else:
                ws = int(get("ws")) if get("ws") else 1
                we = int(get("we")) if get("we") else 16
                wset = parse_week_set(f"{ws}-{we}" if ws != we else str(ws))
            candidates.append({
                "course_name": name, "teacher": get("teacher")[:64],
                "weekday": weekday, "start_time": start, "end_time": end,
                "week_start": min(wset), "week_end": max(wset),
                "weeks": canonical_weeks(wset), "location": get("location")[:100],
                "_wset": wset, "_row": r + 1,
            })
        except (ValueError, IndexError) as exc:
            errors.append({"row": r + 1, "weekday": 0, "reason": str(exc)})
    return None, _merge_candidates(candidates), errors


def _parse_band_grid(grid: list[list[str]]) -> tuple[str | None, list[dict], list[dict]]:
    header_row, weekday_cols = -1, {}
    for r in range(min(MAX_MERGED_ROWS, len(grid))):
        cols = {}
        for c, val in enumerate(grid[r]):
            wd = _parse_weekday(val)
            if wd is not None:
                cols[c] = wd
        if len(cols) >= 3:
            header_row, weekday_cols = r, cols
            break
    if header_row < 0:
        raise ValidationError("未识别到课表星期表头，请上传学校导出的课表或下载标准模板")

    term_text = None
    for r in range(header_row):
        m = TERM_RE.search(" ".join(grid[r]))
        if m:
            term_text = m.group(0).replace(" ", "")
            break

    min_day_col = min(weekday_cols)
    band_col = 0 if 0 not in weekday_cols else max(min_day_col - 1, 0)
    candidates: list[dict] = []
    errors: list[dict] = []
    for r in range(header_row + 1, len(grid)):
        band_label = grid[r][band_col] if band_col < len(grid[r]) else ""
        tm = TIME_RANGE_RE.search(band_label)
        if not tm:
            continue  # 跳过底部备注行等无时间段标签的行
        start, end = tm.group(1), tm.group(2)
        if start >= end:
            continue
        for col, weekday in weekday_cols.items():
            cell_text = (grid[r][col] if col < len(grid[r]) else "").strip()
            if not cell_text:
                continue
            blocks = re.split(r"\n\s*\n", cell_text)
            for block in blocks:
                if not block.strip():
                    continue
                try:
                    candidates.append(_norm_course_block(block.splitlines(), weekday, start, end, r + 1))
                except ValueError as exc:
                    errors.append({"row": r + 1, "weekday": weekday, "reason": str(exc)})
    return term_text, _merge_candidates(candidates), errors


def parse_timetable_matrix(grid: list[list[str]]) -> tuple[str | None, list[dict], list[dict]]:
    """自动识别标准模板或学校大节网格，返回 (term_text, candidates, parse_errors)。"""
    if not grid or not any(any(row) for row in grid):
        raise ValidationError("课表文件内容为空")
    tr = _find_template_header(grid)
    if tr >= 0:
        return _parse_template(grid, tr)
    return _parse_band_grid(grid)


def build_timetable_template_xlsx() -> bytes:
    """生成标准课表导入模板 .xlsx 字节流。"""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "课表导入模板"
    ws.append(["课程名称", "教师", "星期", "开始时间", "结束时间", "周次起", "周次止", "周次", "地点"])
    ws.append(["高等数学(下)", "张老师", "星期一", "08:00", "09:50", 1, 16, "1-16", "教A101"])
    ws.append(["大学英语", "李老师", "星期三", "10:10", "12:00", 1, 16, "1-16", "外语楼201"])
    for col in "ABCDEFGHI":
        ws.column_dimensions[col].width = 14
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
