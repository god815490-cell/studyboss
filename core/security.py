"""Các hàm bảo mật, làm sạch dữ liệu, ẩn danh hóa PII và chống Prompt Injection."""

import hashlib
import hmac
import json
import re
import secrets
from typing import Any, Optional


def hash_password(password: str, salt: Optional[str] = None) -> str:
    """Băm mật khẩu bằng PBKDF2-HMAC-SHA256 (200.000 vòng lặp + salt ngẫu nhiên)."""
    s = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), s.encode("utf-8"), 200_000)
    return f"pbkdf2_sha256$200000${s}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Xác thực mật khẩu an toàn thời gian hằng (constant-time)."""
    if not stored_hash or "$" not in stored_hash:
        return False
    try:
        algo, iters_str, salt, expected_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            int(iters_str),
        )
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def sign_value(value: str, secret: str) -> str:
    """Ký số giá trị bằng HMAC-SHA256."""
    sig = hmac.new(secret.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{value}.{sig}"


def verify_signed_value(signed_val: Optional[str], secret: str) -> Optional[str]:
    """Kiểm tra chữ ký HMAC-SHA256; trả về None nếu bị sửa đổi."""
    if not signed_val or "." not in signed_val:
        return None
    raw_val, provided_sig = signed_val.rsplit(".", 1)
    if not raw_val or not provided_sig:
        return None
    expected_sig = hmac.new(secret.encode("utf-8"), raw_val.encode("utf-8"), hashlib.sha256).hexdigest()
    if hmac.compare_digest(expected_sig, provided_sig):
        return raw_val
    return None


_LATEX_DOUBLE_BS_RE = re.compile(
    r"(?<!\\)\\\\("
    r"int|iint|iiint|oint|sin|cos|tan|cot|sec|csc|arcsin|arccos|arctan|sinh|cosh|tanh|"
    r"ln|log|exp|det|dim|ker|max|min|sup|inf|arg|deg|gcd|"
    r"frac|dfrac|tfrac|cfrac|lim|limsup|liminf|sum|prod|coprod|sqrt|pi|infty|"
    r"alpha|beta|gamma|Gamma|delta|Delta|theta|Theta|phi|Phi|varphi|psi|Psi|omega|Omega|"
    r"sigma|Sigma|mu|lambda|Lambda|varepsilon|epsilon|rho|varrho|tau|eta|zeta|xi|Xi|nu|kappa|chi|iota|"
    r"partial|nabla|"
    r"cdot|cdots|ldots|vdots|ddots|dots|times|div|pm|mp|le|leq|ge|geq|ne|neq|approx|cong|sim|simeq|equiv|propto|"
    r"in|notin|ni|subset|subseteq|supset|supseteq|cup|cap|setminus|emptyset|varnothing|"
    r"forall|exists|nexists|neg|lnot|land|lor|wedge|vee|"
    r"to|gets|rightarrow|Rightarrow|leftarrow|Leftarrow|leftrightarrow|Leftrightarrow|mapsto|iff|implies|impliedby|"
    r"left|right|middle|langle|rangle|lfloor|rfloor|lceil|rceil|vert|Vert|"
    r"text|textrm|textbf|textit|textsf|texttt|mathcal|mathbb|mathbf|mathrm|mathit|mathsf|mathtt|mathfrak|mathscr|"
    r"boldsymbol|vec|bar|hat|widehat|tilde|widetilde|overline|underline|overbrace|underbrace|boxed|"
    r"begin|end|binom|dbinom|tbinom|quad|qquad|big|Big|bigg|Bigg|bigl|bigr|Bigl|Bigr|biggl|biggr|Biggl|Biggr"
    r")"
)
_MATH_SEGMENT_RE = re.compile(r"\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|\$(?:\\.|[^$\\\n])+?\$")
_MISSING_BS_CMD_RE = re.compile(
    r"(?<![\\a-zA-Z])(frac(?=\{)|sqrt(?=[\{\[])|int(?=[_\^])|sum(?=[_\^])|lim(?=_)|infty\b|forall\b|mathbb(?=\{)|text(?=\{))"
)
_BROKEN_NEWLINE_LATEX_RE = re.compile(r"(\$\$?[^$]*?)\n(e\b|eq\b|u\b|eg\b|exists\b|abla\b|otin\b|atural\b)([^$]*?\$\$?)")
_INLINE_DOLLAR_SPACE_RE = re.compile(
    r"(?<!\\)(?<!\$)(?<!\d)\$(?!\$)([ \t]*)([^$\n]+?)([ \t]*)\$(?!\$)"
)
_INLINE_PAREN_SPACE_RE = re.compile(r"\\\(([ \t]*)([^\n]+?)([ \t]*)\\\)")
_MATH_SIGNAL_RE = re.compile(r"[\\^_=+\-*/<>{}()\[\]|]|^[A-Za-z0-9]$")
_CURRENCY_DOLLAR_RE = re.compile(r"(?<![$^_{a-zA-Z\\])(\b\d+(?:[.,]\d+)?)\$(?=\s|$|[.,;:!?)])")
_CURRENCY_PREFIX_DOLLAR_RE = re.compile(r"(?<!\\)(?<!\$)(?<![a-zA-Z0-9_])\$(\d+(?:[.,]\d+)?)(?=\s|$|[.,;:!?)])")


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


def _repair_math_delimiters(text: str) -> str:
    """Chuẩn hóa khoảng trắng trong delimiter và vá dấu $, $$, \\(...\\), \\[...\\], {} bị lệch."""
    s = text
    if not s:
        return s

    # 1. Thu gọn khoảng trắng thừa sát dấu $...$ (VD: "$ \\frac{1}{2} $" -> "$\\frac{1}{2}$"), bỏ qua tiền tệ như "50$ và 100$"
    def _trim_inline_dollar(match: re.Match) -> str:
        lead_sp, inner, trail_sp = match.group(1), match.group(2), match.group(3)
        if not lead_sp and not trail_sp:
            return match.group(0)
        trimmed = inner.strip()
        if not trimmed or not _MATH_SIGNAL_RE.search(trimmed):
            return match.group(0)
        return f"${trimmed}$"

    s = _INLINE_DOLLAR_SPACE_RE.sub(_trim_inline_dollar, s)

    # 2. Thu gọn khoảng trắng thừa sát \( ... \)
    def _trim_inline_paren(match: re.Match) -> str:
        trimmed = match.group(2).strip()
        return f"\\({trimmed}\\)" if trimmed else match.group(0)

    s = _INLINE_PAREN_SPACE_RE.sub(_trim_inline_paren, s)

    # 3. Vá cặp \( ... \) hoặc \[ ... \] thiếu đóng ở cuối
    if s.count(r"\(") - s.count(r"\)") == 1:
        s = s + r"\)"
    if s.count(r"\[") - s.count(r"\]") == 1:
        s = s + r"\]"

    # 4. Vá dấu $$ bị lẻ ở cuối
    unesc = _strip_escaped_dollars(s)
    if unesc.count("$$") % 2 == 1:
        s = s + "$$"

    # 5. Vá dấu $ đơn lẻ (tránh phá ký hiệu tiền tệ như 50$ hoặc $50)
    unesc = _strip_escaped_dollars(s)
    no_disp = unesc.replace("$$", "")
    if no_disp.count("$") % 2 == 1:
        currency_fixed = _CURRENCY_DOLLAR_RE.sub(r"\1\\$", s)
        currency_fixed = _CURRENCY_PREFIX_DOLLAR_RE.sub(r"\\$\1", currency_fixed)
        fixed_no_disp = _strip_escaped_dollars(currency_fixed).replace("$$", "")
        if fixed_no_disp.count("$") % 2 == 0:
            s = currency_fixed
        else:
            s = s + "$"

    # 6. Cân bằng ngoặc nhọn {} chưa escape bên trong từng khối công thức toán (bỏ qua \{ và \})
    def _count_unescaped_braces(inner: str) -> tuple[int, int, list[int]]:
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
        return opens, closes, close_positions

    def _fix_braces(match: re.Match) -> str:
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
        opens, closes, close_positions = _count_unescaped_braces(inner)
        if opens > closes:
            inner = inner + ("}" * (opens - closes))
        elif closes > opens:
            extra = closes - opens
            for pos in reversed(close_positions[-extra:]):
                inner = inner[:pos] + inner[pos + 1:]
        return f"{open_d}{inner}{close_d}"

    s = _MATH_SEGMENT_RE.sub(_fix_braces, s)
    return s


def sanitize_latex(text: str) -> str:
    """Làm sạch các ký tự điều khiển, mất backslash hoặc double-backslash thừa trong LaTeX."""
    if not isinstance(text, str):
        return str(text or "")
    s = text
    # Chỉ phục hồi \f, \t, \b, \r khi đứng trước tiền tố lệnh LaTeX; giữ nguyên hoặc đổi TAB thường thành khoảng trắng
    s = re.sub(r"\x0c(rac(?=\s*[\{\d])|rac\b|orall\b|lat\b|box\b|rown\b)", r"\\f\1", s)
    s = s.replace("\x0c", " ")
    s = re.sub(
        r"\x09(o\b|ext(?:rm|bf|it|sf|tt)?\b|an(?:h)?\b|imes\b|heta\b|au\b|ilde\b|op\b|riangle(?:down|left|right)?\b|frac\b|herefore\b)",
        r"\\t\1",
        s,
    )
    s = s.replace("\x09", " ")
    s = re.sub(
        r"\x08(eta\b|inom\b|ig[a-z]*\b|egin\b|ar\b|f\b|m\b|oldsymbol\b|oxed\b|ot\b|ullet\b|mod\b|ecause\b)",
        r"\\b\1",
        s,
    )
    s = s.replace("\x08", "")
    s = re.sub(
        r"\x0d(ight(?:arrow|leftharpoons|harpoon(?:up|down))?\b|ho\b|angle\b|floor\b|ceil\b|m\b)",
        r"\\r\1",
        s,
    )

    # Khôi phục \neq / \nu / \neg / \nexists / \nabla / \notin bị tách dòng bên trong khối toán $...$ (hỗ trợ nhiều lần trong cùng biểu thức)
    for _ in range(6):
        repaired_nl = _BROKEN_NEWLINE_LATEX_RE.sub(r"\1\\n\2\3", s)
        if repaired_nl == s:
            break
        s = repaired_nl

    s = _LATEX_DOUBLE_BS_RE.sub(r"\\\1", s)

    # Khôi phục dấu \ bị mất bên trong khối toán $...$ / $$...$$ / \(...\) / \[...\]
    def _restore_missing_bs(match: re.Match) -> str:
        return _MISSING_BS_CMD_RE.sub(r"\\\1", match.group(0))

    s = _MATH_SEGMENT_RE.sub(_restore_missing_bs, s)
    return s


def normalize_math_text(text: str) -> str:
    """Chuẩn hóa toàn diện văn bản chứa LaTeX từ AI (khôi phục control-chars JSON, chuẩn hóa delimiter & khoảng trắng)."""
    if not isinstance(text, str):
        text = str(text or "")
    if not text:
        return ""
    cleaned = sanitize_latex(text)
    cleaned = _repair_math_delimiters(cleaned)
    # Chạy lại khôi phục backslash thiếu sau khi delimiter đã được vá cân bằng
    cleaned = _MATH_SEGMENT_RE.sub(lambda m: _MISSING_BS_CMD_RE.sub(r"\\\1", m.group(0)), cleaned)
    return cleaned


def _extract_balanced_json_block(text: str) -> Optional[str]:
    """Trích khối JSON cân bằng ngoặc đầu tiên ({...} hoặc [...]), tôn trọng chuỗi JSON."""
    start_idx = -1
    open_ch = ""
    close_ch = ""
    for i, ch in enumerate(text):
        if ch == "{":
            start_idx, open_ch, close_ch = i, "{", "}"
            break
        if ch == "[":
            start_idx, open_ch, close_ch = i, "[", "]"
            break
    if start_idx < 0:
        return None
    depth = 0
    in_str = False
    i = start_idx
    n = len(text)
    while i < n:
        ch = text[i]
        if in_str:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                if depth == 0:
                    return text[start_idx : i + 1]
        i += 1
    return None


def _escape_invalid_json_backslashes(text: str) -> str:
    """Tự động escape single-backslash LaTeX (\\sin, \\sqrt, \\alpha...) bên trong chuỗi JSON."""
    out: list[str] = []
    in_str = False
    i = 0
    n = len(text)
    valid_escapes = {'"', "\\", "/", "b", "f", "n", "r", "t"}
    hex_chars = set("0123456789abcdefABCDEF")
    while i < n:
        ch = text[i]
        if not in_str:
            out.append(ch)
            if ch == '"':
                in_str = True
            i += 1
            continue
        if ch == '"':
            in_str = False
            out.append(ch)
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            nxt = text[i + 1]
            if nxt in valid_escapes:
                out.append(ch)
                out.append(nxt)
                i += 2
                continue
            if nxt == "u" and i + 5 < n and all(c in hex_chars for c in text[i + 2 : i + 6]):
                out.append(text[i : i + 6])
                i += 6
                continue
            # Single-backslash LaTeX không hợp lệ trong JSON -> nhân đôi thành \\
            out.append("\\\\")
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def parse_llm_json_safe(raw_text: str) -> Any:
    """Parse JSON từ LLM an toàn: gỡ markdown fence, trích khối JSON cân bằng & tự escape single-backslash LaTeX."""
    cleaned = str(raw_text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    if not cleaned:
        raise json.JSONDecodeError("Empty LLM JSON response", cleaned, 0)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    candidate = _extract_balanced_json_block(cleaned) or cleaned
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        repaired = _escape_invalid_json_backslashes(candidate)
        return json.loads(repaired)


def sanitize_obj(obj: Any) -> Any:
    """Đệ quy chuẩn hóa chuỗi LaTeX trong dict/list."""
    if isinstance(obj, str):
        return normalize_math_text(obj)
    if isinstance(obj, list):
        return [sanitize_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: sanitize_obj(v) for k, v in obj.items()}
    return obj


def pseudonymize_name(name: str, salt: str = "studyboss_pii_2026") -> str:
    """Thay tên thật bằng mã định danh giả trước khi gửi LLM (Privacy by Design)."""
    h = hashlib.sha256(f"{salt}:{name}".encode("utf-8")).hexdigest()[:8]
    return f"Học viên #{h}"


def neutralize_prompt_tags(text: str) -> str:
    """Vô hiệu hóa mọi biến thể thẻ bọc chống thoát Prompt Injection."""
    return re.sub(
        r"</?\s*(document_content|user_question)\s*>",
        "[removed_tag]",
        str(text or ""),
        flags=re.IGNORECASE,
    )
