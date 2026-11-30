"""Các hàm bảo mật, làm sạch dữ liệu, ẩn danh hóa PII và chống Prompt Injection."""

import hashlib
import hmac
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


def sanitize_latex(text: str) -> str:
    """Làm sạch các ký tự điều khiển hoặc double-backslash thừa trong LaTeX."""
    if not isinstance(text, str):
        return str(text or "")
    s = text.replace("\x0c", "\\f").replace("\x09", "\\t").replace("\x08", "\\b")
    s = re.sub(
        r"\\\\(int|iint|oint|sin|cos|tan|cot|ln|log|frac|lim|sum|prod|sqrt|pi|infty|alpha|beta|gamma|Delta|Omega|partial|cdot|times|le|ge|ne|to|rightarrow|Rightarrow|left|right|text|mathcal|vec|sigma|mu|lambda|varepsilon|Phi)",
        r"\\\1",
        s,
    )
    return s


def sanitize_obj(obj: Any) -> Any:
    """Đệ quy làm sạch chuỗi LaTeX trong dict/list."""
    if isinstance(obj, str):
        return sanitize_latex(obj)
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
