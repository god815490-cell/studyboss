"""
Pure-Python Page-Aware Chunking, BM25 Retrieval và Multi-turn Follow-up Expansion
cho Gia sư AI Gauss (0 thư viện nặng, hỗ trợ song ngữ Việt - Anh).
"""

import collections
import math
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

_PAGE_MARKER_RE = re.compile(r"\[Trang\s+(\d+)\]", re.IGNORECASE)

_RAG_STOPWORDS = {
    # Tiếng Việt (giữ lại các âm tiết khoa học như thế/cơ/ma/vi/từ/độ/tố/tính để không xóa thế năng, cơ năng, ma trận, vi phân, từ trường...)
    "là", "gì", "của", "và", "trong", "có", "cho", "với", "hãy", "giải", "thích",
    "cách", "theo", "một", "các", "được", "về", "như", "nào",
    "không", "khi", "bằng", "câu", "hỏi", "bài", "này", "đó", "tôi", "mình",
    "bạn", "sao", "tại", "làm", "để", "nói", "biết", "nhé", "vậy", "nhỉ", "thì",
    "mà", "nhưng", "hoặc", "hay", "cũng", "đã", "đang", "sẽ", "rất", "quá", "hơn",
    "nhất", "nên", "vì", "bởi", "nếu", "thêm", "kĩ", "kỹ", "rõ", "lại",
    "ví", "dụ", "chưa", "hiểu", "chi", "tiết", "ngắn", "gọn", "đơn", "giản", "đi",
    "nữa", "cụ", "thể", "thực", "tế", "tóm", "tắt", "em", "anh", "chị", "thầy", "cô",
    # Tiếng Anh
    "the", "is", "are", "was", "were", "what", "how", "why", "who", "when", "where",
    "of", "in", "on", "to", "for", "with", "by", "from", "at", "as", "an", "a",
    "and", "or", "but", "not", "this", "that", "it", "about", "explain", "define",
    "meaning", "does", "do", "can", "you", "me", "please", "more", "detail", "details",
    "example", "examples", "give", "tell", "elaborate", "understand", "clear",
}

# Các gốc không dấu hay gặp trong Toán/Lý/Tin tuyệt đối KHÔNG loại khi fold_accents=True
_POLYSEMOUS_STEM_PROTECTED = {"the", "co", "ma", "vi", "tu", "do", "to", "tinh"}

_FOLLOWUP_PHRASES = (
    "giai thich ki hon",
    "giai thich ky hon",
    "giai thich them",
    "giai thich ro hon",
    "giai thich lai",
    "noi ro hon",
    "noi them",
    "chi tiet hon",
    "ki hon",
    "ky hon",
    "ro hon",
    "cho vi du",
    "lay vi du",
    "them vi du",
    "vi du cu the",
    "vi du thuc te",
    "chua hieu",
    "khong hieu",
    "kho hieu",
    "tai sao",
    "vi sao",
    "la sao",
    "y la sao",
    "the con",
    "con gi nua",
    "tom tat lai",
    "don gian hon",
    "de hieu hon",
    "tiep di",
    "nua di",
    "explain more",
    "more details",
    "more detail",
    "give an example",
    "give me an example",
    "example please",
    "dont understand",
    "don't understand",
    "not clear",
    "elaborate",
    "tell me more",
    "go deeper",
)

_QUIZ_BOILERPLATE_PATTERNS = (
    re.compile(r"các\s+phương\s+án\s+còn\s+lại[^.!?\n]*[.!?]?", re.IGNORECASE),
    re.compile(r"các\s+lựa\s+chọn\s+còn\s+lại[^.!?\n]*[.!?]?", re.IGNORECASE),
    re.compile(r"cần\s+chú\s+ý\s+chính\s+xác[^.!?\n]*phương\s+án\s+nhiễu[^.!?\n]*[.!?]?", re.IGNORECASE),
    re.compile(r"(?:đáp\s+án|phương\s+án)\s+nhiễu[^.!?\n]*[.!?]?", re.IGNORECASE),
    re.compile(r"(?:đáp\s+án|phương\s+án)\s+[a-d]\s+sai\s+vì[^.!?\n]*[.!?]?", re.IGNORECASE),
    re.compile(r"tránh\s+nhầm\s+với\s+các\s+phương\s+án[^.!?\n]*[.!?]?", re.IGNORECASE),
)

_NO_DATA_ASSISTANT_MARKERS = (
    "mình chưa có đủ dữ liệu",
    "chưa có đủ dữ liệu trong giáo trình",
)


def strip_accents(text: str) -> str:
    """Bỏ dấu tiếng Việt để so khớp bền vững khi người dùng gõ không dấu."""
    if not text:
        return ""
    replaced = text.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFD", replaced)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


_SAFE_FOLDED_STOPWORDS = {strip_accents(w) for w in _RAG_STOPWORDS} - _POLYSEMOUS_STEM_PROTECTED


def tokenize_bilingual(text: str, *, fold_accents: bool = False) -> List[str]:
    """Tách token tiếng Việt + tiếng Anh, lọc stopword TRƯỚC khi bỏ dấu để bảo toàn thuật ngữ Toán-Lý."""
    src = (text or "").lower()
    cleaned = re.sub(r"[\\{}$^_*`~]", " ", src)
    raw_tokens = re.findall(r"[0-9a-zA-ZÀ-ỹ]+", cleaned)
    # Lọc stopword chuẩn có dấu trước (khi từ có dấu chính xác như 'vì', 'mà', 'có')
    kept = [t for t in raw_tokens if len(t) >= 2 and t not in _RAG_STOPWORDS]
    if not fold_accents:
        return kept
    out: List[str] = []
    for t in kept:
        ft = strip_accents(t)
        if len(ft) >= 2 and ft not in _SAFE_FOLDED_STOPWORDS:
            out.append(ft)
    return out


def _make_bigrams(tokens: List[str]) -> List[str]:
    if len(tokens) < 2:
        return []
    return [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]


def is_quiz_explanation_boilerplate(text: str) -> bool:
    """Kiểm tra đoạn văn có chứa văn phong giải thích trắc nghiệm hay không."""
    s = text or ""
    return any(pat.search(s) for pat in _QUIZ_BOILERPLATE_PATTERNS)


def clean_chat_snippet(text: str) -> str:
    """Loại bỏ hoàn toàn câu văn mang phong cách giải thích trắc nghiệm khỏi đoạn trích chat."""
    s = (text or "").strip()
    for pat in _QUIZ_BOILERPLATE_PATTERNS:
        s = pat.sub("", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def _split_long_page_into_chunks(page_text: str, chunk_size: int = 900, overlap: int = 120) -> List[str]:
    """Chia một trang dài thành nhiều chunk theo ranh giới đoạn/câu, giữ độ chồng lấn nhẹ."""
    text = (page_text or "").strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    chunks: List[str] = []
    n = len(text)
    start = 0
    min_step = max(200, chunk_size - overlap)

    while start < n:
        end = min(n, start + chunk_size)
        if end < n:
            # Ưu tiên cắt ở ranh giới đoạn, dòng mới hoặc dấu chấm câu
            snap = -1
            search_from = max(start + 150, end - 250)
            for sep in ("\n\n", "\n", ". ", "! ", "? ", "; "):
                pos = text.rfind(sep, search_from, end)
                if pos != -1:
                    snap = pos + len(sep)
                    break
            if snap == -1:
                space_pos = text.rfind(" ", search_from, end)
                if space_pos != -1:
                    snap = space_pos + 1
            if snap != -1 and snap > start:
                end = snap

        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= n:
            break
        next_start = max(start + min_step, end - overlap)
        # Dịch nhẹ tới đầu từ để không cắt ngang chữ
        if next_start < n and next_start > 0 and text[next_start - 1] not in (" ", "\n", "\t"):
            sp = text.find(" ", next_start, min(n, next_start + 40))
            if sp != -1:
                next_start = sp + 1
        start = next_start

    return chunks


def chunk_document_by_pages(
    full_text: str,
    *,
    chunk_size: int = 900,
    overlap: int = 120,
    virtual_page_chars: int = 1800,
) -> List[Dict[str, Any]]:
    """
    Chia toàn văn giáo trình thành danh sách chunk có gắn số trang `[Trang X]`.
    - Nếu tài liệu có sẵn nhãn `[Trang X]` (PDF): giữ đúng số trang gốc.
    - Nếu tài liệu là DOCX/TXT/MD không có nhãn `[Trang X]`: tự chia thành các trang ảo ~1800 ký tự.
    """
    text = (full_text or "").strip()
    if not text:
        return []

    pages: List[Tuple[int, str]] = []
    markers = list(_PAGE_MARKER_RE.finditer(text))
    if markers:
        # Nội dung đứng trước [Trang 1] (nếu có)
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
    else:
        # Chia thành các trang ảo theo ranh giới đoạn/dòng cho DOCX/TXT/MD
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

    result: List[Dict[str, Any]] = []
    chunk_idx = 0
    for page_num, page_text in pages:
        for piece in _split_long_page_into_chunks(page_text, chunk_size=chunk_size, overlap=overlap):
            result.append({
                "page_num": page_num,
                "chunk_index": chunk_idx,
                "content": piece,
            })
            chunk_idx += 1
    return result


def is_followup_question(question: str) -> bool:
    """Nhận diện câu hỏi nối tiếp ngắn (VD: 'giải thích kĩ hơn', 'cho ví dụ', 'chưa hiểu', 'tại sao')."""
    q_clean = (question or "").strip()
    if not q_clean:
        return False
    norm = re.sub(r"[^\w\sÀ-ỹ]", " ", q_clean.lower())
    norm = re.sub(r"\s+", " ", norm).strip()
    folded = strip_accents(norm)

    words = folded.split()
    meaningful = tokenize_bilingual(q_clean)

    # Khớp cụm từ nối tiếp quen thuộc khi câu không quá dài (<= 12 từ)
    if len(words) <= 12:
        for phrase in _FOLLOWUP_PHRASES:
            if phrase in folded:
                # Nếu người dùng vẫn chỉ đích danh 1 chủ đề mới dài (>= 3 từ khóa chuyên ngành) thì không coi là follow-up thuần túy
                if len(meaningful) <= 2:
                    return True

    # Câu rất ngắn (<= 5 từ) và hoàn toàn không chứa từ khóa chuyên ngành (VD: "tại sao?", "ví dụ?", "rõ hơn đi")
    if len(words) <= 5 and len(meaningful) == 0:
        return True

    return False


def expand_followup_query(
    question: str,
    chat_history: Optional[List[Dict[str, str]]] = None,
) -> Tuple[str, bool, str]:
    """
    Nếu người dùng hỏi nối tiếp ngắn, tự động ghép chủ đề/từ khóa từ câu hỏi và câu trả lời liền trước.
    Trả về: `(effective_query, is_followup, anchor_topic)`.
    """
    q_clean = (question or "").strip()
    history = chat_history or []
    if not q_clean or not history or not is_followup_question(q_clean):
        return q_clean, False, ""

    prev_user = ""
    prev_assistant = ""

    # Duyệt ngược lịch sử để tìm câu hỏi có chủ đề gần nhất và câu trả lời gần nhất
    for msg in reversed(history):
        role = str(msg.get("role") or "").strip().lower()
        txt = str(msg.get("text") or "").strip()
        if not txt:
            continue
        if role == "assistant" and not prev_assistant:
            low = txt.lower()
            if not any(marker in low for marker in _NO_DATA_ASSISTANT_MARKERS):
                prev_assistant = txt
        elif role == "user" and not prev_user:
            if not is_followup_question(txt) and len(tokenize_bilingual(txt)) >= 1:
                prev_user = txt
        if prev_user and prev_assistant:
            break

    if not prev_user and not prev_assistant:
        return q_clean, False, ""

    anchor_topic = prev_user
    if not anchor_topic and prev_assistant:
        # Rút 12 từ khóa đầu từ câu trả lời gần nhất làm chủ đề neo
        anchor_tokens = tokenize_bilingual(prev_assistant)[:10]
        anchor_topic = " ".join(anchor_tokens)

    assist_excerpt = ""
    if prev_assistant:
        # Bỏ phần mở đầu xã giao và lấy các từ khóa trọng tâm của câu trả lời trước
        assist_tokens = tokenize_bilingual(prev_assistant)[:18]
        assist_excerpt = " ".join(assist_tokens)

    effective_query = " ".join(part for part in (prev_user, assist_excerpt, q_clean) if part).strip()
    return effective_query, True, anchor_topic


def retrieve_top_chunks(
    query: str,
    chunks: List[Dict[str, Any]],
    *,
    top_k: int = 4,
    min_score: float = 0.6,
) -> List[Dict[str, Any]]:
    """
    Truy xuất top-K đoạn văn bản liên quan nhất bằng BM25 (k1=1.5, b=0.75) thuần Python,
    hỗ trợ song ngữ Việt - Anh, khớp có dấu + không dấu và khớp cụm 2 từ (bigram).
    """
    if not query or not chunks:
        return []

    q_exact = tokenize_bilingual(query, fold_accents=False)
    q_folded = tokenize_bilingual(query, fold_accents=True)
    if not q_exact and not q_folded:
        return []

    q_bigrams = set(_make_bigrams(q_folded))
    q_folded_set = set(q_folded)
    q_exact_set = set(q_exact)

    # Chuẩn bị token cho từng chunk
    doc_exact_list: List[List[str]] = []
    doc_folded_list: List[List[str]] = []
    doc_bigrams_list: List[set] = []
    df_folded: Dict[str, int] = collections.Counter()

    for ch in chunks:
        content = str(ch.get("content") or "")
        e_toks = tokenize_bilingual(content, fold_accents=False)
        f_toks = tokenize_bilingual(content, fold_accents=True)
        doc_exact_list.append(e_toks)
        doc_folded_list.append(f_toks)
        doc_bigrams_list.append(set(_make_bigrams(f_toks)))
        for tok in set(f_toks):
            df_folded[tok] += 1

    n_docs = len(chunks)
    avgdl = sum(len(t) for t in doc_folded_list) / max(1, n_docs)
    k1 = 1.5
    b = 0.75

    # Các từ khóa dài (>= 5 ký tự) để thưởng khớp chính xác chuỗi con
    distinctive_terms = [t for t in q_folded_set if len(t) >= 5]

    scored: List[Tuple[float, int, Dict[str, Any]]] = []
    for idx, ch in enumerate(chunks):
        f_toks = doc_folded_list[idx]
        if not f_toks:
            continue
        e_set = set(doc_exact_list[idx])
        tf_f = collections.Counter(f_toks)
        dl = len(f_toks)

        bm25_score = 0.0
        matched_terms = 0
        for tok in q_folded_set:
            freq = tf_f.get(tok, 0)
            if freq <= 0:
                continue
            matched_terms += 1
            df = df_folded.get(tok, 0)
            idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
            tf_norm = (freq * (k1 + 1.0)) / (freq + k1 * (1.0 - b + b * dl / max(1.0, avgdl)))
            bm25_score += idf * tf_norm

        if matched_terms == 0:
            continue

        # Thưởng khớp chính xác dấu tiếng Việt
        exact_hits = len(q_exact_set & e_set)
        exact_bonus = exact_hits * 0.35

        # Thưởng khớp cụm 2 từ (bigram) — rất quan trọng cho thuật ngữ tiếng Việt
        bigram_hits = len(q_bigrams & doc_bigrams_list[idx]) if q_bigrams else 0
        bigram_bonus = bigram_hits * 0.65

        # Thưởng độ phủ từ khóa câu hỏi
        coverage = matched_terms / max(1, len(q_folded_set))
        coverage_bonus = coverage * 1.1

        # Thưởng nhẹ nếu khớp thuật ngữ dài đặc trưng
        raw_folded = strip_accents(str(ch.get("content") or "").lower())
        term_bonus = sum(0.25 for dt in distinctive_terms if dt in raw_folded)

        total_score = bm25_score + exact_bonus + bigram_bonus + coverage_bonus + term_bonus
        if total_score >= min_score:
            scored.append((total_score, idx, ch))

    scored.sort(key=lambda item: (-item[0], item[1]))

    results: List[Dict[str, Any]] = []
    for score, _, ch in scored[: max(1, top_k)]:
        results.append({
            "page_num": int(ch.get("page_num") or 1),
            "chunk_index": int(ch.get("chunk_index") or 0),
            "content": str(ch.get("content") or "").strip(),
            "score": round(float(score), 4),
        })
    return results


def build_fallback_chunk_pool(
    realm_summary: str,
    realm_context: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Tạo danh sách chunk từ `realm_chunks` (ưu tiên số 1).
    Nếu giáo trình cũ/mẫu chưa có `realm_chunks`, tự chia `raw_excerpt`, `flashcards`, `nodes` và `summary`
    (TUYỆT ĐỐI không bốc lời giải trắc nghiệm chứa 'Các phương án còn lại...').
    """
    ctx = realm_context or {}
    db_chunks = ctx.get("chunks") or []
    if db_chunks:
        cleaned_chunks: List[Dict[str, Any]] = []
        for idx, ch in enumerate(db_chunks):
            txt = clean_chat_snippet(str(ch.get("content") or ""))
            if txt:
                cleaned_chunks.append({
                    "page_num": int(ch.get("page_num") or 1),
                    "chunk_index": int(ch.get("chunk_index") if ch.get("chunk_index") is not None else idx),
                    "content": txt,
                })
        if cleaned_chunks:
            return cleaned_chunks

    pool: List[Dict[str, Any]] = []
    raw_excerpt = (ctx.get("raw_excerpt") or "").strip()
    if raw_excerpt:
        pool.extend(chunk_document_by_pages(raw_excerpt))

    next_idx = len(pool)
    for fc in ctx.get("flashcards") or []:
        front = (fc.get("front") or "").strip()
        back = clean_chat_snippet(fc.get("back") or "")
        if front or back:
            txt = f"{front}: {back}" if front and back else (back or front)
            pool.append({"page_num": 1, "chunk_index": next_idx, "content": txt})
            next_idx += 1

    for node in ctx.get("nodes") or []:
        n_name = (node.get("name") or "").strip()
        quote = clean_chat_snippet(node.get("quote") or "")
        if quote:
            txt = f"{n_name}: {quote}" if n_name else quote
            pool.append({"page_num": max(1, int(node.get("num") or 1)), "chunk_index": next_idx, "content": txt})
            next_idx += 1

    summary_txt = clean_chat_snippet(ctx.get("summary") or realm_summary or "")
    if summary_txt:
        pool.append({"page_num": 1, "chunk_index": next_idx, "content": summary_txt})

    return pool


def prepare_tutor_rag_context(
    question: str,
    realm_name: str,
    realm_summary: str,
    realm_context: Optional[Dict[str, Any]] = None,
    *,
    top_k: int = 4,
    max_context_chars: int = 4500,
) -> Dict[str, Any]:
    """
    Chuẩn bị toàn bộ ngữ cảnh RAG + trí nhớ hội thoại (tối đa 6 tin nhắn gần nhất) cho Gia sư Gauss.
    Dùng chung cho cả nhánh Online LLM (Gemini/Ollama) và nhánh Offline Fallback.
    """
    ctx = realm_context or {}
    raw_history = ctx.get("chat_history") or []
    chat_history = [
        {"role": str(m.get("role") or "user"), "text": str(m.get("text") or "").strip()}
        for m in raw_history[-6:]
        if str(m.get("text") or "").strip()
    ]

    effective_query, is_followup, anchor_topic = expand_followup_query(question, chat_history)
    pool = build_fallback_chunk_pool(realm_summary, ctx)
    retrieved = retrieve_top_chunks(effective_query, pool, top_k=top_k, min_score=0.6)

    # Định dạng block tài liệu kèm số trang [Trang X] để truyền vào LLM
    parts: List[str] = []
    used_chars = 0
    if retrieved:
        for ch in retrieved:
            block = f"[Trang {ch['page_num']}]\n{ch['content']}"
            if used_chars + len(block) > max_context_chars and parts:
                break
            parts.append(block)
            used_chars += len(block) + 2
    elif realm_summary:
        parts.append(f"[Trang 1]\n{realm_summary[:1500]}")

    context_text = "\n\n".join(parts).strip()

    return {
        "effective_query": effective_query,
        "is_followup": is_followup,
        "anchor_topic": anchor_topic,
        "chat_history": chat_history,
        "chunks": retrieved,
        "citations": build_citations_from_chunks(retrieved),
        "context_text": context_text,
    }


def build_citations_from_chunks(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Chuẩn hóa danh sách trích dẫn `[Trang X]` kèm đoạn trích từ kết quả RAG."""
    citations: List[Dict[str, Any]] = []
    seen_pages: set = set()
    for ch in chunks or []:
        page_num = int(ch.get("page_num") or 1)
        snippet = re.sub(r"\s+", " ", str(ch.get("content") or "").strip())[:240]
        if not snippet:
            continue
        key = (page_num, snippet[:60])
        if key in seen_pages:
            continue
        seen_pages.add(key)
        citations.append({
            "page_num": page_num,
            "label": f"[Trang {page_num}]",
            "excerpt": snippet,
        })
    return citations
