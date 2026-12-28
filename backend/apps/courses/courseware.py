"""课件页图渲染、页文本提取缓存与带批注 PDF 合成（支持 PDF 与 PPT/PPTX）。"""
import io
import json
import logging
import os
import shutil
import subprocess
import threading
import uuid
from pathlib import Path

from django.conf import settings

from apps.common.exceptions import NotFoundError, ValidationError

log = logging.getLogger("studypath")

MAX_COURSEWARE_EDGE_PX = 1600
MAX_PAGE_TEXT_CHARS = 40000
RENDER_DPI = 110
SOFFICE_TIMEOUT_SECONDS = 120
DEFAULT_FONT_SIZE_RATIO = 85
_LOCKS: dict[int, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()
_FONT_CACHE = {}


def _media_root() -> Path:
    return Path(settings.MEDIA_ROOT).resolve()


def _source_path(resource) -> Path:
    if not resource.file_path or resource.file_path.startswith("http"):
        raise ValidationError("外部链接资源不支持本地页图预览，请直接访问原链接")
    root = _media_root()
    p = (root / resource.file_path.lstrip("/\\")).resolve()
    if not p.is_relative_to(root) or not p.exists():
        raise NotFoundError("课件源文件不存在或路径无效")
    return p


def _cache_dir(resource_id: int) -> Path:
    return _media_root() / "courseware_pages" / str(resource_id)


def _lock_for(resource_id: int) -> threading.Lock:
    with _LOCKS_GUARD:
        if resource_id not in _LOCKS:
            _LOCKS[resource_id] = threading.Lock()
        return _LOCKS[resource_id]


def _signature(resource) -> str:
    return f"{resource.file_path}|{resource.file_size}|{resource.updated_at.isoformat()}"


def _read_cache(resource, sig: str) -> dict | None:
    cdir = _cache_dir(resource.id)
    meta_path = cdir / "meta.json"
    if not meta_path.exists():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if meta.get("signature") != sig or not meta.get("page_count"):
        return None
    count = int(meta["page_count"])
    if not all((cdir / f"p{i}.png").exists() for i in range(1, count + 1)):
        return None
    return {
        "page_count": count,
        "cached": True,
        "texts": meta.get("texts") or [""] * count,
        "pages": [
            {"page_no": i, "url": f"/media/courseware_pages/{resource.id}/p{i}.png"}
            for i in range(1, count + 1)
        ],
    }


def _find_soffice() -> str | None:
    configured = getattr(settings, "LIBREOFFICE_PATH", "") or ""
    if configured and Path(configured).exists():
        return str(configured)
    return shutil.which("soffice")


def _render_pdf_to_dir(pdf_path: Path, out_dir: Path) -> list[str]:
    try:
        import fitz
    except ImportError as exc:
        from apps.common.exceptions import ServiceError

        raise ServiceError("PDF 处理组件 PyMuPDF 尚未安装，请先安装 requirements.txt") from exc
    texts: list[str] = []
    try:
        doc = fitz.open(str(pdf_path))
        try:
            if doc.page_count < 1:
                raise ValidationError("PDF 没有可解析的页面")
            for i in range(1, doc.page_count + 1):
                page = doc[i - 1]
                longest = max(float(page.rect.width), float(page.rect.height), 1.0)
                zoom = min(RENDER_DPI / 72.0, MAX_COURSEWARE_EDGE_PX / longest)
                pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                pix.save(str(out_dir / f"p{i}.png"))
                texts.append((page.get_text("text") or "")[:MAX_PAGE_TEXT_CHARS])
        finally:
            doc.close()
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError("PDF 文件损坏或无法解析，请下载原文件查看") from exc
    return texts


def _load_pil_font(size_px: int):
    from PIL import ImageFont

    if size_px in _FONT_CACHE:
        return _FONT_CACHE[size_px]
    candidates = [
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    ]
    fnt = None
    for fp in candidates:
        if Path(fp).exists():
            try:
                fnt = ImageFont.truetype(fp, size_px)
                break
            except OSError:
                continue
    if fnt is None:
        try:
            fnt = ImageFont.load_default(size=size_px)
        except TypeError:
            fnt = ImageFont.load_default()
    _FONT_CACHE[size_px] = fnt
    return fnt


def _wrap_text(draw, text: str, fnt, max_width: int) -> list[str]:
    """按像素宽度对中英混排文本折行。"""
    lines: list[str] = []
    for raw_para in (text or "").splitlines() or [""]:
        para = raw_para.strip()
        if not para:
            continue
        current = ""
        for ch in para:
            candidate = current + ch
            if current and draw.textlength(candidate, font=fnt) > max_width:
                lines.append(current)
                current = ch
            else:
                current = candidate
        if current:
            lines.append(current)
    return lines or [""]


def _draw_shape_text(canvas, shape, x0: int, y0: int, w: int, h: int, scale: float, height: int) -> str:
    from PIL import ImageDraw

    raw_text = (shape.text_frame.text or "").strip()
    if not raw_text:
        return ""
    draw = ImageDraw.Draw(canvas)
    cur_y = max(y0 + 2, 0)
    for para in shape.text_frame.paragraphs:
        p_text = "".join(r.text for r in para.runs) or (para.text or "")
        if not p_text.strip():
            continue
        pt_size = next((r.font.size.pt for r in para.runs if r.font.size), 16)
        size_px = max(12, min(44, int(float(pt_size) * 12700 * scale)))
        fnt = _load_pil_font(size_px)
        color_hex = "#1e293b"
        try:
            rgb = para.runs[0].font.color.rgb if para.runs else None
            if rgb is not None:
                color_hex = f"#{rgb}"
        except Exception:
            color_hex = "#1e293b"
        for line in _wrap_text(draw, p_text, fnt, max(w - 8, 40)):
            if cur_y > min(y0 + max(h, size_px * 2), height - 4):
                break
            draw.text((max(x0 + 4, 2), cur_y), line, font=fnt, fill=color_hex)
            cur_y += int(size_px * 1.32)
    return raw_text


def _render_pptx_to_dir(src: Path, out_dir: Path) -> list[str]:
    """纯 Python PPTX 讲义页图：按文本框与图片原位置绘制到 1280px 宽画布。"""
    from PIL import Image
    from pptx import Presentation

    try:
        prs = Presentation(str(src))
    except Exception as exc:
        raise ValidationError("PPTX 文件损坏或无法解析，请下载原文件查看") from exc
    slide_w = int(prs.slide_width or 9144000)
    slide_h = int(prs.slide_height or 5143500)
    width = 1280
    scale = width / max(slide_w, 1)
    height = max(int(slide_h * scale), 200)
    texts: list[str] = []
    for idx, slide in enumerate(prs.slides, 1):
        bg_hex = "#ffffff"
        try:
            if slide.background.fill.type == 1 and slide.background.fill.fore_color.rgb:
                bg_hex = f"#{slide.background.fill.fore_color.rgb}"
        except Exception:
            bg_hex = "#ffffff"
        canvas = Image.new("RGB", (width, height), bg_hex)
        page_lines: list[str] = []
        for shape in slide.shapes:
            x0 = int((getattr(shape, "left", 0) or 0) * scale)
            y0 = int((getattr(shape, "top", 0) or 0) * scale)
            w = max(int((getattr(shape, "width", 0) or 0) * scale), 10)
            h = max(int((getattr(shape, "height", 0) or 0) * scale), 10)
            try:
                blob = shape.image.blob
            except Exception:
                blob = None
            if blob:
                try:
                    pic = Image.open(io.BytesIO(blob)).convert("RGBA")
                    pic.thumbnail((w, h))
                    canvas.paste(pic, (max(x0, 0), max(y0, 0)), pic)
                except (OSError, ValueError) as exc:
                    log.warning("pptx 内嵌图片跳过 resource_slide=%s: %s", idx, exc)
                continue
            if getattr(shape, "has_text_frame", False):
                drawn = _draw_shape_text(canvas, shape, x0, y0, w, h, scale, height)
                if drawn:
                    page_lines.append(drawn)
        canvas.save(str(out_dir / f"p{idx}.png"), format="PNG")
        texts.append("\n".join(page_lines)[:MAX_PAGE_TEXT_CHARS])
    if not texts:
        raise ValidationError("PPT 文件中没有幻灯片页面")
    return texts


def get_or_build_pages(resource) -> dict:
    """懒生成并缓存页图与页文本；返回含 pages/url、page_count、cached 与内部 texts 的字典。"""
    sig = _signature(resource)
    lock = _lock_for(resource.id)
    with lock:
        cached = _read_cache(resource, sig)
        if cached is not None:
            return cached
        src = _source_path(resource)
        cdir = _cache_dir(resource.id)
        cdir.parent.mkdir(parents=True, exist_ok=True)
        tmp_dir = cdir.parent / f".tmp_{resource.id}_{uuid.uuid4().hex[:8]}"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        try:
            ext = (resource.file_type or "").lower()
            if ext == "pdf":
                texts = _render_pdf_to_dir(src, tmp_dir)
            elif ext in ("ppt", "pptx"):
                soffice = _find_soffice()
                if soffice:
                    proc = subprocess.run(
                        [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(tmp_dir), str(src)],
                        shell=False, timeout=SOFFICE_TIMEOUT_SECONDS, capture_output=True, check=False,
                    )
                    pdf_out = tmp_dir / (src.stem + ".pdf")
                    if proc.returncode != 0 or not pdf_out.exists():
                        raise ValidationError("PPT 转 PDF 失败，请重试或下载原文件查看")
                    texts = _render_pdf_to_dir(pdf_out, tmp_dir)
                    pdf_out.unlink(missing_ok=True)
                elif ext == "pptx":
                    texts = _render_pptx_to_dir(src, tmp_dir)
                else:
                    raise ValidationError("旧版 .ppt 需要 LibreOffice 支持才能在线预览；请另存为 .pptx 或 PDF 后上传（原文件可下载）")
            else:
                raise ValidationError("该格式暂不支持页图预览，请下载查看")

            cdir.mkdir(parents=True, exist_ok=True)
            count = len(texts)
            for old in cdir.glob("p*.png"):
                old.unlink(missing_ok=True)
            for i in range(1, count + 1):
                os.replace(str(tmp_dir / f"p{i}.png"), str(cdir / f"p{i}.png"))
            meta = {"signature": sig, "page_count": count, "texts": texts}
            meta_tmp = cdir / "meta.json.tmp"
            meta_tmp.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            os.replace(str(meta_tmp), str(cdir / "meta.json"))
            return {
                "page_count": count,
                "cached": False,
                "texts": texts,
                "pages": [
                    {"page_no": i, "url": f"/media/courseware_pages/{resource.id}/p{i}.png"}
                    for i in range(1, count + 1)
                ],
            }
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)


def get_page_text(resource, page_no: int) -> str:
    """取指定页文本（自动走页图缓存）。"""
    data = get_or_build_pages(resource)
    texts = data["texts"]
    if page_no < 1 or page_no > data["page_count"]:
        raise ValidationError(f"页码超出课件范围（共 {data['page_count']} 页）")
    return texts[page_no - 1]


def get_resource_text(resource, max_chars: int = 12000) -> str:
    """拼接课件页文本用于 AI 上下文并限制总字符预算。"""
    data = get_or_build_pages(resource)
    parts = []
    budget = max_chars
    for idx, txt in enumerate(data["texts"], 1):
        if budget <= 0:
            break
        seg = f"【第 {idx} 页】\n{txt.strip()}"
        if len(seg) > budget:
            seg = seg[:budget]
        parts.append(seg)
        budget -= len(seg) + 2
    return "\n\n".join(parts)


def _hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
    raw = (hex_color or "").lstrip("#")
    if len(raw) != 6:
        return (0.99, 0.85, 0.2)
    try:
        return tuple(int(raw[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    except ValueError:
        return (0.99, 0.85, 0.2)


def _insert_cjk_textbox(page, rect, text: str, font_size: float) -> None:
    """写入中文文本框：优先 PyMuPDF 内置 CJK 字体 china-s，并自动微调字号确保放得下。"""
    size = font_size
    for _ in range(4):
        try:
            rc = page.insert_textbox(
                rect, text[:600], fontname="china-s", fontsize=size,
                color=(0.08, 0.15, 0.25), align=0, overlay=True,
            )
            if rc >= 0:
                return
        except Exception:
            try:
                rc = page.insert_textbox(rect, text[:600], fontsize=size, overlay=True)
                if rc >= 0:
                    return
            except Exception:
                pass
        size = max(6.0, size - 1.5)
    page.insert_textbox(rect, text[:400], fontsize=size, overlay=True)


def _open_base_doc(resource):
    import fitz

    ext = (resource.file_type or "").lower()
    if ext == "pdf":
        src = _source_path(resource)
        try:
            return fitz.open(str(src))
        except Exception as exc:
            raise ValidationError("PDF 源文件损坏，无法生成批注 PDF") from exc
    if ext in ("pptx", "ppt"):
        data = get_or_build_pages(resource)
        doc = fitz.open()
        cdir = _cache_dir(resource.id)
        for i in range(1, data["page_count"] + 1):
            png = cdir / f"p{i}.png"
            pix = fitz.Pixmap(str(png))
            page = doc.new_page(width=pix.width, height=pix.height)
            page.insert_image(page.rect, filename=str(png))
        return doc
    raise ValidationError("该文件格式不支持合成批注 PDF")


def _valid_rects(fitz, rects, w: float, h: float) -> list:
    valid_rects = []
    for r in (rects if isinstance(rects, list) else [])[:20]:
        if not isinstance(r, (list, tuple)) or len(r) != 4:
            continue
        x, y, rw, rh = (float(v) for v in r)
        rect = fitz.Rect(
            max(0.0, x * w), max(0.0, y * h),
            min(w, (x + rw) * w), min(h, (y + rh) * h),
        )
        if rect.width > 1 and rect.height > 1:
            valid_rects.append(rect)
    return valid_rects


def _draw_note_on_page(page, fitz, note, font_size: float) -> None:
    w, h = float(page.rect.width), float(page.rect.height)
    valid_rects = _valid_rects(fitz, note.rects, w, h)
    if note.note_type == "highlight" and valid_rects:
        try:
            annot = page.add_highlight_annot(valid_rects)
            annot.set_colors(stroke=_hex_to_rgb(note.color))
            annot.update(opacity=0.38)
        except Exception:
            for rect in valid_rects:
                page.draw_rect(rect, color=None, fill=_hex_to_rgb(note.color), fill_opacity=0.3, overlay=True)
    elif note.note_type == "text" and (note.content or "").strip():
        first = valid_rects[0] if valid_rects else fitz.Rect(w * 0.05, h * 0.08, w * 0.05, h * 0.08)
        x0 = max(w * 0.01, min(first.x0, w * 0.55))
        y0 = max(h * 0.01, min(first.y0, h * 0.9))
        lines_est = max(1, len(note.content) // 26 + note.content.count("\n") + 1)
        box_h = max(h * 0.05, font_size * (lines_est + 1) * 1.4)
        box = fitz.Rect(x0, y0, min(x0 + w * 0.44, w - 8), min(y0 + box_h, h - 8))
        page.draw_rect(
            box, color=(0.85, 0.68, 0.2), fill=(1.0, 0.98, 0.84),
            width=0.6, fill_opacity=0.9, overlay=True,
        )
        inner = fitz.Rect(box.x0 + 4, box.y0 + 3, box.x1 - 4, box.y1 - 2)
        _insert_cjk_textbox(page, inner, note.content.strip(), font_size)
        try:
            page.add_text_annot(fitz.Point(box.x0, min(box.y1 + 4, h - 6)), note.content[:1000])
        except Exception as exc:
            log.warning("pdf 文本批注对象写入跳过 note=%s: %s", getattr(note, "id", "-"), exc)


def build_annotated_pdf(resource, notes: list) -> bytes:
    """把用户批注合成为带高亮对象与可见中文笔记的 PDF 字节流。"""
    import fitz

    doc = _open_base_doc(resource)
    try:
        by_page: dict[int, list] = {}
        for n in notes:
            by_page.setdefault(int(n.page_no), []).append(n)
        for page_no, items in by_page.items():
            if page_no < 1 or page_no > doc.page_count:
                continue
            page = doc[page_no - 1]
            font_size = max(9.0, min(13.0, float(page.rect.width) / DEFAULT_FONT_SIZE_RATIO))
            for note in items:
                _draw_note_on_page(page, fitz, note, font_size)
        return doc.tobytes(garbage=4, deflate=True)
    finally:
        doc.close()
