"""Cô lập test khỏi file `.env` trên máy: xóa/vô hiệu hóa mọi biến AI trước khi import `main` (chạy 100% offline)."""
import os

_AI_ENV_VARS = (
    "AI_PROVIDER", "GEMINI_API_KEY", "GEMINI_MODEL", "GEMINI_MODEL_FAST", "GEMINI_MODEL_QUIZ", "GEMINI_MODEL_FALLBACK",
    "LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "OLLAMA_BASE_URL", "OLLAMA_MODEL",
)
# Đặt chuỗi rỗng (thay vì pop) để `load_dotenv_file(override=False)` không nạp lại giá trị từ .env.
for _name in _AI_ENV_VARS:
    os.environ[_name] = ""
os.environ["OLLAMA_ENABLED"] = ""  # auto (test tự setenv khi cần)

try:
    import pytest

    @pytest.fixture(autouse=True)
    def _reset_upload_rate_limiter_between_tests():
        try:
            import dependencies
            dependencies.upload_rate_limiter._hits.clear()
        except Exception:
            pass
        yield
except ImportError:
    pass
