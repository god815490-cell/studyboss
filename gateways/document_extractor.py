"""Trích xuất văn bản an toàn từ PDF, DOCX, TXT, MD (chống ZIP/XML Bomb)."""

import io
import logging
import re
import zipfile
from typing import Any, Dict, List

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
                    if t:
                        text_parts.append(f"[Trang {idx+1}]\n{t}")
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
                    paragraphs = [elem.text.strip() for elem in tree.iter() if elem.text and elem.text.strip()]
                    joined = "\n".join(paragraphs)
                    text_parts.append(joined)
                    total_pages = max(1, len(joined) // 1800)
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
                total_pages = max(1, len(raw) // 1800)
                analyzed_pages = total_pages

        full_text = "\n\n".join(text_parts).strip()
        full_text = re.sub(r"[ \t]+", " ", full_text)
        total_chars = len(full_text)
        if total_chars > MAX_AI_TEXT_CHARS:
            was_truncated = True

        return {
            "full_text": full_text,
            "total_pages": total_pages,
            "analyzed_pages": analyzed_pages,
            "total_chars": total_chars,
            "analyzed_chars": min(total_chars, MAX_AI_TEXT_CHARS),
            "was_truncated": was_truncated,
        }
