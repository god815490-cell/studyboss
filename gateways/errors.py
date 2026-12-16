"""Exceptions và cấu hình timeout dùng chung cho toàn bộ tầng LLM Gateways.

Tách riêng để cắt triệt để circular import giữa `gemini_gateway.py` và `openai_compatible.py`.
"""

import logging
import os
from typing import Optional

logger = logging.getLogger("studyboss.llm_errors")

DEFAULT_LLM_TIMEOUT_SEC = 28.0
DEFAULT_GEMINI_TIMEOUT_SEC = DEFAULT_LLM_TIMEOUT_SEC


class LLMGatewayError(RuntimeError):
    """Lỗi chuẩn hóa khi gọi các LLM Gateway (Gemini, OpenAI-compatible, Ollama)."""

    def __init__(
        self,
        user_message: str,
        status_code: Optional[int] = None,
        fail_fast: bool = False,
    ):
        super().__init__(user_message)
        self.user_message = user_message
        self.status_code = status_code
        self.fail_fast = fail_fast


# Alias tương thích ngược cho toàn bộ test & module cũ
GeminiAPIError = LLMGatewayError


def get_llm_timeout() -> float:
    """Đọc timeout từ biến môi trường GEMINI_TIMEOUT_SEC / LLM_TIMEOUT_SEC (Vercel mặc định 18s để fallback kịp, local 28s)."""
    raw = (os.environ.get("LLM_TIMEOUT_SEC") or os.environ.get("GEMINI_TIMEOUT_SEC") or "").strip()
    default_val = 18.0 if os.environ.get("VERCEL") else DEFAULT_LLM_TIMEOUT_SEC
    try:
        value = float(raw) if raw else default_val
    except ValueError:
        logger.warning(
            "Timeout '%s' không hợp lệ, dùng mặc định %ss.",
            raw,
            default_val,
        )
        value = default_val
    return min(120.0, max(5.0, value))


get_gemini_timeout = get_llm_timeout
