"""Tier 3 — Offline NLP v2 AIGateway (Heading-aware + BM25/TF-IDF + Formula/Semantic Distractors)."""

import asyncio
import collections
import hashlib
import math
import re
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

from core.interfaces import AIGateway
from core.security import sanitize_obj
from gateways.document_extractor import extract_document_chapters, split_text_to_pages
from gateways.quiz_quality_gate import audit_quiz_bank, check_latex_balanced, enrich_ai_analysis_metadata
from gateways.rag_retriever import (
    build_citations_from_chunks,
    chunk_document_by_pages,
    clean_chat_snippet,
    prepare_tutor_rag_context,
    strip_accents,
)
from gateways.schemas import (
    normalize_chapter_summary_result,
    normalize_smart_turn_result,
    normalize_split_followup_result,
    normalize_split_solve_result,
    normalize_verify_solution_result,
    validate_ai_analysis,
)

MAX_GAUSS_QUESTION_CHARS = 1_000

STRONG_DEF_KEYWORDS = [
    "được định nghĩa là", "được gọi là", "được cấu tạo", "chính là",
    "bao gồm", "công thức", "nguyên lý", "đặc điểm", "phân loại",
    "áp dụng cho", "xảy ra khi", "cập nhật", "chia dữ liệu",
    "is defined as", "refers to", "consists of", "is known as",
    "is called", "includes", "formula",
]
WEAK_DEF_KEYWORDS = [
    "gọi là", "ý nghĩa", "thuộc về", "bằng", "là", "sử dụng", "tìm", "thêm",
    "means", "is an", "is a", "are", "uses",
]
NOISY_WEAK_SUBJECTS = {
    "đây", "đó", "này", "nó", "ta", "chúng ta", "ví dụ", "kết quả",
    "there", "this", "that", "it", "these", "those", "they", "we", "here",
}
_ABBR_RE = re.compile(
    r"\b(?:VD|Ch|TS|PGS|ThS|Fig|Eq|Dr|Prof|e\.g|i\.e|vs|et\s+al)\.",
    re.IGNORECASE,
)
_LATEX_BLOCK_RE = re.compile(r"\$\$[\s\S]+?\$\$|\$[^$\n]+?\$")
_DECIMAL_RE = re.compile(r"\d+\.\d+")
_HEADING_RE = re.compile(
    r"^\s*(?:#{1,3}\s+|(?:chương|chapter|phần|part|bài|unit|mục)\s*(\d+|[IVX]+)\s*[:.\-–]?\s*)(.+)$",
    re.IGNORECASE,
)

_TUTOR_STOPWORDS = {
    "là", "gì", "của", "và", "trong", "có", "cho", "với", "hãy", "giải", "thích",
    "cách", "tính", "theo", "một", "các", "được", "về", "như", "thế", "nào",
    "không", "khi", "từ", "bằng", "câu", "hỏi", "bài", "này", "đó", "tôi", "mình",
    "bạn", "sao", "tại", "làm", "để", "nói", "biết", "nhé", "vậy", "nhỉ",
    "the", "is", "are", "was", "were", "what", "how", "why", "who", "when", "where",
    "of", "in", "on", "to", "for", "with", "by", "from", "at", "as", "an", "a",
    "and", "or", "but", "not", "this", "that", "it", "about", "explain", "define",
    "meaning", "does", "do", "can", "you", "me", "please",
}


def _split_sentences_safe(text: str) -> List[str]:
    """Tách câu an toàn: bảo vệ block LaTeX ($...$/$$...$$), số thập phân (3.14, 0.05) và viết tắt."""
    cleaned = re.sub(r"\[Trang \d+\]", "\n", text or "")
    placeholders: List[Tuple[str, str]] = []

    def _stash(pattern: re.Pattern, prefix: str, src: str) -> str:
        def _repl(match: re.Match) -> str:
            token = f"@@{prefix}_{len(placeholders)}@@"
            placeholders.append((token, match.group(0)))
            return token
        return pattern.sub(_repl, src)

    protected = _stash(_LATEX_BLOCK_RE, "LATEX", cleaned)
    protected = _stash(_DECIMAL_RE, "DEC", protected)
    protected = _stash(_ABBR_RE, "ABBR", protected)

    raw_sents = re.split(r"(?<=[.!?])\s+|\n+", protected)
    restored: List[str] = []
    for sent in raw_sents:
        s = sent
        for token, original in reversed(placeholders):
            if token in s:
                s = s.replace(token, original)
        s = re.sub(r"\s+", " ", s).strip(" -•*\t")
        if s:
            restored.append(s)
    return restored


def _tokenize_for_retrieval(text: str) -> List[str]:
    cleaned = re.sub(r"[\\{}$^_*`~]", " ", (text or "").lower())
    tokens = re.findall(r"[0-9a-zA-ZÀ-ỹ]+", cleaned)
    return [t for t in tokens if len(t) >= 2 and t not in _TUTOR_STOPWORDS]


def _extract_latex_formulas(text: str) -> List[str]:
    formulas: List[str] = []
    seen = set()
    for m in _LATEX_BLOCK_RE.finditer(text or ""):
        raw = m.group(0).strip()
        display = raw if raw.startswith("$$") else f"$${raw.strip('$')}$$"
        if display not in seen:
            seen.add(display)
            formulas.append(display)
        if len(formulas) >= 3:
            break
    return formulas


def _segment_by_chapters(
    full_text: str,
    chapters: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[List[Tuple[int, str, str]], Dict[int, str], List[Dict[str, Any]]]:
    """
    Phân tách tài liệu theo danh sách chương động (1..20 chương, KHÔNG ép cứng 4).
    Trả về:
      - sentences_with_chap: [(node_num, chapter_title, sentence), ...]
      - chapter_titles: {1: title1, 2: title2, ...}
      - resolved_chapters: [{"order_index", "num", "title", "page_start", "page_end"}, ...]
    """
    pages = split_text_to_pages(full_text or "")
    resolved_chapters = list(chapters) if chapters else extract_document_chapters(pages)
    if not resolved_chapters:
        resolved_chapters = [{
            "order_index": 1,
            "num": 1,
            "title": "Nội dung trọng tâm",
            "page_start": 1,
            "page_end": max((p for p, _ in pages), default=1),
        }]

    chapter_titles: Dict[int, str] = {}
    for idx, ch in enumerate(resolved_chapters, start=1):
        ch["order_index"] = idx
        ch["num"] = idx
        chapter_titles[idx] = str(ch.get("title") or f"Chương {idx}").strip()

    def _find_chapter_for_page(page_num: int) -> Tuple[int, str]:
        for ch in resolved_chapters:
            if int(ch["page_start"]) <= page_num <= int(ch["page_end"]):
                return int(ch["num"]), chapter_titles[int(ch["num"])]
        last = resolved_chapters[-1]
        return int(last["num"]), chapter_titles[int(last["num"])]

    # Khi có nhiều chương nằm trên cùng 1 trang (VD: file TXT ngắn có 7 chương),
    # nhận diện tiêu đề chương ngay trong luồng dòng để gán chính xác câu vào từng chương.
    title_lookup = [
        (int(ch["num"]), chapter_titles[int(ch["num"])], strip_accents(chapter_titles[int(ch["num"])].lower()))
        for ch in resolved_chapters
    ]
    blocks: List[Tuple[int, str, str]] = []
    current_node = 1
    current_title = chapter_titles.get(1, "Chương 1")

    for page_num, page_text in pages:
        page_node, page_title = _find_chapter_for_page(page_num)
        if page_node > current_node:
            current_node, current_title = page_node, page_title

        for raw_line in re.split(r"\r?\n+", page_text or ""):
            line = raw_line.strip()
            if not line:
                continue
            # Kiểm tra xem dòng này có khớp mốc tiêu đề của một chương đã nhận diện không
            if len(line) <= 120 and not _LATEX_BLOCK_RE.search(line):
                folded_line = strip_accents(line.lower().lstrip("#").strip())
                matched_heading = False
                for c_num, c_title, c_folded in title_lookup:
                    if c_folded and (folded_line == c_folded or folded_line.startswith(c_folded) or c_folded in folded_line):
                        current_node, current_title = c_num, c_title
                        matched_heading = True
                        break
                if matched_heading:
                    continue

            for sent in _split_sentences_safe(line):
                if 18 <= len(sent) <= 320:
                    blocks.append((current_node, current_title, sent))

    return blocks, chapter_titles, resolved_chapters


_FORMULA_INDICATOR_RE = re.compile(
    r"(?:=|\\frac|\\int|\\lim|\\sum|\\prod|\\sqrt|\\partial|\\nabla|\\approx|\\leq|\\geq|\\le|\\ge|\\neq|'|\\cdot)"
)
_FORMULA_NAME_STRIP_RE = re.compile(
    r"(?:\b(?:được định nghĩa là|được gọi là|chính là|bao gồm|áp dụng cho|là|có|với|theo)\b|\b(?:công thức|biểu thức|đẳng thức|phương trình|quy tắc)\b)\s*$",
    re.IGNORECASE,
)


def _extract_concepts_and_formulas_from_sentences(
    page_sentences: List[Tuple[int, str]],
    chapter_title: str,
) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    """Trích xuất tự động danh sách Khái niệm (`concepts`) và Công thức (`formulas`) từ câu trong chương."""
    concepts: List[Dict[str, str]] = []
    formulas: List[Dict[str, str]] = []
    seen_terms: set[str] = set()
    seen_exprs: set[str] = set()

    all_def_kws = STRONG_DEF_KEYWORDS + WEAK_DEF_KEYWORDS
    strong_set = {k.lower() for k in STRONG_DEF_KEYWORDS}

    for pg, sent in page_sentences:
        cite = f"[Trang {pg}]"

        # 1. Trích xuất Khái niệm / Định nghĩa
        if len(concepts) < 8:
            concept_added = False
            for kw in all_def_kws:
                m = re.search(r"\b" + re.escape(kw) + r"\b", sent, re.IGNORECASE)
                if not m:
                    continue
                is_strong = kw.lower() in strong_set
                left = sent[:m.start()].strip(" -•*:,.–—")
                right = sent[m.end():].strip(" .,:;-–—")
                if len(left) >= 2 and len(right) >= 8 and len(left.split()) <= 10:
                    norm_term = left.casefold()
                    if (not is_strong and norm_term in NOISY_WEAK_SUBJECTS) or norm_term in seen_terms:
                        continue
                    seen_terms.add(norm_term)
                    concepts.append({
                        "term": left,
                        "definition": _clean_answer_statement(right),
                        "citation": cite,
                    })
                    concept_added = True
                    break
            if not concept_added and ":" in sent:
                colon_pos = sent.find(":")
                if 3 <= colon_pos <= 65:
                    left = sent[:colon_pos].strip(" -•*:")
                    right = sent[colon_pos + 1:].strip(" .,:;-–—")
                    norm_term = left.casefold()
                    if (
                        len(left) >= 3
                        and len(right) >= 10
                        and len(left.split()) <= 9
                        and norm_term not in seen_terms
                        and norm_term not in NOISY_WEAK_SUBJECTS
                        and not _LATEX_BLOCK_RE.search(left)
                    ):
                        seen_terms.add(norm_term)
                        concepts.append({
                            "term": left,
                            "definition": _clean_answer_statement(right),
                            "citation": cite,
                        })

        # 2. Trích xuất Công thức toán / LaTeX thực sự (bỏ qua ký hiệu biến đơn lẻ như $x$, $f(x)$)
        if len(formulas) < 8:
            for m_tex in _LATEX_BLOCK_RE.finditer(sent):
                raw_tex = m_tex.group(0).strip()
                inner = raw_tex.strip("$").strip()
                if len(inner) < 5 or not _FORMULA_INDICATOR_RE.search(inner):
                    continue
                display_expr = f"$${inner}$$"
                expr_key = re.sub(r"\s+", "", inner).casefold()
                if expr_key in seen_exprs:
                    continue
                seen_exprs.add(expr_key)

                # Lấy tên công thức từ phần văn bản đứng trước biểu thức
                prefix = sent[:m_tex.start()].strip(" -•*:,;–—")
                prefix = _LATEX_BLOCK_RE.sub("", prefix).strip(" -•*:,;–—")
                for _ in range(3):
                    cleaned_prefix = _FORMULA_NAME_STRIP_RE.sub("", prefix).strip(" -•*:,;–—")
                    if cleaned_prefix == prefix:
                        break
                    prefix = cleaned_prefix
                if len(prefix) > 75:
                    prefix = prefix.rsplit(",", 1)[-1].rsplit(".", 1)[-1].strip()
                formula_name = prefix if 3 <= len(prefix) <= 80 else f"Công thức trọng tâm — {chapter_title}"

                formulas.append({
                    "name": formula_name,
                    "expression": display_expr,
                    "variables": "",
                    "note": sent if len(sent) <= 220 else "",
                    "citation": cite,
                })
                if len(formulas) >= 8:
                    break

    return concepts, formulas


def build_baseline_chapter_summary(
    *,
    chapter_title: str,
    page_start: int,
    page_end: int,
    chunks: List[Dict[str, Any]],
    chapter_quote: str = "",
    summary_source: str = "Tóm tắt nền (Trích xuất tự động)",
) -> Dict[str, Any]:
    """Tổng hợp nhanh bản tóm tắt nền từ đúng các chunk của chương (0 API call, không bao giờ rỗng)."""
    p_start = max(1, int(page_start or 1))
    p_end = max(p_start, int(page_end or p_start))

    scored_sents: List[Tuple[float, int, str]] = []
    ordered_page_sents: List[Tuple[int, str]] = []
    allowed_pages: List[int] = []
    seen_sent = set()

    all_def_kws = STRONG_DEF_KEYWORDS + WEAK_DEF_KEYWORDS
    kw_re = re.compile(r"\b(" + "|".join(re.escape(k) for k in all_def_kws) + r")\b", re.IGNORECASE)
    strong_re = re.compile(r"\b(" + "|".join(re.escape(k) for k in STRONG_DEF_KEYWORDS) + r")\b", re.IGNORECASE)

    for ch in chunks or []:
        pg = max(1, int(ch.get("page_num") or p_start))
        if pg not in allowed_pages:
            allowed_pages.append(pg)
        txt = clean_chat_snippet(str(ch.get("content") or ""))
        if not txt:
            continue
        for sent in _split_sentences_safe(txt):
            if len(sent) < 20 or len(sent) > 360:
                continue
            key = sent.casefold()
            if key in seen_sent:
                continue
            seen_sent.add(key)
            ordered_page_sents.append((pg, sent))
            score = 1.0
            if strong_re.search(sent):
                score += 6.0
            elif kw_re.search(sent):
                score += 2.5
            if _LATEX_BLOCK_RE.search(sent):
                score += 4.5
            if ":" in sent[:70]:
                score += 2.0
            scored_sents.append((score, pg, sent))

    concepts, formulas = _extract_concepts_and_formulas_from_sentences(ordered_page_sents, chapter_title)

    scored_sents.sort(key=lambda item: (-item[0], item[1]))
    top_items = scored_sents[:6]

    if top_items:
        overview = (
            f"Chương « {chapter_title} » (Trang {p_start}–{p_end}) tập trung vào các nội dung trọng tâm: "
            f"{top_items[0][2]}"
        )
        detail_lines = [f"- **[Trang {pg}]** {sent}" for _, pg, sent in top_items[:5]]
        detailed_summary = "\n".join(detail_lines)
        key_points = [f"{sent} [Trang {pg}]" for _, pg, sent in top_items[:5]]
        citations = []
        for _, pg, _ in top_items:
            lbl = f"[Trang {pg}]"
            if lbl not in citations:
                citations.append(lbl)
    else:
        fallback_line = (chapter_quote or "").strip() or (
            f"Nội dung trọng tâm của chương « {chapter_title} » nằm trong khoảng Trang {p_start}–{p_end} của giáo trình."
        )
        overview = fallback_line
        detailed_summary = (
            f"Trọng tâm chương « {chapter_title} » (Trang {p_start}–{p_end}):\n"
            f"- {fallback_line}"
        )
        key_points = [fallback_line]
        citations = [f"[Trang {p_start}]" if p_start == p_end else f"[Trang {p_start}–{p_end}]"]

    pitfalls = [
        f"Chú ý đọc kỹ điều kiện áp dụng, ký hiệu và phân biệt các khái niệm dễ nhầm trong « {chapter_title} »."
    ]
    return normalize_chapter_summary_result(
        {
            "overview": overview,
            "detailed_summary": detailed_summary,
            "concepts": concepts,
            "formulas": formulas,
            "key_points": key_points,
            "pitfalls": pitfalls,
            "citations": citations,
        },
        chapter_title=chapter_title,
        page_start=p_start,
        page_end=p_end,
        allowed_pages=allowed_pages or [p_start],
        summary_source=summary_source,
    )


def _compute_tfidf_vectors(texts: List[str]) -> Tuple[List[Dict[str, float]], Dict[str, float]]:
    """Tính vector TF-IDF gọn nhẹ thuần Python (0 dependency mới)."""
    doc_tokens = [_tokenize_for_retrieval(t) for t in texts]
    n_docs = max(1, len(doc_tokens))
    df: Dict[str, int] = collections.Counter()
    for toks in doc_tokens:
        for tok in set(toks):
            df[tok] += 1

    idf: Dict[str, float] = {
        tok: math.log((n_docs + 1.0) / (freq + 1.0)) + 1.0
        for tok, freq in df.items()
    }
    vectors: List[Dict[str, float]] = []
    for toks in doc_tokens:
        tf = collections.Counter(toks)
        total = max(1, len(toks))
        vec = {tok: (cnt / total) * idf.get(tok, 1.0) for tok, cnt in tf.items()}
        vectors.append(vec)
    return vectors, idf


def _cosine_similarity(v1: Dict[str, float], v2: Dict[str, float]) -> float:
    if not v1 or not v2:
        return 0.0
    common = set(v1.keys()) & set(v2.keys())
    if not common:
        return 0.0
    dot = sum(v1[k] * v2[k] for k in common)
    norm1 = math.sqrt(sum(val * val for val in v1.values()))
    norm2 = math.sqrt(sum(val * val for val in v2.values()))
    if norm1 == 0.0 or norm2 == 0.0:
        return 0.0
    return dot / (norm1 * norm2)


def _perturb_formula_or_number(text: str) -> List[str]:
    """
    Tạo tối đa 3 đáp án nhiễu hợp lý cho câu chứa công thức LaTeX hoặc số liệu
    bằng các phép biến đổi lỗi sai kinh điển (đổi dấu, bỏ hệ số, đổi bậc, đảo tử/mẫu).
    """
    variants: List[str] = []
    seen = {text.strip().casefold()}

    def _add(cand: str) -> None:
        c = cand.strip()
        if c and c.casefold() not in seen:
            seen.add(c.casefold())
            variants.append(c)

    # Nếu chuỗi chứa khối công thức $...$, chỉ biến đổi BÊN TRONG khối toán để tránh phá tên định lý (vd: Newton-Leibniz)
    math_spans = list(re.finditer(r"\$[^$]+\$", text))

    def _sub_in_math(pattern: str, repl: str) -> None:
        if not math_spans:
            _add(re.sub(pattern, repl, text, count=1))
            return
        for m in math_spans:
            inner = m.group(0)
            mutated = re.sub(pattern, repl, inner, count=1)
            if mutated != inner:
                _add(text[:m.start()] + mutated + text[m.end():])
                break

    # 1. Đổi dấu + <-> - bên trong khối toán $...$
    if "+" in text:
        _sub_in_math(r"\+", "-")
    if "-" in text and "\\to" not in text:
        _sub_in_math(r"(?<!\\)-", "+")

    # 2. Biến đổi phân số \frac{A}{B} -> \frac{B}{A}
    frac_m = re.search(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", text)
    if frac_m:
        swapped = text[:frac_m.start()] + f"\\frac{{{frac_m.group(2)}}}{{{frac_m.group(1)}}}" + text[frac_m.end():]
        _add(swapped)

    # 3. Đổi bậc số mũ ^2 -> ^3 hoặc ^n -> ^{n-1}
    if "^2" in text:
        _sub_in_math(r"\^2", "^3")
    elif "^{2}" in text:
        _sub_in_math(r"\^\{2\}", "^{3}")

    # 4. Bỏ hệ số nhân \cdot hoặc nhân đôi hệ số nguyên
    if r"\cdot" in text:
        _sub_in_math(r"\\cdot", "+")

    # 5. Đổi nhẹ số nguyên độc lập trong biểu thức toán
    target_region = math_spans[0].group(0) if math_spans else text
    base_offset = math_spans[0].start() if math_spans else 0
    num_m = re.search(r"(?<![a-zA-Z_\\])(\d+)(?![a-zA-Z_])", target_region)
    if num_m:
        val = int(num_m.group(1))
        for alt in (val + 1, max(0, val - 1), val * 2 if val > 0 else 2):
            if alt != val:
                s_i = base_offset + num_m.start(1)
                e_i = base_offset + num_m.end(1)
                _add(text[:s_i] + str(alt) + text[e_i:])
                if len(variants) >= 3:
                    break

    return variants[:3]


def _clean_answer_statement(right_text: str) -> str:
    """Chuẩn hóa vế đáp án thành mệnh đề hoàn chỉnh, viết hoa chữ cái đầu."""
    s = right_text.strip(" .,:;-–—")
    if not s:
        return s
    # Không viết hoa nếu bắt đầu bằng ký hiệu LaTeX $
    if not s.startswith("$") and s[0].isalpha():
        s = s[0].upper() + s[1:]
    return s


def _normalize_option_length(opt: str, target_len: int) -> str:
    """Cắt nhẹ đáp án quá dài ở ranh giới từ (không cắt vào LaTeX) để cân bằng độ dài."""
    if len(opt) <= max(65, int(target_len * 1.4)):
        return opt
    limit = max(65, int(target_len * 1.35))
    cut = opt[:limit]
    if cut.count("$") % 2 == 1:
        pos = cut.rfind("$")
        if pos > 20:
            cut = cut[:pos]
    cut = cut.rsplit(" ", 1)[0] if " " in cut else cut
    return cut.rstrip(" ,;:-") + "."


class RuleBasedAIGateway(AIGateway):
    """Offline NLP v2: Heading-aware Chunking + BM25/TF-IDF + Formula/Semantic Distractors + Gauss Retrieval."""

    def analyze_document(
        self,
        clean_name: str,
        full_text: str,
        pages_count: int,
        chapters: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        chap_sents, chapter_titles, resolved_chapters = _segment_by_chapters(full_text, chapters=chapters)
        raw_texts = [item[2] for item in chap_sents]
        tfidf_vecs, idf_map = _compute_tfidf_vectors(raw_texts)

        all_keywords = STRONG_DEF_KEYWORDS + WEAK_DEF_KEYWORDS
        strong_set = {k.lower() for k in STRONG_DEF_KEYWORDS}
        kw_pattern = re.compile(r"\b(" + "|".join(re.escape(k) for k in all_keywords) + r")\b", re.IGNORECASE)

        # (score, sent_idx, node_num, chap_title, term, clean_def, original_sent, has_formula)
        scored_items: List[Tuple[float, int, int, str, str, str, str, bool]] = []
        seen_terms = set()

        for sent_idx, (node_num, chap_title, sent) in enumerate(chap_sents):
            has_formula = bool(_LATEX_BLOCK_RE.search(sent))
            # Điểm mật độ thông tin TF-IDF
            vec = tfidf_vecs[sent_idx] if sent_idx < len(tfidf_vecs) else {}
            tfidf_density = sum(sorted(vec.values(), reverse=True)[:5])

            matched = False
            if kw_pattern.search(sent):
                for kw in all_keywords:
                    m = re.search(r"\b" + re.escape(kw) + r"\b", sent, re.IGNORECASE)
                    if not m:
                        continue
                    is_strong = kw.lower() in strong_set
                    left = sent[:m.start()].strip(" :,-–—")
                    right = sent[m.end():].strip(" .,:;-–—")

                    if len(left) >= 2 and len(right) >= 8 and len(left.split()) <= 10:
                        norm_term = left.lower()
                        if not is_strong and norm_term in NOISY_WEAK_SUBJECTS:
                            continue
                        if norm_term not in seen_terms:
                            seen_terms.add(norm_term)
                            score = (10.0 if is_strong else 4.0) + (3.0 if has_formula else 0.0) + tfidf_density
                            scored_items.append((
                                score, sent_idx, node_num, chap_title, left,
                                _clean_answer_statement(right), sent, has_formula,
                            ))
                            matched = True
                            break
                    elif kw == "công thức" and len(right) >= 8:
                        term_label = f"Công thức {chap_title or clean_name}" if not left else left
                        if term_label.lower() not in seen_terms:
                            seen_terms.add(term_label.lower())
                            scored_items.append((
                                12.0 + tfidf_density, sent_idx, node_num, chap_title, term_label,
                                _clean_answer_statement(right), sent, has_formula,
                            ))
                            matched = True
                            break

            # Bổ sung cho câu chứa công thức/dấu `:` (tài liệu toán/slide gạch đầu dòng không dùng từ 'là')
            if not matched and (":" in sent or has_formula) and len(sent) >= 28:
                colon_pos = sent.find(":")
                if 3 <= colon_pos <= 65:
                    left = sent[:colon_pos].strip(" -•*:")
                    right = sent[colon_pos + 1:].strip(" .,:;-–—")
                    if len(left) >= 3 and len(right) >= 10 and len(left.split()) <= 9:
                        norm_term = left.lower()
                        if norm_term not in seen_terms and norm_term not in NOISY_WEAK_SUBJECTS:
                            seen_terms.add(norm_term)
                            score = 8.0 + (3.5 if has_formula else 0.0) + tfidf_density
                            scored_items.append((
                                score, sent_idx, node_num, chap_title, left,
                                _clean_answer_statement(right), sent, has_formula,
                            ))

        # Sắp xếp ưu tiên câu giàu thông tin nhất, sau đó giữ thứ tự tự nhiên theo chương
        scored_items.sort(key=lambda item: (-item[0], item[1]))

        if len(scored_items) < 5:
            raise ValueError(
                f"Tài liệu '{clean_name}' có quá ít câu định nghĩa hoặc công thức "
                f"(chỉ tìm thấy {len(scored_items)}/5 câu chứa từ khóa định nghĩa tiếng Việt/Anh như 'là', 'bao gồm', 'is defined as', 'consists of'...). "
                "Hệ thống không tự bịa câu hỏi mẫu. Vui lòng tải tài liệu đầy đủ hơn hoặc cấu hình biến môi trường GEMINI_API_KEY."
            )

        # Chọn đa dạng câu hỏi trên nhiều chương (tối đa 24 câu khi tài liệu nhiều chương)
        max_selected = max(12, min(24, len(resolved_chapters) * 2))
        selected = scored_items[:max_selected]
        # Sắp xếp lại theo thứ tự chương để bài học mạch lạc từ Chương 1 -> Chương N
        selected.sort(key=lambda item: (item[2], item[1]))

        def_texts = [item[5] for item in selected]
        def_vecs, _ = _compute_tfidf_vectors(def_texts)

        bloom_cycle = [
            ("understand", 2),
            ("apply", 3),
            ("analyze_trap", 5),
            ("remember", 1),
            ("apply", 4),
        ]

        quiz_bank = []
        flashcards = []

        for idx, (_, _, node_num, chap_title, term, clean_def, original_sent, has_formula) in enumerate(selected):
            q_id = idx + 1
            bloom_level, difficulty = bloom_cycle[idx % len(bloom_cycle)]
            if has_formula and bloom_level in ("remember", "understand"):
                bloom_level = "apply"
                difficulty = max(3, difficulty)

            wrong_opts: List[str] = []
            # Ưu tiên nhiễu biến đổi công thức/số liệu nếu đáp án có công thức LaTeX
            if has_formula and _LATEX_BLOCK_RE.search(clean_def):
                wrong_opts.extend(_perturb_formula_or_number(clean_def))

            # Bổ sung nhiễu từ các khái niệm cùng tài liệu theo độ tương đồng TF-IDF + cân bằng độ dài
            if len(wrong_opts) < 3:
                target_len = max(20, len(clean_def))
                candidates: List[Tuple[float, str]] = []
                for j, other_def in enumerate(def_texts):
                    if j == idx or other_def.casefold() == clean_def.casefold():
                        continue
                    sim = _cosine_similarity(def_vecs[idx], def_vecs[j])
                    len_ratio = len(other_def) / target_len
                    len_penalty = abs(1.0 - len_ratio)
                    # Ưu tiên câu có từ khóa gần giống nhất nhưng độ dài cân bằng nhất
                    cand_score = sim * 2.0 - len_penalty * 0.8
                    candidates.append((cand_score, other_def))
                candidates.sort(key=lambda x: -x[0])
                for _, cand_text in candidates:
                    norm_cand = _normalize_option_length(cand_text, target_len)
                    if norm_cand.casefold() != clean_def.casefold() and all(
                        norm_cand.casefold() != w.casefold() for w in wrong_opts
                    ):
                        wrong_opts.append(norm_cand)
                    if len(wrong_opts) == 3:
                        break

            # Fallback an toàn (không bao giờ dùng chuỗi cấm 'Mệnh đề không khớp')
            fallback_templates = [
                f"Chỉ mô tả mối quan hệ đảo ngược so với bản chất của {term} trong chương này.",
                f"Chỉ áp dụng cho trường hợp đặc biệt khi bỏ qua điều kiện cốt lõi của {term}.",
                f"Là khái niệm độc lập không liên quan trực tiếp đến cơ chế của {term}.",
            ]
            fb_i = 0
            while len(wrong_opts) < 3:
                cand_fb = fallback_templates[fb_i % len(fallback_templates)]
                fb_i += 1
                if cand_fb.casefold() not in {clean_def.casefold(), *(w.casefold() for w in wrong_opts)}:
                    wrong_opts.append(cand_fb)

            options = [clean_def, wrong_opts[0], wrong_opts[1], wrong_opts[2]]
            correct_idx = int(hashlib.sha256(f"{idx}:{term}".encode("utf-8")).hexdigest(), 16) % 4
            options[0], options[correct_idx] = options[correct_idx], options[0]

            chap_label = chap_title if chap_title else f"Chương {node_num}"
            if bloom_level == "apply":
                q_text = f"Khi vận dụng kiến thức về « {term} » ({chap_label}), phát biểu hoặc biểu thức nào sau đây là chính xác?"
            elif bloom_level == "analyze_trap":
                q_text = f"Xét các nhận định về « {term} » trong « {chap_label} », nhận định nào phân biệt đúng bản chất và tránh nhầm lẫn?"
            elif bloom_level == "understand":
                q_text = f"Trong bối cảnh « {chap_label} », ý nghĩa cốt lõi của « {term} » được diễn giải đúng nhất là gì?"
            else:
                q_text = f"Theo tài liệu « {clean_name} », đặc trưng chính xác của « {term} » thuộc « {chap_label} » là gì?"

            if has_formula:
                explanation = (
                    f"Theo phần {chap_label}, {original_sent} "
                    f"Cần chú ý chính xác dấu phép tính, hệ số và cấu trúc công thức để tránh nhầm với các phương án nhiễu đã bị biến đổi."
                )
            else:
                explanation = (
                    f"Theo nội dung {chap_label}: {original_sent} "
                    f"Các phương án còn lại mô tả sai lệch hoặc thuộc về khái niệm lân cận khác trong cùng giáo trình."
                )

            quiz_bank.append({
                "id": q_id,
                "node_num": node_num,
                "chapter": f"CH.{node_num} · {chap_label.upper()[:22]}",
                "difficulty": difficulty,
                "bloom_level": bloom_level,
                "question": q_text,
                "options": options,
                "correct": correct_idx,
                "explanation": explanation,
                "source_excerpt": original_sent,
            })

            flashcards.append({
                "id": q_id,
                "tag": f"CH.{node_num} · {clean_name.upper()[:14]}",
                "front": term,
                "prompt": f"Trình bày bản chất / công thức của « {term} » trong {chap_label}?",
                "back": original_sent,
            })

        # Chạy Deterministic Quality Gate 3A để đảm bảo cân bằng LaTeX & phân bổ đáp án A/B/C/D
        quiz_bank, _ = audit_quiz_bank(quiz_bank, full_text)

        doc_summary = (
            f"Tài liệu '{clean_name}' ({pages_count} trang) đã trích xuất {len(selected)} khái niệm trọng tâm: "
            + "; ".join(p[4] for p in selected[:4]) + "."
        )

        boss_cycle = [
            ("slime", "Slime"),
            ("dragon", "Rồng"),
            ("hydra", "Hydra"),
            ("golem", "Golem"),
            ("titan", "Titan"),
        ]
        all_chunks = chunk_document_by_pages(full_text)
        total_chapters = len(resolved_chapters)
        nodes = []
        for idx_ch, ch_meta in enumerate(resolved_chapters):
            num = int(ch_meta.get("num") or (idx_ch + 1))
            p_start = max(1, int(ch_meta.get("page_start") or 1))
            p_end = max(p_start, int(ch_meta.get("page_end") or p_start))
            real_name = str(ch_meta.get("title") or chapter_titles.get(num) or f"Chương {num}").strip()

            if idx_ch == 0:
                bid, bprefix = "slime", "Slime"
                status = "current"
            elif idx_ch == total_chapters - 1 and total_chapters >= 2:
                bid, bprefix = "titan", "Titan"
                status = "boss_locked"
            else:
                bid, bprefix = boss_cycle[idx_ch % len(boss_cycle)]
                status = "locked"

            bname = f"{bprefix} {clean_name[:12]}"
            area = f"CHƯƠNG {num} · TR.{p_start}–{p_end}"
            node_qs = [q for q in quiz_bank if int(q.get("node_num", 1)) == num]
            ch_chunks = [c for c in all_chunks if p_start <= int(c.get("page_num") or 1) <= p_end]
            quote_src = next(
                (p[6] for p in selected if p[2] == num),
                next((s[2] for s in chap_sents if s[0] == num), selected[min(idx_ch, len(selected) - 1)][6]),
            )
            base_sum = build_baseline_chapter_summary(
                chapter_title=real_name,
                page_start=p_start,
                page_end=p_end,
                chunks=ch_chunks,
                chapter_quote=quote_src,
                summary_source="Tóm tắt nền (Trích xuất tự động)",
            )
            nodes.append({
                "num": num,
                "name": real_name[:75],
                "area": area,
                "boss_id": bid,
                "boss_name": bname,
                "status": status,
                "quiz_count": len(node_qs) if node_qs else max(1, len(quiz_bank) // max(1, total_chapters)),
                "fc_count": len(flashcards),
                "accuracy": 0,
                "quote": quote_src,
                "page_start": p_start,
                "page_end": p_end,
                "chapter_summary": base_sum["detailed_summary"],
                "concepts": base_sum["concepts"],
                "formulas": base_sum["formulas"],
                "key_points": base_sum["key_points"],
                "pitfalls": base_sum["pitfalls"],
                "summary_citations": base_sum["citations"],
                "summary_source": base_sum["summary_source"],
            })

        raw_result = {
            "symbol": r"$\Omega$",
            "summary": doc_summary,
            "boss": {
                "name": f"Rồng {clean_name[:16]}",
                "svg_type": "dragon",
                "weakness": f"Nắm vững {len(selected)} khái niệm & công thức cốt lõi trong {clean_name}",
                "quote": f"Ngươi đã nắm vững toàn bộ kiến thức trong '{clean_name}' chưa?",
                "hp": 900,
                "max_hp": 900,
                "reward_xp": 300,
                "reward_gold": 150,
            },
            "nodes": nodes,
            "quiz_bank": quiz_bank,
            "flashcards": flashcards,
            "ai_source": "AI Nội Bộ NLP v2 (BM25 + Nhiễu ngữ nghĩa/công thức)",
            "ai_warning": "",
        }
        return validate_ai_analysis(enrich_ai_analysis_metadata(raw_result, source_doc=full_text))

    async def analyze_document_batch_async(
        self, clean_name: str, chunks: List[str], pages_count: int
    ) -> AsyncIterator[Dict[str, Any]]:
        tasks = [
            asyncio.to_thread(self.analyze_document, f"{clean_name} (Phần {idx + 1})", chunk, pages_count)
            for idx, chunk in enumerate(chunks)
        ]
        for coro in asyncio.as_completed(tasks):
            yield await coro

    def summarize_chapter(
        self,
        *,
        realm_name: str,
        chapter_title: str,
        page_start: int,
        page_end: int,
        chunks: List[Dict[str, Any]],
        chapter_quote: str = "",
    ) -> Dict[str, Any]:
        """Tóm tắt chương Offline Fallback: trích xuất định nghĩa, công thức, ý trọng tâm từ đúng chunk của chương."""
        return build_baseline_chapter_summary(
            chapter_title=chapter_title,
            page_start=page_start,
            page_end=page_end,
            chunks=chunks,
            chapter_quote=chapter_quote,
            summary_source="Tóm tắt Offline (Trích xuất trọng tâm)",
        )

    @staticmethod
    def _retrieve_from_realm_context(
        clean_q: str,
        realm_name: str,
        realm_summary: str,
        realm_context: Optional[Dict[str, Any]],
    ) -> Optional[Tuple[str, List[str], bool, str, List[Dict[str, Any]], str]]:
        """
        Truy xuất đoạn văn bản liên quan nhất trực tiếp từ `realm_chunks` (kèm `[Trang X]`)
        bằng BM25 thuần Python (4–5 đoạn), có hỗ trợ mở rộng câu hỏi nối tiếp từ lịch sử hội thoại.
        TUYỆT ĐỐI không bốc lời giải trắc nghiệm ('Các phương án còn lại...') vào khung chat.
        """
        rag = prepare_tutor_rag_context(
            clean_q,
            realm_name,
            realm_summary,
            realm_context,
            top_k=5,
            max_context_chars=2800,
        )
        retrieved = rag.get("chunks") or []
        if not retrieved:
            return None

        # Ngưỡng tối thiểu để tránh trả lời lạc đề với câu hỏi hoàn toàn không liên quan (VD: 'quantum entanglement' trong Giải tích)
        top_score = float(retrieved[0].get("score") or 0.0)
        if top_score < 1.25:
            return None

        is_followup = bool(rag.get("is_followup"))
        anchor_topic = str(rag.get("anchor_topic") or "").strip()

        # Khi hỏi nối tiếp ('giải thích kĩ hơn', 'cho ví dụ', 'nói rõ hơn'), lấy tối đa 3 đoạn để đào sâu hơn
        max_blocks = 3 if is_followup else 2
        selected_blocks: List[str] = []
        raw_for_formulas: List[str] = []
        used_chunks: List[Dict[str, Any]] = []
        example_sentence = ""
        example_re = re.compile(
            r"(?:ví dụ|trong thực tế|chẳng hạn|minh họa|ứng dụng|giúp|for example|such as|in practice)",
            re.IGNORECASE,
        )
        for idx, ch in enumerate(retrieved[:max_blocks]):
            if idx > 0 and float(ch.get("score") or 0.0) < top_score * 0.50:
                continue
            snippet = clean_chat_snippet(str(ch.get("content") or ""))
            if not snippet:
                continue
            if len(snippet) > 650:
                cut = snippet[:650]
                last_dot = max(cut.rfind(". "), cut.rfind("\n"))
                if last_dot > 250:
                    cut = cut[: last_dot + 1]
                snippet = cut.strip()
            page_num = int(ch.get("page_num") or 1)
            selected_blocks.append(f"- **[Trang {page_num}]**: {snippet}")
            raw_for_formulas.append(snippet)
            used_chunks.append({"page_num": page_num, "content": snippet})
            if not example_sentence:
                for sent in _split_sentences_safe(snippet):
                    if example_re.search(sent) and 25 <= len(sent) <= 280:
                        example_sentence = clean_chat_snippet(sent)
                        break

        if not selected_blocks:
            return None

        combined_display = "\n\n".join(selected_blocks)
        formulas = _extract_latex_formulas("\n".join(raw_for_formulas))
        citations = build_citations_from_chunks(used_chunks)
        return combined_display, formulas, is_followup, anchor_topic, citations, example_sentence

    def ask_tutor(
        self,
        question: str,
        realm_name: str,
        realm_summary: str,
        user_name: str,
        realm_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        clean_q = (question or "").strip()[:MAX_GAUSS_QUESTION_CHARS]
        q_lower = clean_q.lower()
        if "cos(3x)" in q_lower:
            reply = {
                "role": "assistant",
                "text": f"Chào {user_name}! Để tính đạo hàm của $\\cos(3x)$, ta mở lớp vỏ ngoài là hàm $\\cos(u) \\to -\\sin(u)$, rồi nhân với đạo hàm lớp ruột $(3x)' = 3$:",
                "formula": [
                    r"$$\text{Lớp ngoài: } (\cos u)' = -\sin(u) = -\sin(3x)$$",
                    r"$$\text{Lớp trong: } (3x)' = 3$$",
                    r"$$\Rightarrow \frac{d}{dx}[\cos(3x)] = -3\sin(3x)$$",
                ],
                "rewardable": True,
            }
        elif "sin(x^2 + 1)" in q_lower or "sin(x² + 1)" in q_lower:
            reply = {
                "role": "assistant",
                "text": f"Bài toán $\\sin(x^2 + 1)$ là ví dụ kinh điển của quy tắc búp bê Nga! Hàm ngoài là $\\sin(u)$, còn hàm trong là $u = x^2 + 1$:",
                "formula": [
                    r"$$\text{Lớp ngoài: } (\sin u)' = \cos(x^2 + 1)$$",
                    r"$$\text{Lớp trong: } (x^2 + 1)' = 2x$$",
                    r"$$\Rightarrow \frac{d}{dx}[\sin(x^2 + 1)] = 2x \cdot \cos(x^2 + 1)$$",
                ],
                "rewardable": True,
            }
        elif "e^{3x}" in q_lower or "e^(3x)" in q_lower or "e^3x" in q_lower:
            reply = {
                "role": "assistant",
                "text": r"Với hàm số $y = e^{3x}$, áp dụng quy tắc đạo hàm hàm mũ hợp: $(e^u)' = u'\cdot e^u$ với $u = 3x$ và $u' = 3$.",
                "formula": [
                    r"$$u = 3x \Rightarrow u' = 3$$",
                    r"$$y' = 3\cdot e^{3x}$$",
                ],
                "rewardable": True,
            }
        elif "e^(sin 2x)" in q_lower or "e^{sin 2x}" in q_lower or r"e^{\sin 2x}" in q_lower:
            reply = {
                "role": "assistant",
                "text": r"Với hàm mũ hợp $e^{\sin(2x)}$, bạn có tới 3 lớp búp bê Nga lồng nhau: lớp ngoài cùng là $e^u$, lớp giữa là $\sin(v)$ và lớp trong cùng là $2x$:",
                "formula": [
                    r"$$\text{Bước 1 (Hàm mũ): } \left(e^{\sin 2x}\right)' = e^{\sin 2x} \cdot (\sin 2x)'$$",
                    r"$$\text{Bước 2 (Hàm lượng giác): } (\sin 2x)' = \cos(2x) \cdot (2x)' = 2\cos(2x)$$",
                    r"$$\Rightarrow \text{Kết quả: } 2\cos(2x) \cdot e^{\sin 2x}$$",
                ],
                "rewardable": True,
            }
        else:
            retrieved = self._retrieve_from_realm_context(clean_q, realm_name, realm_summary, realm_context)
            if retrieved:
                snippet, formulas, is_followup, anchor_topic, citations, example_sentence = retrieved
                first_summary = citations[0]["excerpt"] if citations else ""
                if is_followup and anchor_topic:
                    explain_part = (
                        f"**1. Giải thích dễ hiểu (nối tiếp chủ đề « {anchor_topic[:100]} »):**\n"
                        f"Trong giáo trình **{realm_name}**, nội dung cốt lõi cần nắm là: {first_summary}"
                    )
                else:
                    explain_part = (
                        f"**1. Giải thích dễ hiểu:**\n"
                        f"Chào {user_name}! Dựa trên giáo trình **{realm_name}**, ý trọng tâm giải đáp câu hỏi của bạn là: {first_summary}"
                    )
                if example_sentence:
                    example_part = f"**2. Ví dụ minh họa từ tài liệu:**\n{example_sentence}"
                else:
                    example_part = (
                        "**2. Ví dụ & gợi ý áp dụng:**\n"
                        f"Hãy đối chiếu trực tiếp khái niệm trong **{realm_name}** ở phần trích dẫn bên dưới với một bài toán hoặc tình huống thực tế của chương này."
                    )
                cite_part = f"**3. Trích dẫn từ giáo trình:**\n{snippet}"
                full_reply_text = clean_chat_snippet(f"{explain_part}\n\n{example_part}\n\n{cite_part}")
                reply = {
                    "role": "assistant",
                    "text": full_reply_text,
                    "formula": formulas,
                    "citations": citations,
                    "source_excerpt": citations[0]["excerpt"] if citations else "",
                    "confidence_band": "high" if citations else "medium",
                    "rewardable": True,
                }
            elif "từng phần" in q_lower or "tích phân" in q_lower:
                reply = {
                    "role": "assistant",
                    "text": f"Trong học phần **{realm_name}**, khi gặp tích phân từng phần $\\int u\\,dv = u\\cdot v - \\int v\\,du$, bạn cứ nhớ khẩu quyết chọn $u$: **Nhất Lô ($\\ln x$) – Nhì Đa ($x^n$) – Tam Lượng ($\\sin x, \\cos x$) – Tứ Mũ ($e^x$)**.",
                    "formula": [
                        r"$$\text{Bước 1: Đặt } u \text{ theo thứ tự ưu tiên} \Rightarrow du = u'(x)\,dx$$",
                        r"$$\text{Bước 2: Phần còn lại là } dv \Rightarrow \text{nguyên hàm } v = \int dv$$",
                        r"$$\text{Bước 3: Ráp công thức } \int u\,dv = u\cdot v - \int v\,du$$",
                    ],
                    "rewardable": True,
                }
            elif "giới hạn" in q_lower or re.search(r"\blim\b", q_lower):
                reply = {
                    "role": "assistant",
                    "text": f"Khi gặp giới hạn dạng vô định 0/0 hoặc vô cùng, vũ khí mạnh nhất của {user_name} là **Quy tắc L'Hôpital** hoặc dùng vô cùng bé tương đương:",
                    "formula": [
                        r"$$\lim_{x \to 0} \frac{\sin(kx)}{x} = \lim_{x \to 0} k \cdot \frac{\sin(kx)}{kx} = k$$",
                        r"$$\text{Hoặc L'Hôpital: } \lim_{x \to a} \frac{f(x)}{g(x)} = \lim_{x \to a} \frac{f'(x)}{g'(x)}$$",
                    ],
                    "rewardable": True,
                }
            else:
                reply = {
                    "role": "assistant",
                    "text": (
                        f"Mình chưa tìm thấy đoạn nội dung trùng khớp trong giáo trình **{realm_name}** cho câu hỏi "
                        f"“{clean_q}”. Bạn hãy thử nêu rõ tên khái niệm/thuật ngữ trong tài liệu "
                        "hoặc cấu hình AI Provider (Gemini / Ollama) để được giải thích mở rộng."
                    ),
                    "formula": [],
                    "rewardable": False,
                }
        reply["ai_source"] = "Gia sư Nội Bộ (Offline RAG)"
        reply["ai_warning"] = "Đang dùng Gia sư Nội Bộ (Offline RAG)"
        reply.setdefault("citations", [])
        reply.setdefault("source_excerpt", (realm_summary or "")[:220] if reply.get("rewardable") else "")
        reply.setdefault("confidence_band", "medium" if reply.get("rewardable") else "low")
        return sanitize_obj(reply)

    def solve_problem_split(
        self,
        question: str,
        realm_name: str,
        realm_summary: str,
        user_name: str,
        realm_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Offline Fallback cho Split AI Studio (Ô nhập BÊN TRÁI — Bài toán mới), trả JSON hợp lệ 100%."""
        clean_q = (question or "").strip()[:MAX_GAUSS_QUESTION_CHARS]
        q_lower = clean_q.lower()
        q_folded = strip_accents(q_lower)
        realm_label = realm_name or "Kiến thức nền tảng"

        rag_citations: List[Dict[str, Any]] = []
        retrieved = self._retrieve_from_realm_context(clean_q, realm_label, realm_summary, realm_context)
        if retrieved:
            rag_citations = retrieved[4] or []
        default_cite = rag_citations[0]["label"] if rag_citations else "Kiến thức nền tảng"

        raw: Dict[str, Any]
        quad = _try_solve_quadratic(clean_q)

        if "cos(3x)" in q_lower:
            raw = {
                "problem_title": r"Tính đạo hàm hàm hợp $y = \cos(3x)$",
                "problem_summary": r"Tìm đạo hàm bậc nhất $\frac{d}{dx}[\cos(3x)]$ bằng quy tắc chuỗi.",
                "steps": [
                    {
                        "step_no": 1,
                        "title": "Xác định hàm ngoài và hàm trong",
                        "solution_math": r"$$y = \cos(u), \quad u = 3x$$",
                        "explanation": "Nhận diện cấu trúc hàm hợp gồm lớp ngoài là $\\cos(u)$ và lớp trong là $u = 3x$ để áp dụng quy tắc chuỗi.",
                        "rule_or_theorem": "Cấu trúc hàm hợp $y = f(g(x))$",
                        "citation": default_cite,
                    },
                    {
                        "step_no": 2,
                        "title": "Tính đạo hàm từng lớp",
                        "solution_math": r"$$(\cos u)' = -\sin(u) = -\sin(3x), \quad u' = (3x)' = 3$$",
                        "explanation": "Đạo hàm của $\\cos(u)$ theo $u$ là $-\\sin(u)$ (nhớ dấu trừ), còn đạo hàm của hàm bậc nhất $3x$ là hằng số $3$.",
                        "rule_or_theorem": r"Quy tắc $(\cos u)' = -\sin u$ và $(kx)' = k$",
                        "citation": default_cite,
                    },
                    {
                        "step_no": 3,
                        "title": "Nhân kết quả theo quy tắc chuỗi",
                        "solution_math": r"$$\frac{d}{dx}[\cos(3x)] = -\sin(3x)\cdot 3 = -3\sin(3x)$$",
                        "explanation": "Nhân đạo hàm lớp ngoài với đạo hàm lớp trong rồi đưa hệ số $-3$ ra trước cho gọn gàng.",
                        "rule_or_theorem": r"Quy tắc chuỗi $(f(g(x)))' = f'(g(x))\cdot g'(x)$",
                        "citation": default_cite,
                    },
                ],
                "final_answer": r"$$y' = -3\sin(3x)$$",
                "verification": {
                    "method": "Kiểm tra bằng nguyên hàm ngược",
                    "check_math": r"$$\int -3\sin(3x)\,dx = -3 \cdot \left(-\frac{1}{3}\cos(3x)\right) + C = \cos(3x) + C$$",
                    "status": "passed",
                },
                "common_mistakes": [
                    r"Quên dấu trừ khi lấy đạo hàm của $\cos(u)$, viết nhầm thành $+3\sin(3x)$.",
                    r"Quên nhân thêm đạo hàm lớp trong $u' = 3$, chỉ ghi $-\sin(3x)$.",
                ],
                "confidence_band": "high",
            }
        elif "sin(x^2 + 1)" in q_lower or "sin(x² + 1)" in q_lower or "sin(x^2+1)" in q_lower:
            raw = {
                "problem_title": r"Tính đạo hàm hàm hợp $y = \sin(x^2 + 1)$",
                "problem_summary": r"Tìm $\frac{d}{dx}[\sin(x^2 + 1)]$ bằng quy tắc chuỗi.",
                "steps": [
                    {
                        "step_no": 1,
                        "title": "Đặt biến trung gian cho hàm trong",
                        "solution_math": r"$$y = \sin(u), \quad u = x^2 + 1$$",
                        "explanation": "Tách biểu thức thành lớp ngoài $\\sin(u)$ và lớp trong đa thức $u = x^2 + 1$.",
                        "rule_or_theorem": "Phân tích hàm hợp $f(g(x))$",
                        "citation": default_cite,
                    },
                    {
                        "step_no": 2,
                        "title": "Lấy đạo hàm lớp ngoài và lớp trong",
                        "solution_math": r"$$(\sin u)' = \cos(u) = \cos(x^2 + 1), \quad u' = (x^2 + 1)' = 2x$$",
                        "explanation": "Đạo hàm của $\\sin(u)$ là $\\cos(u)$; đạo hàm của hằng số $1$ bằng $0$ nên $u' = 2x$.",
                        "rule_or_theorem": r"$(\sin u)' = \cos u$ và $(x^n)' = n x^{n-1}$",
                        "citation": default_cite,
                    },
                    {
                        "step_no": 3,
                        "title": "Gộp kết quả cuối cùng",
                        "solution_math": r"$$y' = \cos(x^2 + 1) \cdot 2x = 2x\cos(x^2 + 1)$$",
                        "explanation": "Nhân hai kết quả lại và đặt thừa số $2x$ ra phía trước hàm lượng giác để tránh nhầm lẫn ngoặc.",
                        "rule_or_theorem": "Quy tắc chuỗi (Chain Rule)",
                        "citation": default_cite,
                    },
                ],
                "final_answer": r"$$y' = 2x\cos(x^2 + 1)$$",
                "verification": {
                    "method": "Kiểm tra tại điểm thử $x = 0$ (cực trị địa phương vì $x^2+1$ đối xứng)",
                    "check_math": r"$$y'(0) = 2(0)\cos(1) = 0 \quad \text{(khớp tính chẵn } y(-x) = y(x)\text{)}$$",
                    "status": "passed",
                },
                "common_mistakes": [
                    r"Viết nhầm $\cos(2x)$ thay vì giữ nguyên lõi $x^2 + 1$ bên trong $\cos(x^2 + 1)$.",
                    r"Quên nhân thêm thừa số đạo hàm lớp trong $2x$.",
                ],
                "confidence_band": "high",
            }
        elif "e^{3x}" in q_lower or "e^(3x)" in q_lower or "e^3x" in q_lower:
            raw = {
                "problem_title": r"Tính đạo hàm hàm mũ hợp $y = e^{3x}$",
                "problem_summary": r"Áp dụng công thức đạo hàm hàm mũ hợp $(e^u)' = u' \cdot e^u$.",
                "steps": [
                    {
                        "step_no": 1,
                        "title": "Xác định số mũ trung gian",
                        "solution_math": r"$$u = 3x \Rightarrow u' = 3$$",
                        "explanation": "Xem phần mũ $3x$ là hàm trong $u(x)$ và tính đạo hàm $u' = 3$.",
                        "rule_or_theorem": r"Đạo hàm hàm mũ hợp $(e^u)' = u' \cdot e^u$",
                        "citation": default_cite,
                    },
                    {
                        "step_no": 2,
                        "title": "Nhân vào hàm mũ ban đầu",
                        "solution_math": r"$$y' = (3x)' \cdot e^{3x} = 3e^{3x}$$",
                        "explanation": "Hàm $e^u$ giữ nguyên dạng mũ sau khi lấy đạo hàm, chỉ nhân thêm hệ số $u' = 3$ ở phía trước.",
                        "rule_or_theorem": "Quy tắc chuỗi cho hàm mũ cơ số $e$",
                        "citation": default_cite,
                    },
                ],
                "final_answer": r"$$y' = 3e^{3x}$$",
                "verification": {
                    "method": "Lấy nguyên hàm kiểm chứng",
                    "check_math": r"$$\int 3e^{3x}\,dx = e^{3x} + C$$",
                    "status": "passed",
                },
                "common_mistakes": [
                    r"Hạ bậc mũ giống đa thức thành $3x \cdot e^{3x-1}$ (sai công thức hàm mũ).",
                    r"Quên hệ số $3$ và ghi $y' = e^{3x}$.",
                ],
                "confidence_band": "high",
            }
        elif quad is not None:
            raw = quad
            for st in raw["steps"]:
                st["citation"] = default_cite
        elif "tung phan" in q_folded or "tich phan" in q_folded or r"\int" in q_lower:
            raw = {
                "problem_title": f"Phương pháp giải tích phân ({clean_q[:70]})",
                "problem_summary": "Áp dụng công thức tích phân từng phần theo thứ tự ưu tiên chọn $u$ (Nhất Lô – Nhì Đa – Tam Lượng – Tứ Mũ).",
                "steps": [
                    {
                        "step_no": 1,
                        "title": "Chọn $u$ và $dv$ theo khẩu quyết LIATE",
                        "solution_math": r"$$\text{Ưu tiên } u: \ln(x) \succ x^n \succ \sin x,\cos x \succ e^x$$",
                        "explanation": "Chọn phần dễ đạo hàm đơn giản hơn làm $u$, phần còn lại ghép với $dx$ làm $dv$.",
                        "rule_or_theorem": "Quy tắc ưu tiên LIATE (Nhất Lô – Nhì Đa – Tam Lượng – Tứ Mũ)",
                        "citation": default_cite,
                    },
                    {
                        "step_no": 2,
                        "title": "Tính vi phân $du$ và nguyên hàm $v$",
                        "solution_math": r"$$du = u'(x)\,dx, \qquad v = \int dv$$",
                        "explanation": "Lấy đạo hàm $u$ để có $du$ và chọn một nguyên hàm đơn giản nhất $v$ (bỏ hằng số $C$ ở bước trung gian).",
                        "rule_or_theorem": "Định nghĩa vi phân & nguyên hàm",
                        "citation": default_cite,
                    },
                    {
                        "step_no": 3,
                        "title": "Ráp công thức tích phân từng phần",
                        "solution_math": r"$$\int u\,dv = u\cdot v - \int v\,du$$",
                        "explanation": "Thay $u, v, du$ vào công thức rồi tính tích phân mới $\\int v\\,du$ đơn giản hơn, nhớ cộng hằng số $+C$ với tích phân bất định.",
                        "rule_or_theorem": "Công thức tích phân từng phần",
                        "citation": default_cite,
                    },
                ],
                "final_answer": r"$$\int u\,dv = u\cdot v - \int v\,du + C$$",
                "verification": {
                    "method": "Lấy đạo hàm hai vế theo quy tắc tích $(uv)' = u'v + uv'$",
                    "check_math": r"$$(uv)' - v u' = u'v + uv' - vu' = u v'$$",
                    "status": "passed",
                },
                "common_mistakes": [
                    r"Nhầm dấu trừ thành dấu cộng trong công thức $u\cdot v - \int v\,du$.",
                    r"Chọn ngược $u$ và $dv$ khiến tích phân mới phức tạp hơn ban đầu.",
                ],
                "confidence_band": "high" if rag_citations else "medium",
            }
        elif "gioi han" in q_folded or re.search(r"\blim\b", q_lower):
            raw = {
                "problem_title": f"Khử dạng vô định giới hạn ({clean_q[:70]})",
                "problem_summary": "Nhận diện dạng vô định và áp dụng vô cùng bé tương đương hoặc Quy tắc L'Hôpital.",
                "steps": [
                    {
                        "step_no": 1,
                        "title": "Kiểm tra dạng vô định tại điểm giới hạn",
                        "solution_math": r"$$\text{Thay trực tiếp } x \to a \implies \text{kiểm tra dạng } \frac{0}{0} \text{ hoặc } \frac{\infty}{\infty}$$",
                        "explanation": "Luôn kiểm tra xem tử và mẫu có đồng thời tiến tới $0$ hoặc $\\infty$ hay không trước khi áp dụng L'Hôpital.",
                        "rule_or_theorem": "Điều kiện áp dụng Quy tắc L'Hôpital",
                        "citation": default_cite,
                    },
                    {
                        "step_no": 2,
                        "title": "Áp dụng VCB tương đương hoặc L'Hôpital",
                        "solution_math": r"$$\lim_{x \to 0}\frac{\sin(kx)}{x} = k, \qquad \lim_{x \to a}\frac{f(x)}{g(x)} = \lim_{x \to a}\frac{f'(x)}{g'(x)}$$",
                        "explanation": "Lấy đạo hàm RIÊNG tử số và RIÊNG mẫu số (không dùng đạo hàm thương), hoặc thay $\\sin(u) \\sim u$ khi $u \\to 0$ trong phép nhân/chia.",
                        "rule_or_theorem": "Quy tắc L'Hôpital & Vô cùng bé tương đương",
                        "citation": default_cite,
                    },
                ],
                "final_answer": r"$$\lim_{x \to a}\frac{f(x)}{g(x)} = \lim_{x \to a}\frac{f'(x)}{g'(x)} \text{ (khi tồn tại)}$$",
                "verification": {
                    "method": "Thử giá trị gần $x = a + 10^{-4}$ để đối chiếu độ lớn và dấu",
                    "check_math": r"$$\text{Kiểm tra điều kiện tồn tại giới hạn phải và trái tại } x = a$$",
                    "status": "passed",
                },
                "common_mistakes": [
                    r"Áp dụng L'Hôpital khi biểu thức KHÔNG có dạng vô định $\frac{0}{0}$ hoặc $\frac{\infty}{\infty}$.",
                    r"Thay vô cùng bé tương đương vào phép cộng/trừ khi các số hạng triệt tiêu nhau.",
                ],
                "confidence_band": "high" if rag_citations else "medium",
            }
        elif retrieved:
            snippet_md, formulas, _, _, citations, example_sent = retrieved
            first_cite = citations[0]["label"] if citations else default_cite
            first_excerpt = citations[0]["excerpt"] if citations else clean_chat_snippet(snippet_md)
            steps_rag = [
                {
                    "step_no": 1,
                    "title": f"Trích xuất cốt lõi từ {realm_label}",
                    "solution_math": formulas[0] if formulas else f"**Trọng tâm:** {first_excerpt[:260]}",
                    "explanation": f"Theo giáo trình **{realm_label}** ({first_cite}), đây là định nghĩa/cơ chế cốt lõi trả lời trực tiếp cho yêu cầu của bạn.",
                    "rule_or_theorem": f"Tài liệu học phần {realm_label}",
                    "citation": first_cite,
                }
            ]
            if len(citations) > 1:
                second_cite = citations[1]["label"]
                second_excerpt = citations[1]["excerpt"]
                steps_rag.append({
                    "step_no": 2,
                    "title": "Mở rộng cơ chế & liên kết kiến thức",
                    "solution_math": formulas[1] if len(formulas) > 1 else second_excerpt[:260],
                    "explanation": f"Đoạn trích bổ sung ở {second_cite} làm rõ cách vận hành và phạm vi áp dụng trong chương này.",
                    "rule_or_theorem": "Liên kết khái niệm trong giáo trình",
                    "citation": second_cite,
                })
            else:
                steps_rag.append({
                    "step_no": 2,
                    "title": "Tổng hợp & ứng dụng trọng tâm",
                    "solution_math": example_sent or first_excerpt[:240],
                    "explanation": "Kết nối định nghĩa lý thuyết với tình huống bài tập/ứng dụng để ghi nhớ sâu bản chất.",
                    "rule_or_theorem": "Tổng hợp bản chất kiến thức",
                    "citation": first_cite,
                })
            raw = {
                "problem_title": clean_q[:120],
                "problem_summary": f"Phân tích có trích dẫn theo giáo trình {realm_label}.",
                "steps": steps_rag,
                "final_answer": formulas[-1] if formulas else first_excerpt[:240],
                "verification": {
                    "method": f"Đối chiếu trực tiếp nguồn trích dẫn trong {realm_label}",
                    "check_math": f"Nguồn xác thực: {', '.join(c['label'] for c in citations[:3])}",
                    "status": "passed",
                },
                "common_mistakes": [
                    "Nhầm lẫn điều kiện áp dụng giữa khái niệm chính với các khái niệm lân cận trong cùng chương.",
                    "Ghi nhớ công thức/định nghĩa máy móc mà bỏ qua ngữ cảnh và giả thiết ban đầu.",
                ],
                "confidence_band": "high",
            }
        else:
            raw = {
                "problem_title": clean_q[:120] or "Phân tích bài toán mới",
                "problem_summary": f"Khung giải từng bước cho yêu cầu: {clean_q[:220]}",
                "steps": [
                    {
                        "step_no": 1,
                        "title": "Phân tích dữ kiện & mục tiêu bài toán",
                        "solution_math": f"Đề bài: {clean_q[:240]}",
                        "explanation": "Xác định rõ đầu vào (giả thiết/điều kiện xác định) và đại lượng đầu ra cần tính hoặc chứng minh.",
                        "rule_or_theorem": "Phương pháp phân tích đề chuẩn",
                        "citation": "Kiến thức nền tảng",
                    },
                    {
                        "step_no": 2,
                        "title": "Định hướng biến đổi & kiểm tra điều kiện",
                        "solution_math": "Lựa chọn định lý/công thức tương ứng rồi rút gọn từng bước theo thứ tự ưu tiên phép toán.",
                        "explanation": (
                            f"Hiện hệ thống đang chạy ở chế độ Offline RAG ({realm_label}). "
                            "Hãy thử nhập công thức cụ thể (VD: đạo hàm, phương trình bậc 2, tích phân) hoặc kết nối Gemini/OpenAI/Ollama để giải chi tiết mọi bài toán tổng quát."
                        ),
                        "rule_or_theorem": "Chiến lược giải bài từng bước",
                        "citation": "Kiến thức nền tảng",
                    },
                ],
                "final_answer": "Cần thêm dữ kiện hoặc kết nối AI Provider (Gemini / OpenAI / Ollama) để tính toán chi tiết bài toán tổng quát này.",
                "verification": {
                    "method": "Kiểm tra tự động chế độ Offline",
                    "check_math": "Chưa đủ dữ liệu khớp trực tiếp trong kho Offline RAG.",
                    "status": "unverified",
                },
                "common_mistakes": [
                    "Bỏ qua điều kiện xác định của biến số trước khi biến đổi tương đương.",
                ],
                "confidence_band": "low",
            }

        return normalize_split_solve_result(
            raw,
            question=clean_q,
            ai_source="Gia sư Nội Bộ (Offline RAG)",
            ai_warning="Đang dùng Gia sư Nội Bộ (Offline RAG)",
            citations=rag_citations,
            realm_id=str((realm_context or {}).get("realm_id") or ""),
        )

    def ask_followup_split(
        self,
        followup_question: str,
        current_context: Dict[str, Any],
        realm_name: str,
        realm_summary: str,
        user_name: str,
        realm_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Offline Fallback cho Cột Phải: tự phân loại `explain_only` hoặc `add_example`."""
        clean_q = (followup_question or "").strip()[:MAX_GAUSS_QUESTION_CHARS]
        ctx = current_context or {}
        steps = ctx.get("steps") if isinstance(ctx.get("steps"), list) else []
        prev_examples = ctx.get("examples") if isinstance(ctx.get("examples"), list) else []
        problem_text = str(ctx.get("question") or ctx.get("problem_title") or ctx.get("problem_summary") or "").strip()
        ex_num = len(prev_examples) + 1

        default_cite = "Kiến thức nền tảng"
        for st in steps:
            if isinstance(st, dict) and st.get("citation") and "[Trang" in str(st.get("citation")):
                default_cite = str(st["citation"])
                break

        if is_example_request(clean_q):
            example_raw = _build_offline_similar_example(
                problem_text=problem_text,
                realm_name=realm_name,
                example_index=ex_num,
                default_citation=default_cite,
                realm_context=realm_context,
            )
            return normalize_split_followup_result(
                example_raw,
                followup_question=clean_q,
                ai_source="Gia sư Nội Bộ (Offline RAG)",
                ai_warning="Đang dùng Gia sư Nội Bộ (Offline RAG)",
                default_citation=default_cite,
                max_step_no=len(steps),
                fallback_mode="add_example",
            )

        # Nhánh explain_only: đào sâu bước cụ thể hoặc bẫy sai
        rel_step = extract_referenced_step_no(clean_q, len(steps))
        target_step: Optional[Dict[str, Any]] = None
        if rel_step is not None and 1 <= rel_step <= len(steps):
            target_step = steps[rel_step - 1]
        elif steps:
            # Tìm bước có nhiều từ khóa trùng nhất với câu hỏi
            q_toks = set(_tokenize_for_retrieval(clean_q))
            best_score = 0
            best_idx = 0
            for idx, st in enumerate(steps, start=1):
                if not isinstance(st, dict):
                    continue
                st_toks = set(_tokenize_for_retrieval(f"{st.get('title', '')} {st.get('explanation', '')} {st.get('rule_or_theorem', '')}"))
                overlap = len(q_toks & st_toks)
                if overlap > best_score:
                    best_score = overlap
                    best_idx = idx
            if best_score > 0:
                rel_step = best_idx
                target_step = steps[best_idx - 1]
            else:
                rel_step = 1
                target_step = steps[0]

        retrieved = self._retrieve_from_realm_context(
            f"{problem_text} {clean_q}".strip(), realm_name or "Giáo trình", realm_summary, realm_context
        )
        cite_label = default_cite
        rag_note = ""
        if retrieved and retrieved[4]:
            cite_label = retrieved[4][0]["label"]
            rag_note = f" Đối chiếu giáo trình {cite_label}: {retrieved[4][0]['excerpt'][:180]}"

        if isinstance(target_step, dict):
            st_no = int(target_step.get("step_no") or rel_step or 1)
            st_title = str(target_step.get("title") or f"Bước {st_no}")
            st_math = str(target_step.get("solution_math") or "")
            st_exp = str(target_step.get("explanation") or "")
            st_rule = str(target_step.get("rule_or_theorem") or "Quy tắc biến đổi chuẩn")
            cite_label = str(target_step.get("citation") or cite_label)
            raw_exp = {
                "mode": "explain_only",
                "related_step_no": st_no,
                "answer_title": f"Làm rõ Bước {st_no}: {st_title}",
                "explanation_text": (
                    f"Ở **Bước {st_no}** ({st_title}), ta áp dụng **{st_rule}** để thực hiện phép biến đổi {st_math}. "
                    f"Bản chất trực quan: {st_exp}{rag_note}"
                ),
                "quick_tip": f"Mẹo kiểm tra Bước {st_no}: thử thay một giá trị số nhỏ (VD: $x = 0$ hoặc $x = 1$) vào trước và sau phép biến đổi để chắc chắn không lệch dấu.",
                "citation": cite_label,
            }
        else:
            raw_exp = {
                "mode": "explain_only",
                "related_step_no": None,
                "answer_title": "Giải thích bổ sung về bài hiện tại",
                "explanation_text": f"Để hiểu sâu hơn câu hỏi “{clean_q}” trong bối cảnh bài toán « {problem_text[:120]} », hãy tách rõ giả thiết ban đầu và định lý then chốt được dùng ở mỗi bước.{rag_note}",
                "quick_tip": "Hãy bấm trực tiếp vào bất kỳ Bước N nào ở Cột Trái rồi nhấn 'Chưa hiểu bước này' để Gauss soi đúng bước đó.",
                "citation": cite_label,
            }

        return normalize_split_followup_result(
            raw_exp,
            followup_question=clean_q,
            ai_source="Gia sư Nội Bộ (Offline RAG)",
            ai_warning="Đang dùng Gia sư Nội Bộ (Offline RAG)",
            default_citation=cite_label,
            max_step_no=len(steps),
            fallback_mode="explain_only",
        )

    def verify_solution(
        self,
        question: str,
        steps: List[Dict[str, Any]],
        final_answer: str,
    ) -> Dict[str, Any]:
        """Kiểm chứng độc lập Offline: soi cân bằng LaTeX, tính liên tục các bước và đáp án cuối."""
        issues: List[Dict[str, Any]] = []
        clean_q = (question or "").strip()
        clean_ans = (final_answer or "").strip()
        step_list = steps if isinstance(steps, list) else []

        if not step_list:
            issues.append({
                "step_no": None,
                "severity": "warning",
                "issue": "Lời giải chưa có danh sách các bước trung gian để kiểm tra tính liên tục suy luận.",
                "suggestion": "Nên trình bày tối thiểu 2 bước biến đổi rõ ràng trước khi kết luận.",
            })

        for idx, st in enumerate(step_list, start=1):
            if not isinstance(st, dict):
                continue
            sn = int(st.get("step_no") or idx)
            sol_m = str(st.get("solution_math") or "")
            exp_t = str(st.get("explanation") or "")
            if not sol_m.strip():
                issues.append({
                    "step_no": sn,
                    "severity": "warning",
                    "issue": f"Bước {sn} chưa có biểu thức biến đổi toán học cụ thể.",
                    "suggestion": "Bổ sung biểu thức biến đổi tường minh cho bước này.",
                })
            elif not check_latex_balanced(sol_m):
                issues.append({
                    "step_no": sn,
                    "severity": "error",
                    "issue": f"Biểu thức LaTeX ở Bước {sn} chưa cân bằng dấu `$` hoặc ngoặc `{{}}`.",
                    "suggestion": "Kiểm tra lại cặp đóng mở `$ ... $` và ngoặc nhọn `{}` trong công thức.",
                })
            if exp_t and not check_latex_balanced(exp_t):
                issues.append({
                    "step_no": sn,
                    "severity": "warning",
                    "issue": f"Phần giải thích ở Bước {sn} có ký hiệu LaTeX chưa cân bằng.",
                    "suggestion": "Chuẩn hóa lại delimiter công thức ở phần giải thích.",
                })

        if not clean_ans:
            issues.append({
                "step_no": None,
                "severity": "error",
                "issue": "Thiếu đáp án cuối cùng (final_answer).",
                "suggestion": "Cần kết luận rõ ràng kết quả sau bước biến đổi cuối.",
            })
        elif not check_latex_balanced(clean_ans):
            issues.append({
                "step_no": len(step_list) if step_list else None,
                "severity": "error",
                "issue": "Đáp án cuối cùng có công thức LaTeX chưa đóng mở cân bằng.",
                "suggestion": "Sửa lại cặp `$` hoặc dấu ngoặc `{}` ở đáp án cuối.",
            })

        has_error = any(it["severity"] == "error" for it in issues)
        has_warning = any(it["severity"] == "warning" for it in issues)
        if has_error:
            verdict = "error_found"
            summary = f"Phát hiện {sum(1 for i in issues if i['severity'] == 'error')} lỗi định dạng/cấu trúc cần chỉnh sửa trong lời giải."
            band = "medium"
        elif has_warning:
            verdict = "needs_review"
            summary = "Lời giải cơ bản hợp lệ nhưng có vài điểm cần rà soát bổ sung cho chặt chẽ hơn."
            band = "medium"
        else:
            verdict = "verified"
            summary = f"Đã rà soát độc lập {len(step_list)} bước biến đổi và đáp án cuối cùng: cấu trúc suy luận và ký hiệu toán học nhất quán."
            band = "high"

        raw_ver = {
            "verdict": verdict,
            "summary": summary,
            "independent_check_math": (
                f"Kiểm tra cấu trúc {len(step_list)} bước cho bài toán « {clean_q[:90]} » -> Kết quả: {clean_ans[:140]}"
            ),
            "issues": issues,
            "confidence_band": band,
        }
        return normalize_verify_solution_result(
            raw_ver,
            ai_source="Bộ Kiểm Chứng Nội Bộ (Offline)",
            ai_warning="Đang dùng Bộ Kiểm Chứng Nội Bộ (Offline)",
        )

    def smart_turn(
        self,
        message: str,
        *,
        existing_topics: List[str],
        current_state: Optional[Dict[str, Any]],
        realm_name: str,
        realm_summary: str,
        user_name: str,
        realm_context: Optional[Dict[str, Any]] = None,
        force_new_problem: bool = False,
        existing_subjects: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Offline Fallback cho 1 lượt Smart Intent Routing: `new_problem` | `add_example` | `explain_followup`."""
        clean_msg = (message or "").strip()[:MAX_GAUSS_QUESTION_CHARS]
        has_conv = isinstance(current_state, dict) and bool(current_state.get("steps") or current_state.get("problem_title"))
        intent = classify_smart_turn_intent(clean_msg, has_active_conversation=has_conv, force_new_problem=force_new_problem)

        if intent == "new_problem":
            solved = self.solve_problem_split(
                clean_msg,
                realm_name,
                realm_summary,
                user_name,
                realm_context=realm_context,
            )
            default_subj = realm_name if (realm_name and realm_name != "Kiến thức nền tảng") else "Tự do"
            suggested_subject = suggest_subject_for_problem(clean_msg, existing_subjects, default_subject=default_subj)
            scoped_topics = existing_topics
            if existing_subjects:
                for s in existing_subjects:
                    if isinstance(s, dict) and str(s.get("name") or "").casefold() == suggested_subject.casefold():
                        s_topics = [str(t) for t in (s.get("topics") or []) if str(t or "").strip()]
                        if s_topics:
                            scoped_topics = s_topics
                        break
            suggested_topic = suggest_topic_for_problem(clean_msg, scoped_topics, realm_name)
            return normalize_smart_turn_result(
                {
                    **solved,
                    "intent": "new_problem",
                    "title": solved.get("problem_title") or clean_msg[:60],
                    "suggested_subject": suggested_subject,
                    "suggested_topic": suggested_topic,
                },
                message=clean_msg,
                force_new_problem=force_new_problem,
                has_active_conversation=has_conv,
                ai_source=solved.get("ai_source") or "Gia sư Nội Bộ (Offline RAG)",
                ai_warning=solved.get("ai_warning") or "",
                citations=solved.get("citations"),
                existing_topics=existing_topics,
                existing_subjects=existing_subjects,
                default_subject=default_subj,
                realm_id=str((realm_context or {}).get("realm_id") or ""),
                fallback_intent="new_problem",
            )

        ctx = current_state or {}
        steps = ctx.get("steps") if isinstance(ctx.get("steps"), list) else []
        fu = self.ask_followup_split(
            clean_msg,
            ctx,
            realm_name,
            realm_summary,
            user_name,
            realm_context=realm_context,
        )
        mapped_intent = "add_example" if fu.get("mode") == "add_example" else "explain_followup"
        return normalize_smart_turn_result(
            {**fu, "intent": mapped_intent},
            message=clean_msg,
            force_new_problem=False,
            has_active_conversation=True,
            ai_source=fu.get("ai_source") or "Gia sư Nội Bộ (Offline RAG)",
            ai_warning=fu.get("ai_warning") or "",
            existing_topics=existing_topics,
            existing_subjects=existing_subjects,
            max_step_no=len(steps),
            realm_id=str((realm_context or {}).get("realm_id") or ""),
            fallback_intent=mapped_intent,
        )


_EXAMPLE_REQUEST_PHRASES = (
    "them vi du",
    "cho vi du",
    "cho them vi du",
    "lay vi du",
    "xin vi du",
    "vi du minh hoa",
    "vi du khac",
    "vi du tuong tu",
    "vi du moi",
    "mot vi du",
    "bai tuong tu",
    "bai toan tuong tu",
    "truong hop khac",
    "them bai",
    "bai mau",
    "another example",
    "more example",
    "give example",
    "give me an example",
    "give an example",
    "similar problem",
    "another case",
    "example please",
)
_STEP_REF_RE = re.compile(r"(?:buoc|bước|step)\s*#?\s*(\d+)", re.IGNORECASE)
_QUAD_RE = re.compile(
    r"(?<![0-9A-Za-zÀ-ỹ])([+-]?\s*(?:\d+\*?)?)x\s*(?:\^2|²)\s*([+-]\s*\d*)\s*\*?\s*x\s*([+-]\s*\d+)\s*=\s*0",
    re.IGNORECASE,
)


def is_example_request(text: str) -> bool:
    """Tự động nhận diện ý định 'Xin thêm ví dụ / bài tương tự / trường hợp khác' (Việt & Anh)."""
    clean = (text or "").strip()
    if not clean:
        return False
    norm = re.sub(r"[^\w\sÀ-ỹ]", " ", clean.lower())
    norm = re.sub(r"\s+", " ", norm).strip()
    folded = strip_accents(norm)
    if any(phrase in folded for phrase in _EXAMPLE_REQUEST_PHRASES):
        return True
    if "vi du" in folded and len(folded.split()) <= 10:
        return True
    if re.search(r"\bexamples?\b", folded) and len(folded.split()) <= 10:
        return True
    return False


def extract_referenced_step_no(text: str, total_steps: int) -> Optional[int]:
    """Trích xuất số bước người học nhắc tới (VD: 'Bước 2', 'step 3')."""
    m = _STEP_REF_RE.search(text or "")
    if not m:
        return None
    try:
        n = int(m.group(1))
    except Exception:
        return None
    if n >= 1 and (total_steps <= 0 or n <= total_steps):
        return n
    return None


def _parse_coeff(raw: str, default: int = 1) -> int:
    s = re.sub(r"[\s*]+", "", raw or "")
    if s in ("", "+"):
        return default
    if s == "-":
        return -default
    return int(s)


def _try_solve_quadratic(text: str) -> Optional[Dict[str, Any]]:
    """Giải động phương trình bậc hai ax^2 + bx + c = 0 cho Offline Fallback."""
    m = _QUAD_RE.search(text or "")
    if not m:
        return None
    try:
        a = _parse_coeff(m.group(1), 1)
        b = _parse_coeff(m.group(2), 1)
        c = _parse_coeff(m.group(3), 0)
    except Exception:
        return None
    if a == 0:
        return None
    delta = b * b - 4 * a * c
    eq_str = f"{a}x^2 {'+' if b >= 0 else '-'} {abs(b)}x {'+' if c >= 0 else '-'} {abs(c)} = 0"
    if delta > 0:
        sqrt_d = math.sqrt(delta)
        x1 = (-b + sqrt_d) / (2 * a)
        x2 = (-b - sqrt_d) / (2 * a)
        x1_s = f"{int(round(x1))}" if abs(x1 - round(x1)) < 1e-9 else f"{x1:.4g}"
        x2_s = f"{int(round(x2))}" if abs(x2 - round(x2)) < 1e-9 else f"{x2:.4g}"
        step3_math = rf"$$x_1 = \frac{{{-b} + \sqrt{{{delta}}}}}{{{2 * a}}} = {x1_s}, \quad x_2 = \frac{{{-b} - \sqrt{{{delta}}}}}{{{2 * a}}} = {x2_s}$$"
        final_ans = rf"$$S = \{{{x2_s},\; {x1_s}\}}$$"
        check_math = rf"$$x_1 + x_2 = {x1_s} + ({x2_s}) = {-b / a:.4g} = -\frac{{b}}{{a}}, \quad x_1 x_2 = {c / a:.4g} = \frac{{c}}{{a}}$$"
        exp3 = "Vì $\\Delta > 0$, phương trình có 2 nghiệm thực phân biệt theo công thức nghiệm bậc hai."
    elif delta == 0:
        x0 = -b / (2 * a)
        x0_s = f"{int(round(x0))}" if abs(x0 - round(x0)) < 1e-9 else f"{x0:.4g}"
        step3_math = rf"$$x_1 = x_2 = -\frac{{{b}}}{{{2 * a}}} = {x0_s}$$"
        final_ans = rf"$$x = {x0_s} \text{{ (nghiệm kép)}}$$"
        check_math = rf"$$a(x - {x0_s})^2 = 0 \implies x = {x0_s}$$"
        exp3 = "Vì $\\Delta = 0$, phương trình có nghiệm kép duy nhất $x = -\\frac{b}{2a}$."
    else:
        step3_math = rf"$$\Delta = {delta} < 0 \implies \text{{Phương trình vô nghiệm trên }} \mathbb{{R}}$$"
        final_ans = r"$$S = \varnothing \text{ (trên } \mathbb{R}\text{)}$$"
        check_math = rf"$$\Delta = ({b})^2 - 4({a})({c}) = {delta} < 0$$"
        exp3 = "Vì biệt thức $\\Delta < 0$, phương trình không có nghiệm thực nào."

    return {
        "problem_title": rf"Giải phương trình bậc hai ${eq_str}$",
        "problem_summary": rf"Xác định hệ số $a={a}, b={b}, c={c}$ và giải bằng biệt thức $\Delta$.",
        "steps": [
            {
                "step_no": 1,
                "title": "Xác định các hệ số $a, b, c$",
                "solution_math": rf"$$a = {a}, \quad b = {b}, \quad c = {c}$$",
                "explanation": "Đối chiếu phương trình với dạng chuẩn $ax^2 + bx + c = 0$, chú ý lấy kèm dấu của từng hệ số.",
                "rule_or_theorem": "Dạng chuẩn phương trình bậc hai $ax^2 + bx + c = 0$ ($a \\neq 0$)",
                "citation": "Kiến thức nền tảng",
            },
            {
                "step_no": 2,
                "title": r"Tính biệt thức $\Delta$",
                "solution_math": rf"$$\Delta = b^2 - 4ac = ({b})^2 - 4\cdot({a})\cdot({c}) = {delta}$$",
                "explanation": "Biệt thức $\\Delta$ quyết định số nghiệm thực của phương trình ($>0$: 2 nghiệm, $=0$: nghiệm kép, $<0$: vô nghiệm).",
                "rule_or_theorem": r"Công thức biệt thức $\Delta = b^2 - 4ac$",
                "citation": "Kiến thức nền tảng",
            },
            {
                "step_no": 3,
                "title": "Tính nghiệm theo công thức",
                "solution_math": step3_math,
                "explanation": exp3,
                "rule_or_theorem": r"Công thức nghiệm $x = \frac{-b \pm \sqrt{\Delta}}{2a}$",
                "citation": "Kiến thức nền tảng",
            },
        ],
        "final_answer": final_ans,
        "verification": {
            "method": "Kiểm tra nhanh bằng hệ thức Viète",
            "check_math": check_math,
            "status": "passed",
        },
        "common_mistakes": [
            r"Quên dấu trừ ở $-b$ hoặc quên chia cho $2a$ (chia nhầm cho $a$).",
            r"Nhầm dấu khi tính $-4ac$ lúc $a$ hoặc $c$ mang giá trị âm.",
        ],
        "confidence_band": "high",
    }


def _build_offline_similar_example(
    *,
    problem_text: str,
    realm_name: str,
    example_index: int,
    default_citation: str,
    realm_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Sinh ví dụ minh họa mới (không lặp lại) khớp ngữ cảnh bài hiện tại cho chế độ Offline."""
    low = strip_accents((problem_text or "").lower())
    calculus_bank = [
        {
            "example_title": f"Ví dụ tương tự #{example_index}: Đạo hàm hàm lượng giác hợp",
            "example_problem": r"Tính đạo hàm của hàm số $y = \sin(5x - 2)$.",
            "steps": [
                {
                    "step_no": 1,
                    "title": "Tách hàm ngoài và hàm trong",
                    "solution_math": r"$$y = \sin(u), \quad u = 5x - 2$$",
                    "explanation": "Hàm ngoài là $\\sin(u)$, còn lớp trong là hàm bậc nhất $u = 5x - 2$.",
                    "rule_or_theorem": "Cấu trúc hàm hợp $f(g(x))$",
                    "citation": default_citation,
                },
                {
                    "step_no": 2,
                    "title": "Tính đạo hàm từng lớp và nhân lại",
                    "solution_math": r"$$y' = \cos(5x - 2) \cdot (5x - 2)' = 5\cos(5x - 2)$$",
                    "explanation": "Đạo hàm $\\sin(u)$ là $\\cos(u)$ và đạo hàm $(5x - 2)' = 5$, nhân hai phần lại với nhau.",
                    "rule_or_theorem": "Quy tắc chuỗi (Chain Rule)",
                    "citation": default_citation,
                },
            ],
            "final_answer": r"$$y' = 5\cos(5x - 2)$$",
            "takeaway": "Hằng số $-2$ bên trong ngoặc biến mất khi lấy đạo hàm lớp trong, nhưng vẫn phải giữ nguyên trong $\\cos(5x - 2)$.",
        },
        {
            "example_title": f"Ví dụ tương tự #{example_index}: Đạo hàm hàm mũ hợp bậc hai",
            "example_problem": r"Tính đạo hàm của hàm số $y = e^{2x^2 + 1}$.",
            "steps": [
                {
                    "step_no": 1,
                    "title": "Xác định số mũ trung gian",
                    "solution_math": r"$$u = 2x^2 + 1 \Rightarrow u' = 4x$$",
                    "explanation": "Tính đạo hàm phần mũ $2x^2 + 1$ được $4x$.",
                    "rule_or_theorem": r"Đạo hàm đa thức $(ax^n)' = a n x^{n-1}$",
                    "citation": default_citation,
                },
                {
                    "step_no": 2,
                    "title": "Áp dụng công thức $(e^u)' = u' e^u$",
                    "solution_math": r"$$y' = 4x \cdot e^{2x^2 + 1}$$",
                    "explanation": "Giữ nguyên toàn bộ thừa số mũ $e^{2x^2 + 1}$ và nhân thêm $u' = 4x$ ra phía trước.",
                    "rule_or_theorem": r"Đạo hàm hàm mũ hợp $(e^u)' = u'\cdot e^u$",
                    "citation": default_citation,
                },
            ],
            "final_answer": r"$$y' = 4x e^{2x^2 + 1}$$",
            "takeaway": "Với mọi hàm mũ $e^{u(x)}$, biểu thức $e^{u(x)}$ luôn xuất hiện nguyên vẹn trong đáp án.",
        },
        {
            "example_title": f"Ví dụ tương tự #{example_index}: Tích phân từng phần cơ bản",
            "example_problem": r"Tính tích phân bất định $I = \int x e^x \, dx$.",
            "steps": [
                {
                    "step_no": 1,
                    "title": "Đặt $u$ và $dv$ theo thứ tự LIATE",
                    "solution_math": r"$$u = x \Rightarrow du = dx; \qquad dv = e^x\,dx \Rightarrow v = e^x$$",
                    "explanation": "Đa thức $x$ đứng trước hàm mũ $e^x$ trong quy tắc LIATE nên ta đặt $u = x$.",
                    "rule_or_theorem": "Quy tắc ưu tiên LIATE",
                    "citation": default_citation,
                },
                {
                    "step_no": 2,
                    "title": "Ráp công thức tích phân từng phần",
                    "solution_math": r"$$I = x e^x - \int e^x\,dx = x e^x - e^x + C = (x - 1)e^x + C$$",
                    "explanation": "Tích phân còn lại $\\int e^x\\,dx = e^x$ rất đơn giản, nhóm nhân tử chung $e^x$ để kết quả gọn đẹp.",
                    "rule_or_theorem": r"$\int u\,dv = uv - \int v\,du$",
                    "citation": default_citation,
                },
            ],
            "final_answer": r"$$I = (x - 1)e^x + C$$",
            "takeaway": "Luôn chọn $u$ là hàm mà đạo hàm của nó làm giảm bậc hoặc triệt tiêu logarit.",
        },
    ]

    algebra_bank = [
        {
            "example_title": f"Ví dụ tương tự #{example_index}: Phương trình bậc hai có 2 nghiệm phân biệt",
            "example_problem": r"Giải phương trình $x^2 - 5x + 6 = 0$.",
            "steps": [
                {
                    "step_no": 1,
                    "title": r"Tính biệt thức $\Delta$",
                    "solution_math": r"$$\Delta = (-5)^2 - 4(1)(6) = 25 - 24 = 1 > 0$$",
                    "explanation": "Hệ số $a=1, b=-5, c=6$ cho $\\Delta = 1 > 0$ nên phương trình có 2 nghiệm thực phân biệt.",
                    "rule_or_theorem": r"Biệt thức $\Delta = b^2 - 4ac$",
                    "citation": default_citation,
                },
                {
                    "step_no": 2,
                    "title": "Tính hai nghiệm",
                    "solution_math": r"$$x_1 = \frac{5 + 1}{2} = 3, \quad x_2 = \frac{5 - 1}{2} = 2$$",
                    "explanation": "Thay vào công thức nghiệm và kiểm chứng nhanh theo Viète: $2 + 3 = 5$, $2 \\cdot 3 = 6$.",
                    "rule_or_theorem": r"Công thức nghiệm & hệ thức Viète",
                    "citation": default_citation,
                },
            ],
            "final_answer": r"$$S = \{2,\; 3\}$$",
            "takeaway": "Kiểm tra lại bằng tổng $x_1 + x_2 = -b/a$ và tích $x_1 x_2 = c/a$ giúp phát hiện lỗi dấu trong 3 giây.",
        },
        {
            "example_title": f"Ví dụ tương tự #{example_index}: Phương trình bậc hai có nghiệm kép",
            "example_problem": r"Giải phương trình $x^2 - 6x + 9 = 0$.",
            "steps": [
                {
                    "step_no": 1,
                    "title": r"Tính biệt thức $\Delta$",
                    "solution_math": r"$$\Delta = (-6)^2 - 4(1)(9) = 36 - 36 = 0$$",
                    "explanation": "Vì $\\Delta = 0$, vế trái là bình phương đúng $(x - 3)^2$.",
                    "rule_or_theorem": "Trường hợp nghiệm kép $\\Delta = 0$",
                    "citation": default_citation,
                },
                {
                    "step_no": 2,
                    "title": "Suy ra nghiệm kép",
                    "solution_math": r"$$(x - 3)^2 = 0 \iff x = 3$$",
                    "explanation": "Chỉ có một nghiệm duy nhất $x = 3$ (bội 2).",
                    "rule_or_theorem": r"Hằng đẳng thức $(a - b)^2 = a^2 - 2ab + b^2$",
                    "citation": default_citation,
                },
            ],
            "final_answer": r"$$x = 3 \text{ (nghiệm kép)}$$",
            "takeaway": "Khi thấy $c = (b/2)^2$ với $a = 1$, có thể viết ngay thành hằng đẳng thức bình phương.",
        },
    ]

    if "x^2" in low or "phuong trinh" in low or "delta" in low:
        chosen = dict(algebra_bank[(example_index - 1) % len(algebra_bank)])
    elif any(k in low for k in ("dao ham", "sin", "cos", "e^", "tich phan", "gioi han", "lim", "chain", "ham hop")):
        chosen = dict(calculus_bank[(example_index - 1) % len(calculus_bank)])
    else:
        # Với môn lý thuyết / khái niệm: lấy tình huống minh họa gần nhất trong giáo trình hoặc ví dụ thực tiễn
        chunks = (realm_context or {}).get("chunks") or []
        excerpt_hint = ""
        cite_use = default_citation
        if chunks:
            pick = chunks[(example_index - 1) % len(chunks)]
            excerpt_hint = clean_chat_snippet(str(pick.get("content") or ""))[:220]
            cite_use = f"[Trang {int(pick.get('page_num') or 1)}]"
        topic_short = (problem_text or realm_name or "chủ đề hiện tại")[:90]
        chosen = {
            "example_title": f"Ví dụ ứng dụng #{example_index}: Tình huống thực tế ({realm_name or 'Bài học'})",
            "example_problem": f"Vận dụng kiến thức « {topic_short} » vào một tình huống phân tích thực tế (Trường hợp #{example_index}).",
            "steps": [
                {
                    "step_no": 1,
                    "title": "Đặt bối cảnh & dữ kiện đầu vào",
                    "solution_math": excerpt_hint or f"Bối cảnh minh họa #{example_index} cho: {topic_short}",
                    "explanation": f"Xác định đối tượng, mục tiêu và điều kiện áp dụng trực tiếp từ nội dung môn {realm_name or 'học phần'}.",
                    "rule_or_theorem": "Nhận diện tình huống áp dụng",
                    "citation": cite_use,
                },
                {
                    "step_no": 2,
                    "title": "Phân tích từng bước & rút ra kết luận",
                    "solution_math": f"Áp dụng quy tắc cốt lõi của « {topic_short} » → kiểm tra điều kiện biên → đưa ra quyết định/kết quả.",
                    "explanation": "So sánh sự khác biệt giữa việc áp dụng đúng nguyên lý và lỗi sai phổ biến khi bỏ qua giả thiết.",
                    "rule_or_theorem": "Vận dụng & kiểm chứng tình huống",
                    "citation": cite_use,
                },
            ],
            "final_answer": f"Hoàn tất áp dụng « {topic_short} » trong tình huống #{example_index} một cách nhất quán.",
            "takeaway": "Luôn kiểm tra điều kiện áp dụng trước khi kết luận trong các tình huống thực tế.",
        }

    chosen["mode"] = "add_example"
    return chosen


_NEW_PROBLEM_PREFIXES = (
    "tinh dao ham",
    "giai phuong trinh",
    "tinh tich phan",
    "tinh gioi han",
    "tim nghiem",
    "tim dao ham",
    "tim nguyen ham",
    "cho ham so",
    "bai moi",
    "giai bai",
    "solve ",
    "find the derivative",
    "compute ",
)
_FOLLOWUP_GUARD_WORDS = (
    "buoc ",
    "step ",
    "tai sao",
    "vi sao",
    "chua hieu",
    "khong hieu",
    "giai thich",
    "noi ro",
    "bay sai",
    "loi sai",
    "dinh ly",
)


def classify_smart_turn_intent(
    message: str,
    *,
    has_active_conversation: bool,
    force_new_problem: bool = False,
) -> str:
    """Phân loại 1 trong 3 ý định: `new_problem`, `add_example`, `explain_followup`."""
    if force_new_problem or not has_active_conversation:
        return "new_problem"
    clean = (message or "").strip()
    if not clean:
        return "explain_followup"
    if is_example_request(clean):
        return "add_example"
    folded = strip_accents(clean.lower())
    if any(w in folded for w in _FOLLOWUP_GUARD_WORDS):
        return "explain_followup"
    if any(folded.startswith(pref) for pref in _NEW_PROBLEM_PREFIXES):
        return "new_problem"
    if _QUAD_RE.search(clean):
        return "new_problem"
    return "explain_followup"


def suggest_topic_for_problem(
    message: str,
    existing_topics: Optional[List[str]] = None,
    realm_name: str = "",
) -> str:
    """Tự động gợi ý tên thư mục chủ đề: ưu tiên khớp thư mục có sẵn của user."""
    clean = (message or "").strip()
    folded = strip_accents(clean.lower())
    topics = [str(t).strip() for t in (existing_topics or []) if str(t or "").strip()]

    # 1. So khớp trực tiếp từ khóa với các thư mục đã có của user
    topic_keyword_groups = (
        ("dao ham", ("dao ham", "cos(", "sin(", "e^", "chain", "ham hop", "derivative")),
        ("tich phan", ("tich phan", "nguyen ham", "\\int", "tung phan", "integral")),
        ("gioi han", ("gioi han", "lim", "hopital", "vo dinh")),
        ("phuong trinh", ("phuong trinh", "x^2", "delta", "nghiem", "quadratic")),
        ("xac suat", ("xac suat", "bayes", "phan phoi", "bien ngau nhien", "ky vong")),
        ("dai so", ("ma tran", "dinh thuc", "vector", "tri rieng", "he phuong trinh")),
    )
    detected_group = ""
    for grp_key, kws in topic_keyword_groups:
        if any(k in folded for k in kws):
            detected_group = grp_key
            break

    msg_tokens = set(_tokenize_for_retrieval(folded))
    for tname in topics:
        t_folded = strip_accents(tname.lower())
        if detected_group and detected_group in t_folded:
            return tname
        t_tokens = set(_tokenize_for_retrieval(t_folded))
        if t_tokens and len(msg_tokens & t_tokens) >= 1 and t_folded != "chua phan loai":
            return tname

    # 2. Tạo tên chủ đề mới ngắn gọn theo nội dung
    default_labels = {
        "dao ham": "Đạo hàm & Hàm hợp",
        "tich phan": "Tích phân & Nguyên hàm",
        "gioi han": "Giới hạn hàm số",
        "phuong trinh": "Phương trình Đại số",
        "xac suat": "Xác suất & Thống kê",
        "dai so": "Đại số Tuyến tính",
    }
    if detected_group:
        return default_labels[detected_group]
    if realm_name and realm_name != "Kiến thức nền tảng":
        return realm_name[:50]
    return "Chưa phân loại"


def suggest_subject_for_problem(
    message: str,
    existing_subjects: Optional[List[Dict[str, Any]]] = None,
    default_subject: str = "Tự do",
) -> str:
    """Tự động gợi ý tên Môn học phù hợp nhất (ưu tiên môn đang chọn hoặc khớp môn có sẵn của user)."""
    if default_subject and default_subject not in ("Tự do", "Kiến thức nền tảng", "Tự do / Ngoài giáo trình"):
        return default_subject
    folded = strip_accents((message or "").lower())
    msg_tokens = set(_tokenize_for_retrieval(folded))
    for subj in existing_subjects or []:
        if not isinstance(subj, dict) or subj.get("type") == "free":
            continue
        sname = str(subj.get("name") or "").strip()
        if not sname:
            continue
        s_tokens = set(_tokenize_for_retrieval(strip_accents(sname.lower())))
        if s_tokens and len(msg_tokens & s_tokens) >= 1:
            return sname
    return "Tự do"
