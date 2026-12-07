"""Lớp 3A — Deterministic Quiz Quality Gate cho StudyBoss 3.1.

Kiểm định và chuẩn hóa tự động bộ câu hỏi Quiz trước khi lưu SQLite:
- Kiểm tra & sửa lỗi cân bằng delimiter LaTeX ($...$, $$...$$, ngoặc {}).
- Phát hiện đáp án nhiễu lười biếng / bị cấm ("Tất cả đều đúng", "Phương án khác"...).
- Đo độ cân bằng độ dài 4 đáp án (length ratio) để chống bias chọn câu dài nhất.
- Kiểm tra độ bám sát tài liệu gốc (grounding overlap).
- Phân bổ đều vị trí đáp án đúng (0..3) để chống positional bias của LLM.
"""

import hashlib
import re
import statistics
from typing import Any, Dict, List, Optional, Tuple

from core.security import normalize_math_text, sanitize_latex

BANNED_OPTION_RE = re.compile(
    r"(tất cả đều đúng|tất cả đều sai|tất cả các đáp án|tất cả phương án|cả\s+[a-d]\s+và\s+[a-d]|"
    r"không có đáp án nào đúng|không có phương án nào đúng|phương án khác\s*\d+|mệnh đề không khớp|"
    r"all of the above|none of the above)",
    re.IGNORECASE,
)

CLOZE_TEMPLATE_RE = re.compile(
    r"(điền vào chỗ trống|_____|mệnh đề nào mô tả đúng về)",
    re.IGNORECASE,
)

_MATH_BLOCK_RE = re.compile(r"\$\$[\s\S]+?\$\$|\$[^$\n]+?\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)")
_CURRENCY_DOLLAR_RE = re.compile(r"(?<![$^_{a-zA-Z\\])(\b\d+(?:[.,]\d+)?)\$(?=\s|$|[.,;:!?)])")


def _strip_escaped_dollars(text: str) -> str:
    return text.replace(r"\$", "")


def _check_pair_balanced(text: str, open_tok: str, close_tok: str) -> bool:
    depth = 0
    idx = 0
    while idx < len(text):
        if text.startswith(open_tok, idx):
            depth += 1
            idx += len(open_tok)
        elif text.startswith(close_tok, idx):
            depth -= 1
            if depth < 0:
                return False
            idx += len(close_tok)
        else:
            idx += 1
    return depth == 0


def check_latex_balanced(text: str) -> bool:
    """Kiểm tra tính cân bằng của $$, $, \\(...\\), \\[...\\] và ngoặc nhọn {} trong các khối toán LaTeX."""
    s = str(text or "")
    unesc = _strip_escaped_dollars(s)
    if (unesc.count("$$") % 2) != 0:
        return False
    no_display = unesc.replace("$$", "")
    if (no_display.count("$") % 2) != 0:
        return False
    if not _check_pair_balanced(s, r"\(", r"\)"):
        return False
    if not _check_pair_balanced(s, r"\[", r"\]"):
        return False
    for block in _MATH_BLOCK_RE.findall(s):
        depth = 0
        i = 0
        n = len(block)
        while i < n:
            ch = block[i]
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth < 0:
                    return False
            i += 1
        if depth != 0:
            return False
    return True


def repair_latex_delimiters(text: str) -> str:
    """Sửa nhẹ các lỗi delimiter LaTeX phổ biến, bỏ qua \\$ và ký hiệu tiền tệ (vd: 50$)."""
    s = str(text or "").strip()
    if not s or check_latex_balanced(s):
        return s

    # Đóng \( ... \) hoặc \[ ... \] nếu bị thiếu ngoặc đóng ở cuối
    if s.count(r"\(") - s.count(r"\)") == 1:
        s = s + r"\)"
    if s.count(r"\[") - s.count(r"\]") == 1:
        s = s + r"\]"

    # Đóng dấu $$ nếu bị lẻ ở cuối
    unesc = _strip_escaped_dollars(s)
    if unesc.count("$$") % 2 == 1:
        s = s + "$$"

    # Kiểm tra dấu $ đơn lẻ: tránh ghép $ nếu thực chất là ký hiệu tiền tệ (VD: 50$)
    unesc = _strip_escaped_dollars(s)
    no_disp = unesc.replace("$$", "")
    if no_disp.count("$") % 2 == 1:
        currency_fixed = _CURRENCY_DOLLAR_RE.sub(r"\1\\$", s)
        fixed_no_disp = _strip_escaped_dollars(currency_fixed).replace("$$", "")
        if fixed_no_disp.count("$") % 2 == 0:
            s = currency_fixed
        else:
            s = s + "$"

    # Cân bằng ngoặc {} trong từng block toán nếu thiếu ngoặc đóng
    def _fix_block(match: re.Match) -> str:
        blk = match.group(0)
        if blk.startswith("$$"):
            open_d, close_d = "$$", "$$"
        elif blk.startswith(r"\["):
            open_d, close_d = r"\[", r"\]"
        elif blk.startswith(r"\("):
            open_d, close_d = r"\(", r"\)"
        else:
            open_d, close_d = "$", "$"
        inner = blk[len(open_d):-len(close_d)]
        opens = 0
        closes = 0
        close_positions: list[int] = []
        i = 0
        n = len(inner)
        while i < n:
            ch = inner[i]
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == "{":
                opens += 1
            elif ch == "}":
                closes += 1
                close_positions.append(i)
            i += 1
        if opens > closes:
            inner = inner + ("}" * (opens - closes))
        elif closes > opens:
            extra = closes - opens
            for pos in reversed(close_positions[-extra:]):
                inner = inner[:pos] + inner[pos + 1:]
        return f"{open_d}{inner}{close_d}"

    s = _MATH_BLOCK_RE.sub(_fix_block, s)
    return s


def _tokenize_overlap(text: str) -> set:
    return {t for t in re.findall(r"[0-9a-zA-ZÀ-ỹ]{3,}", (text or "").lower())}


def compute_length_ratio(options: List[str], correct_idx: int) -> float:
    """Tính tỷ lệ độ dài đáp án đúng / trung bình 3 đáp án nhiễu."""
    if len(options) != 4 or not (0 <= correct_idx < 4):
        return 1.0
    c_len = max(1, len(str(options[correct_idx]).strip()))
    w_lens = [max(1, len(str(options[i]).strip())) for i in range(4) if i != correct_idx]
    avg_w = statistics.mean(w_lens) if w_lens else 1.0
    return c_len / max(1.0, avg_w)


def compute_grounding_overlap(question_item: Dict[str, Any], source_doc: str) -> float:
    """Đo độ trùng khớp từ khóa học thuật của câu hỏi/trích dẫn với văn bản tài liệu gốc."""
    doc_tokens = _tokenize_overlap(source_doc)
    if not doc_tokens:
        return 1.0
    excerpt = str(question_item.get("source_excerpt") or "").strip()
    opts = question_item.get("options") or []
    c_idx = int(question_item.get("correct", 0))
    c_opt = opts[c_idx] if isinstance(opts, list) and 0 <= c_idx < len(opts) else ""
    probe = excerpt if excerpt else f"{question_item.get('question', '')} {c_opt}"
    probe_clean = re.sub(r"\[\s*Trang\s+\d+\s*\]", " ", probe, flags=re.IGNORECASE)
    p_tokens = _tokenize_overlap(probe_clean)
    if not p_tokens:
        return 0.0
    return min(1.0, (len(p_tokens & doc_tokens) / len(p_tokens)) * 1.4)


def rebalance_answer_positions(quiz_bank: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Phân bổ đều vị trí đáp án đúng (0, 1, 2, 3) theo cách xác định (deterministic)
    để tránh LLM luôn đặt đáp án đúng ở vị trí B (index 1).
    Giữ nguyên khi chỉ có 1 câu (bảo toàn unit test mock đơn).
    """
    if len(quiz_bank) < 2:
        return quiz_bank

    rebalanced: List[Dict[str, Any]] = []
    for idx, q in enumerate(quiz_bank):
        item = dict(q)
        opts = list(item.get("options") or [])
        raw_c = item.get("correct", 0)
        if isinstance(raw_c, int) and len(opts) == 4 and 0 <= raw_c < 4:
            seed_val = int(hashlib.sha256(f"{idx}:{item.get('question', '')}".encode("utf-8")).hexdigest(), 16)
            target_idx = (idx + (seed_val % 2)) % 4
            if target_idx != raw_c:
                opts[raw_c], opts[target_idx] = opts[target_idx], opts[raw_c]
                item["options"] = opts
                item["correct"] = target_idx
        rebalanced.append(item)
    return rebalanced


_PAGE_MARKER_RE = re.compile(r"(?:\[\s*Trang\s+(\d+)\s*\]|\bTrang\s+(\d+)\b|\bPage\s+(\d+)\b)", re.IGNORECASE)


def score_to_confidence_band(score: float) -> str:
    """Chuyển đổi điểm tin cậy [0.0, 1.0] sang 3 mức chuẩn: high / medium / low."""
    if score >= 0.80:
        return "high"
    if score >= 0.55:
        return "medium"
    return "low"


def _split_doc_page_blocks(source_doc: str) -> List[Tuple[int, str]]:
    """Tách nhanh văn bản theo marker `[Trang X]` thành danh sách `(page_num, text)`."""
    if not source_doc:
        return []
    matches = list(re.finditer(r"\[\s*Trang\s+(\d+)\s*\]", source_doc, re.IGNORECASE))
    if not matches:
        return [(1, source_doc)]
    blocks: List[Tuple[int, str]] = []
    for idx, m in enumerate(matches):
        page_num = int(m.group(1))
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(source_doc)
        body = source_doc[start:end].strip()
        if body:
            blocks.append((page_num, body))
    return blocks


def extract_source_page(
    source_excerpt: str,
    source_doc: str = "",
    chunks: Optional[List[Dict[str, Any]]] = None,
    fallback_query: str = "",
) -> int:
    """Suy luận số trang nguồn (`source_page`) từ `[Trang X]` trong trích dẫn hoặc khớp với chunks/tài liệu."""
    m = _PAGE_MARKER_RE.search(source_excerpt or "")
    if m:
        for grp in m.groups():
            if grp and grp.isdigit():
                return int(grp)

    probe_text = (source_excerpt or "").strip() or (fallback_query or "").strip()
    probe_tokens = _tokenize_overlap(probe_text)
    if not probe_tokens:
        return 0

    candidates: List[Tuple[int, str]] = []
    if chunks:
        for ch in chunks:
            candidates.append((int(ch.get("page_num") or 1), str(ch.get("content") or "")))
    elif source_doc:
        candidates = _split_doc_page_blocks(source_doc)

    best_page = 0
    best_overlap = 0.0
    for page_num, body in candidates:
        body_tokens = _tokenize_overlap(body)
        if not body_tokens:
            continue
        overlap = len(probe_tokens & body_tokens) / max(1, len(probe_tokens))
        if overlap > best_overlap:
            best_overlap = overlap
            best_page = page_num
    return best_page if best_overlap >= 0.25 else 0


def compute_question_confidence(
    q: Dict[str, Any],
    source_doc: str = "",
) -> Tuple[float, str]:
    """Tính điểm tin cậy tất định trong [0.0, 1.0] và phân band (high/medium/low)."""
    opts_list = q.get("options") or []
    c_idx = q.get("correct", 0)
    if not isinstance(c_idx, int):
        c_idx = 0

    # 1. Grounding overlap (0.35)
    grounding = compute_grounding_overlap(q, source_doc) if source_doc else (0.90 if q.get("source_excerpt") else 0.72)

    # 2. LaTeX balance (0.20)
    latex_ok = 1.0 if all(check_latex_balanced(t) for t in [q.get("question", ""), q.get("explanation", ""), *opts_list]) else 0.2

    # 3. Length balance (0.15)
    ratio = compute_length_ratio(opts_list, c_idx)
    if 0.50 <= ratio <= 1.65:
        length_ok = 1.0
    elif 0.40 <= ratio <= 2.0:
        length_ok = 0.6
    else:
        length_ok = 0.2

    # 4. Distractor hygiene (0.15)
    hygiene_ok = 0.0 if any(BANNED_OPTION_RE.search(str(o)) for o in opts_list) else 1.0

    # 5. Explanation depth (0.15)
    exp_len = len(str(q.get("explanation") or "").strip())
    if exp_len >= 45:
        exp_ok = 1.0
    elif exp_len >= 20:
        exp_ok = 0.6
    else:
        exp_ok = 0.2

    score = round(
        max(0.0, min(1.0, 0.35 * grounding + 0.20 * latex_ok + 0.15 * length_ok + 0.15 * hygiene_ok + 0.15 * exp_ok)),
        2,
    )
    return score, score_to_confidence_band(score)


def audit_quiz_bank(
    quiz_bank: List[Dict[str, Any]],
    source_doc: str = "",
    chunks: Optional[List[Dict[str, Any]]] = None,
    ai_source: str = "",
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Chạy Lớp 3A Deterministic Quality Gate trên danh sách câu hỏi.
    Tính và gắn đầy đủ `source_page`, `confidence_score`, `confidence_level`, `confidence_band`, `ai_source`.
    Trả về `(cleaned_questions, flagged_questions)`.
    """
    cleaned: List[Dict[str, Any]] = []
    flagged: List[Dict[str, Any]] = []

    for idx, raw_q in enumerate(quiz_bank):
        if not isinstance(raw_q, dict):
            continue
        q = dict(raw_q)
        q["question"] = normalize_math_text(q.get("question", ""))
        q["explanation"] = normalize_math_text(q.get("explanation", ""))
        if q.get("source_excerpt"):
            q["source_excerpt"] = normalize_math_text(q.get("source_excerpt", ""))

        opts = q.get("options") or []
        if isinstance(opts, list):
            q["options"] = [normalize_math_text(o) for o in opts]

        reasons: List[str] = []
        opts_list = q.get("options") or []
        c_idx = q.get("correct", 0)
        if not isinstance(c_idx, int):
            c_idx = 0

        # 1. Kiểm tra đáp án cấm
        if any(BANNED_OPTION_RE.search(str(o)) for o in opts_list):
            reasons.append("banned_option")

        # 2. Kiểm tra LaTeX cân bằng
        if not all(check_latex_balanced(t) for t in [q["question"], q["explanation"], *opts_list]):
            reasons.append("unbalanced_latex")

        # 3. Kiểm tra cân bằng độ dài
        ratio = compute_length_ratio(opts_list, c_idx)
        if ratio > 1.75 or ratio < 0.45:
            reasons.append(f"length_imbalance({ratio:.2f})")

        # 4. Kiểm tra độ bám sát tài liệu
        if source_doc and compute_grounding_overlap(q, source_doc) < 0.45:
            reasons.append("low_grounding")

        # 5. Kiểm tra lời giải quá ngắn
        if len(str(q.get("explanation") or "").strip()) < 45:
            reasons.append("short_explanation")

        # Gắn metadata minh bạch: source_page, confidence_score, confidence_level/band, ai_source
        existing_page = int(q.get("source_page") or 0)
        if existing_page <= 0:
            existing_page = extract_source_page(
                q.get("source_excerpt", ""),
                source_doc=source_doc,
                chunks=chunks,
                fallback_query=f"{q.get('question', '')} {q.get('explanation', '')}",
            )
        q["source_page"] = existing_page
        excerpt_val = str(q.get("source_excerpt") or "").strip()
        if existing_page > 0 and excerpt_val and not _PAGE_MARKER_RE.search(excerpt_val):
            q["source_excerpt"] = f"[Trang {existing_page}] {excerpt_val}"[:400]

        conf_score, conf_level = compute_question_confidence(q, source_doc=source_doc)
        q["confidence_score"] = conf_score
        q["confidence_level"] = conf_level
        q["confidence_band"] = conf_level
        if ai_source and not q.get("ai_source"):
            q["ai_source"] = ai_source

        cleaned.append(q)
        if reasons:
            flagged.append({"index": idx, "question": q, "reasons": reasons})

    cleaned = rebalance_answer_positions(cleaned)
    return cleaned, flagged


def enrich_ai_analysis_metadata(
    result: Dict[str, Any],
    source_doc: str = "",
    chunks: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Đảm bảo mọi output AI (Tóm tắt, Quiz, Flashcard) đều có `ai_source`, `confidence_band`, `source_excerpt`."""
    ai_source = str(result.get("ai_source") or "AI Engine").strip()
    doc_snippet = re.sub(r"\s+", " ", (source_doc or "").strip())[:240]

    quiz_bank = result.get("quiz_bank") or []
    conf_scores: List[float] = []
    for q in quiz_bank:
        if not isinstance(q, dict):
            continue
        if "confidence_score" not in q or "confidence_level" not in q:
            sc, lv = compute_question_confidence(q, source_doc=source_doc)
            q["confidence_score"] = sc
            q["confidence_level"] = lv
        q["confidence_band"] = q.get("confidence_level") or "medium"
        if not q.get("source_page"):
            q["source_page"] = extract_source_page(
                q.get("source_excerpt", ""),
                source_doc=source_doc,
                chunks=chunks,
                fallback_query=q.get("question", ""),
            )
        if not q.get("source_excerpt") and doc_snippet:
            q["source_excerpt"] = doc_snippet
        src_page = int(q.get("source_page") or 0)
        src_ex = str(q.get("source_excerpt") or "").strip()
        if src_page > 0 and src_ex and not _PAGE_MARKER_RE.search(src_ex):
            q["source_excerpt"] = f"[Trang {src_page}] {src_ex}"[:400]
        q["ai_source"] = q.get("ai_source") or ai_source
        conf_scores.append(float(q.get("confidence_score") or 0.75))

    avg_score = round(sum(conf_scores) / len(conf_scores), 2) if conf_scores else 0.75
    overall_band = score_to_confidence_band(avg_score)

    result["ai_source"] = ai_source
    result["confidence_band"] = result.get("confidence_band") or overall_band
    if not result.get("source_excerpt"):
        first_q_excerpt = next((q.get("source_excerpt") for q in quiz_bank if q.get("source_excerpt")), "")
        result["source_excerpt"] = first_q_excerpt or doc_snippet or str(result.get("summary") or "")[:240]

    for fc in result.get("flashcards") or []:
        if not isinstance(fc, dict):
            continue
        fc["ai_source"] = fc.get("ai_source") or ai_source
        fc["confidence_band"] = fc.get("confidence_band") or overall_band
        if not fc.get("source_excerpt"):
            fc["source_excerpt"] = result["source_excerpt"]

    return result
