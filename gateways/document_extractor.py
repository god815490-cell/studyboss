"""Trích xuất văn bản an toàn từ PDF, DOCX, TXT, MD (chống ZIP/XML Bomb)."""

import io
import logging
import math
import re
import zipfile
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.interfaces import DocumentExtractor

try:
    import defusedxml.ElementTree as SafeET
except ImportError:
    import xml.etree.ElementTree as SafeET

logger = logging.getLogger("studyboss.extractor")

ALLOWED_EXTENSIONS = {"pdf", "docx", "txt", "md"}
MAX_PDF_PAGES_ANALYZED = 150
MAX_AI_TEXT_CHARS = 48_000
MAX_DOCX_XML_BYTES = 20 * 1024 * 1024  # Chặn ZIP Bomb khi bung nén word/document.xml (> 20 MB)

SAMPLE_MARK_MIDDLE = "\n\n[... Lược bớt — chuyển tới PHẦN GIỮA tài liệu ...]\n\n"
SAMPLE_MARK_TAIL = "\n\n[... Lược bớt — chuyển tới PHẦN CUỐI tài liệu ...]\n\n"

MIN_DYNAMIC_CHAPTERS = 2
MAX_DYNAMIC_CHAPTERS = 20

_PAGE_MARKER_RE = re.compile(r"\[Trang\s+(\d+)\]", re.IGNORECASE)
_CHAPTER_HEADING_RE = re.compile(
    r"^\s*(?:#{1,2}\s+)?(?:(chương|chapter|phần|part|bài|unit|module|chủ\s*đề|topic|lesson)\s*"
    r"(\d+|[IVXLCDM]+)\s*[:.\-–—]?\s*(.*))$",
    re.IGNORECASE,
)
_MD_HEADING_RE = re.compile(r"^\s*#{1,2}\s+(.+)$")
_TOC_DOT_LEADER_RE = re.compile(r"(?:\.{4,}|…{2,})\s*\d+\s*$")
_FRONT_MATTER_RE = re.compile(
    r"^(?:mục\s+lục|table\s+of\s+contents|contents|lời\s+nói\s+đầu|lời\s+mở\s+đầu|"
    r"preface|foreword|cover|trang\s+bìa|tài\s+liệu\s+tham\s+khảo|references|index|phụ\s+lục)$",
    re.IGNORECASE,
)


def _clean_chapter_title(raw: str, fallback: str) -> str:
    s = re.sub(r"\s+", " ", str(raw or "")).strip(" \t\r\n:.-–—#*")
    s = _TOC_DOT_LEADER_RE.sub("", s).strip(" \t:.-–—")
    if not s:
        return fallback
    return s[:90]


def _normalize_pages_input(pages: Sequence[Any]) -> List[Tuple[int, str]]:
    """Chuẩn hóa danh sách trang đầu vào thành [(page_num, text), ...] tăng dần theo số trang."""
    normalized: List[Tuple[int, str]] = []
    for idx, item in enumerate(pages or [], start=1):
        if isinstance(item, tuple) and len(item) >= 2:
            try:
                pno = max(1, int(item[0]))
            except Exception:
                pno = idx
            normalized.append((pno, str(item[1] or "")))
        elif isinstance(item, dict):
            try:
                pno = max(1, int(item.get("page_num") or item.get("page") or idx))
            except Exception:
                pno = idx
            normalized.append((pno, str(item.get("text") or item.get("content") or "")))
        else:
            normalized.append((idx, str(item or "")))
    normalized.sort(key=lambda x: x[0])
    return normalized


def split_text_to_pages(full_text: str, *, virtual_page_chars: int = 1800) -> List[Tuple[int, str]]:
    """Tách văn bản thành danh sách [(page_num, page_text)] giữ đúng [Trang X] nếu có."""
    text = (full_text or "").strip()
    if not text:
        return []
    markers = list(_PAGE_MARKER_RE.finditer(text))
    pages: List[Tuple[int, str]] = []
    if markers:
        preamble = text[: markers[0].start()].strip()
        if preamble:
            pages.append((1, preamble))
        for i, m in enumerate(markers):
            page_num = max(1, int(m.group(1)))
            seg_start = m.end()
            seg_end = markers[i + 1].start() if i + 1 < len(markers) else len(text)
            seg_text = text[seg_start:seg_end].strip()
            if seg_text:
                pages.append((page_num, seg_text))
        return pages

    n = len(text)
    pos = 0
    page_idx = 1
    while pos < n:
        end = min(n, pos + virtual_page_chars)
        if end < n:
            search_from = max(pos + 300, end - 300)
            snap = -1
            for sep in ("\n\n", "\n", ". ", "! ", "? "):
                found = text.rfind(sep, search_from, end)
                if found != -1:
                    snap = found + len(sep)
                    break
            if snap != -1 and snap > pos:
                end = snap
        seg = text[pos:end].strip()
        if seg:
            pages.append((page_idx, seg))
            page_idx += 1
        pos = end
    return pages


def _extract_pdf_outline(reader: Any, max_page: int) -> List[Dict[str, Any]]:
    """Trích xuất PDF Bookmarks / TOC gốc (cấp 1 & 2) an toàn từ pypdf PdfReader."""
    raw_outline = getattr(reader, "outline", None)
    if not raw_outline:
        return []

    entries: List[Dict[str, Any]] = []

    def _walk(items: Any, level: int) -> None:
        if not isinstance(items, (list, tuple)):
            return
        for item in items:
            if isinstance(item, list):
                if level < 2:
                    _walk(item, level + 1)
                continue
            title = ""
            page_num = None
            try:
                title = str(getattr(item, "title", "") or (item.get("/Title") if isinstance(item, dict) else "") or "").strip()
            except Exception:
                title = ""
            try:
                page_idx = reader.get_destination_page_number(item)
                if page_idx is not None:
                    page_num = max(1, min(max_page, int(page_idx) + 1))
            except Exception:
                page_num = None
            if title and page_num is not None:
                entries.append({"title": title, "page": page_num, "level": level})

    try:
        _walk(raw_outline, 1)
    except Exception as exc:
        logger.debug("Không thể đọc PDF outline: %s", exc)
        return []
    return entries


def _finalize_chapter_ranges(
    raw_entries: List[Tuple[str, int]],
    total_pages: int,
    *,
    max_chapters: int = MAX_DYNAMIC_CHAPTERS,
) -> List[Dict[str, Any]]:
    """Chuyển danh sách (title, page_start) thành danh sách chương phủ kín 1..total_pages."""
    if not raw_entries:
        return []

    # Loại bỏ trùng lặp liền kề cùng tiêu đề
    cleaned: List[Tuple[str, int]] = []
    seen_titles = set()
    for title, pno in raw_entries:
        p_clamped = max(1, min(total_pages, int(pno or 1)))
        t_clean = _clean_chapter_title(title, f"Chương {len(cleaned) + 1}")
        key = t_clean.casefold()
        if key in seen_titles:
            continue
        seen_titles.add(key)
        cleaned.append((t_clean, p_clamped))

    # Nếu vượt quá max_chapters (20), gộp đều giữ mốc quan trọng
    if len(cleaned) > max_chapters:
        step = len(cleaned) / float(max_chapters)
        sampled: List[Tuple[str, int]] = []
        for i in range(max_chapters):
            idx = min(len(cleaned) - 1, int(round(i * step)))
            if not sampled or sampled[-1] != cleaned[idx]:
                sampled.append(cleaned[idx])
        cleaned = sampled

    # Đảm bảo thứ tự page_start không giảm
    cleaned.sort(key=lambda item: item[1])

    chapters: List[Dict[str, Any]] = []
    n_ch = len(cleaned)
    for i, (title, p_start) in enumerate(cleaned):
        if i == 0:
            eff_start = 1 if p_start <= 2 else p_start
        else:
            eff_start = p_start

        if i + 1 < n_ch:
            next_start = cleaned[i + 1][1]
            if next_start > eff_start:
                eff_end = next_start - 1
            else:
                eff_end = eff_start
        else:
            eff_end = total_pages

        eff_end = max(eff_start, min(total_pages, eff_end))
        chapters.append({
            "order_index": i + 1,
            "num": i + 1,
            "title": title,
            "page_start": eff_start,
            "page_end": eff_end,
        })

    # Bảo đảm chương cuối phủ tới total_pages
    if chapters:
        chapters[-1]["page_end"] = max(chapters[-1]["page_start"], total_pages)
    return chapters


def extract_document_chapters(
    pages: Sequence[Any],
    outline: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Trích xuất mục lục chương thật từ tài liệu (động 2..20 chương, KHÔNG ép cứng 4).

    Ưu tiên 1: PDF Bookmarks / TOC gốc (hoặc DOCX Heading 1/2 truyền qua `outline`).
    Ưu tiên 2: Quét tiêu đề cấp chương trên toàn bộ các trang (`Chương X`, `Chapter X`,
               `Phần X`, `Bài X`, `Unit X`, `Module X`, `Chủ đề X`, `# Heading`).
    Ưu tiên 3: Tự động chia cụm trang hợp lý theo độ dài tài liệu (8–15 trang/cụm với sách dài).
    """
    norm_pages = _normalize_pages_input(pages)
    total_pages = max((p for p, _ in norm_pages), default=1)

    # Ưu tiên 1: Outline / PDF Bookmarks / DOCX Headings
    if outline:
        lvl1 = [e for e in outline if int(e.get("level") or 1) == 1]
        candidates = lvl1 if len(lvl1) >= MIN_DYNAMIC_CHAPTERS else list(outline)
        filtered = [
            e for e in candidates
            if not _FRONT_MATTER_RE.match(_clean_chapter_title(e.get("title", ""), ""))
        ]
        chosen = filtered if len(filtered) >= MIN_DYNAMIC_CHAPTERS else candidates
        if len(chosen) >= MIN_DYNAMIC_CHAPTERS:
            entries = [
                (str(e.get("title") or ""), int(e.get("page") or e.get("page_start") or 1))
                for e in chosen
            ]
            return _finalize_chapter_ranges(entries, total_pages)

    # Ưu tiên 2: Quét tiêu đề cấp chương trên toàn bộ các trang
    explicit_hits: List[Tuple[str, int]] = []
    md_hits: List[Tuple[str, int]] = []
    for page_num, page_text in norm_pages:
        for raw_line in re.split(r"\r?\n+", page_text or ""):
            line = raw_line.strip()
            if not line or len(line) > 120:
                continue
            if _TOC_DOT_LEADER_RE.search(line):
                continue
            m = _CHAPTER_HEADING_RE.match(line)
            if m:
                prefix = m.group(1).strip()
                num_tok = m.group(2).strip()
                rest = (m.group(3) or "").strip(" :.-–—")
                if rest and len(rest) >= 2:
                    full_title = f"{prefix.capitalize()} {num_tok}: {rest}"
                else:
                    full_title = f"{prefix.capitalize()} {num_tok}"
                explicit_hits.append((full_title, page_num))
                continue
            m_md = _MD_HEADING_RE.match(line)
            if m_md:
                title_md = m_md.group(1).strip()
                if title_md and not _FRONT_MATTER_RE.match(title_md):
                    md_hits.append((title_md, page_num))

    if len(explicit_hits) >= MIN_DYNAMIC_CHAPTERS:
        return _finalize_chapter_ranges(explicit_hits, total_pages)
    if len(md_hits) >= MIN_DYNAMIC_CHAPTERS:
        return _finalize_chapter_ranges(md_hits, total_pages)

    # Ưu tiên 3: Tài liệu không có tiêu đề rõ -> chia cụm trang động theo độ dài (KHÔNG ép 4)
    if total_pages <= 1:
        single_title = (
            explicit_hits[0][0]
            if explicit_hits
            else (md_hits[0][0] if md_hits else "Nội dung trọng tâm")
        )
        return [{
            "order_index": 1,
            "num": 1,
            "title": _clean_chapter_title(single_title, "Nội dung trọng tâm"),
            "page_start": 1,
            "page_end": 1,
        }]

    if total_pages <= 4:
        num_clusters = 2
    elif total_pages <= 9:
        num_clusters = 3
    elif total_pages <= 24:
        num_clusters = max(MIN_DYNAMIC_CHAPTERS, min(6, math.ceil(total_pages / 5)))
    elif total_pages <= 100:
        num_clusters = max(MIN_DYNAMIC_CHAPTERS, min(12, math.ceil(total_pages / 10)))
    else:
        num_clusters = max(MIN_DYNAMIC_CHAPTERS, min(MAX_DYNAMIC_CHAPTERS, math.ceil(total_pages / 12)))

    chapters: List[Dict[str, Any]] = []
    pages_per = total_pages / float(num_clusters)
    for i in range(num_clusters):
        p_start = int(round(i * pages_per)) + 1
        p_end = total_pages if i == num_clusters - 1 else max(p_start, int(round((i + 1) * pages_per)))
        if chapters and p_start <= chapters[-1]["page_end"]:
            p_start = min(total_pages, chapters[-1]["page_end"] + 1)
            p_end = max(p_start, p_end)
        if p_start > total_pages:
            break
        chapters.append({
            "order_index": len(chapters) + 1,
            "num": len(chapters) + 1,
            "title": f"Phần {len(chapters) + 1} (Trang {p_start}–{p_end})",
            "page_start": p_start,
            "page_end": min(total_pages, p_end),
        })
    if chapters:
        chapters[-1]["page_end"] = total_pages
    return chapters


def _snap_end(text: str, end: int, min_end: int) -> int:
    """Lùi `end` về ranh giới đoạn/câu gần nhất (không lùi quá `min_end`)."""
    for sep in ("\n", ". ", "! ", "? "):
        pos = text.rfind(sep, min_end, end)
        if pos != -1:
            return pos + len(sep.rstrip(" "))
    return end


def _snap_start(text: str, start: int, max_start: int) -> int:
    """Tiến `start` tới đầu đoạn/câu kế tiếp (không vượt quá `max_start`)."""
    best = -1
    for sep in ("\n", ". ", "! ", "? "):
        pos = text.find(sep, start, max_start)
        if pos != -1 and (best == -1 or pos < best):
            best = pos + len(sep)
    return best if best != -1 else start


def sample_document_text(full_text: str, max_chars: int = MAX_AI_TEXT_CHARS) -> str:
    """
    Lấy mẫu văn bản dài theo tỷ lệ 60% đầu – 20% giữa – 20% cuối (cắt tại ranh giới câu/đoạn),
    kèm nhãn phân tách rõ ràng, đảm bảo kết quả không vượt quá `max_chars`.
    """
    text = full_text or ""
    if len(text) <= max_chars:
        return text

    budget = max(0, max_chars - len(SAMPLE_MARK_MIDDLE) - len(SAMPLE_MARK_TAIL))
    head_len = int(budget * 0.6)
    mid_len = int(budget * 0.2)
    tail_len = budget - head_len - mid_len
    n = len(text)
    slack = 300  # Biên độ tối đa khi dịch tới ranh giới câu

    head_end = _snap_end(text, head_len, max(0, head_len - slack))
    head = text[:head_end].rstrip()

    mid_start_raw = max(head_end, n // 2 - mid_len // 2)
    mid_start = _snap_start(text, mid_start_raw, min(n, mid_start_raw + slack))
    mid_end = _snap_end(text, min(n, mid_start + mid_len), mid_start + max(1, mid_len - slack))
    middle = text[mid_start:mid_end].strip()

    tail_start_raw = max(mid_end, n - tail_len)
    tail_start = _snap_start(text, tail_start_raw, min(n, tail_start_raw + slack))
    tail = text[tail_start:].strip()

    sampled = f"{head}{SAMPLE_MARK_MIDDLE}{middle}{SAMPLE_MARK_TAIL}{tail}"
    return sampled[:max_chars]


class DefaultDocumentExtractor(DocumentExtractor):
    """Triển khai DocumentExtractor mặc định hỗ trợ PDF, DOCX, TXT và MD."""

    def extract(self, filename: str, content_bytes: bytes) -> Dict[str, Any]:
        ext = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise ValueError(
                f"Định dạng file '.{ext or 'unknown'}' không được hỗ trợ! Chỉ chấp nhận PDF, DOCX, TXT hoặc MD."
            )

        text_parts: List[str] = []
        pages: List[Tuple[int, str]] = []
        outline: List[Dict[str, Any]] = []
        total_pages = max(1, len(content_bytes) // 3000)
        analyzed_pages = total_pages
        was_truncated = False

        if ext == "pdf":
            if not content_bytes.startswith(b"%PDF-"):
                raise ValueError("File có đuôi .pdf nhưng không đúng định dạng PDF hợp lệ (sai magic bytes).")
            try:
                from pypdf import PdfReader
                reader = PdfReader(io.BytesIO(content_bytes))
                total_pages = max(1, len(reader.pages))
                if total_pages > MAX_PDF_PAGES_ANALYZED:
                    was_truncated = True
                    analyzed_pages = MAX_PDF_PAGES_ANALYZED
                else:
                    analyzed_pages = total_pages
                for idx, page in enumerate(reader.pages[:MAX_PDF_PAGES_ANALYZED]):
                    t = (page.extract_text() or "").strip()
                    pages.append((idx + 1, t))
                    if t:
                        text_parts.append(f"[Trang {idx+1}]\n{t}")
                outline = _extract_pdf_outline(reader, analyzed_pages)
            except Exception as exc:
                logger.warning("Lỗi đọc file PDF '%s': %s", filename, exc)
                raise ValueError("Không thể giải mã file PDF (file có thể bị hỏng hoặc bị đặt mật khẩu).")

        elif ext == "docx":
            if not content_bytes.startswith(b"PK\x03\x04"):
                raise ValueError("File có đuôi .docx nhưng không đúng định dạng DOCX hợp lệ (sai magic bytes).")
            try:
                with zipfile.ZipFile(io.BytesIO(content_bytes)) as zf:
                    if "word/document.xml" not in zf.namelist():
                        raise ValueError("File .docx thiếu thành phần nội dung word/document.xml.")
                    info = zf.getinfo("word/document.xml")
                    if info.file_size > MAX_DOCX_XML_BYTES:
                        raise ValueError("File .docx có kích thước XML sau giải nén vượt quá giới hạn an toàn 20MB (nghi ngờ ZIP Bomb).")
                    with zf.open(info, "r") as xml_fp:
                        xml_bytes = xml_fp.read(MAX_DOCX_XML_BYTES + 1)
                    if len(xml_bytes) > MAX_DOCX_XML_BYTES:
                        raise ValueError("File .docx bung nén vượt quá 20MB (nghi ngờ ZIP Bomb).")
                    if b"<!DOCTYPE" in xml_bytes[:4096].upper() or b"<!ENTITY" in xml_bytes[:8192].upper():
                        raise ValueError("Phát hiện khai báo DTD/ENTITY không an toàn trong file .docx (chặn XML Bomb).")

                    tree = SafeET.fromstring(xml_bytes)
                    paragraphs: List[str] = []
                    char_cursor = 0
                    for elem in tree.iter():
                        tag = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
                        if tag != "p":
                            continue
                        p_texts = [
                            t.text for t in elem.iter()
                            if (t.tag.split("}")[-1] if "}" in t.tag else t.tag) == "t" and t.text
                        ]
                        p_str = "".join(p_texts).strip()
                        if not p_str:
                            continue
                        style_val = ""
                        for child in elem.iter():
                            ctag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
                            if ctag == "pStyle":
                                for k, v in child.attrib.items():
                                    if k.endswith("val"):
                                        style_val = str(v or "")
                                        break
                                if style_val:
                                    break
                        low_style = style_val.lower().replace(" ", "")
                        if low_style in ("heading1", "heading2", "title") or low_style.startswith(("heading1", "heading2")):
                            lvl = 1 if ("1" in low_style or low_style == "title") else 2
                            est_page = max(1, (char_cursor // 1800) + 1)
                            outline.append({"title": p_str, "page": est_page, "level": lvl})
                        paragraphs.append(p_str)
                        char_cursor += len(p_str) + 1

                    if not paragraphs:
                        paragraphs = [elem.text.strip() for elem in tree.iter() if elem.text and elem.text.strip()]

                    joined = "\n".join(paragraphs)
                    text_parts.append(joined)
                    pages = split_text_to_pages(joined)
                    total_pages = max(1, max((p for p, _ in pages), default=1), len(joined) // 1800)
                    analyzed_pages = total_pages
            except ValueError:
                raise
            except Exception as exc:
                logger.warning("Lỗi đọc file DOCX '%s': %s", filename, exc)
                raise ValueError("Không thể đọc nội dung file .docx (file bị lỗi cấu trúc hoặc bị mã hóa).")

        else:
            if b"\x00" in content_bytes[:4096]:
                raise ValueError("File văn bản chứa dữ liệu nhị phân không hợp lệ.")
            raw = content_bytes.decode("utf-8", errors="ignore").strip()
            if raw:
                text_parts.append(raw)
                pages = split_text_to_pages(raw)
                total_pages = max(1, max((p for p, _ in pages), default=1), len(raw) // 1800)
                analyzed_pages = total_pages

        full_text = "\n\n".join(text_parts).strip()
        full_text = re.sub(r"[ \t]+", " ", full_text)
        total_chars = len(full_text)
        if total_chars > MAX_AI_TEXT_CHARS:
            was_truncated = True

        if not pages and full_text:
            pages = split_text_to_pages(full_text)
        chapters = extract_document_chapters(pages, outline=outline)

        return {
            "full_text": full_text,
            "total_pages": total_pages,
            "analyzed_pages": analyzed_pages,
            "total_chars": total_chars,
            "analyzed_chars": min(total_chars, MAX_AI_TEXT_CHARS),
            "was_truncated": was_truncated,
            "chapters": chapters,
        }
