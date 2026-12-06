#!/usr/bin/env python
"""Kiểm tra nhanh kết nối AI thật của StudyBoss 3.1:  python check_ai_connection.py

- Tự động nạp `.env` bằng `os.environ.setdefault` (không ghi đè env hệ thống, TUYỆT ĐỐI không in API key).
- Gọi trực tiếp qua đúng 1 `LLMGateway` chuẩn của hệ thống (`UnifiedLLMGateway` -> `GeminiGateway`).
- Gửi 1 câu hỏi tiếng Việt ngắn tới Gemini API thật, in rõ câu trả lời, tên model và thời gian phản hồi (ms);
  nếu lỗi thì in rõ HTTP status code và thông báo lỗi từ Google.
"""

import os
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from core.env_loader import load_dotenv_file

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
LOADED = load_dotenv_file(ENV_PATH, override=False)

import ai_engine  # noqa: E402
from core.ai_config import PROVIDER_OLLAMA, provider_log_line  # noqa: E402
from gateways.errors import LLMGatewayError  # noqa: E402
from gateways.gemini_gateway import redact_api_secrets  # noqa: E402

QUESTION = "Giải thích ngắn gọn khái niệm RAG (Retrieval-Augmented Generation) bằng tiếng Việt trong 2 câu."
SCHEMA = {
    "type": "OBJECT",
    "properties": {"text": {"type": "STRING"}},
    "required": ["text"],
}
SYSTEM = "Bạn là gia sư AI đại học. Trả lời bằng tiếng Việt súc tích, dễ hiểu, tối đa 3 câu, trả về JSON dạng {\"text\": \"...\"}."


def _scrub(text: str) -> str:
    out = str(text or "")
    for env_key in ("GEMINI_API_KEY", "LLM_API_KEY"):
        secret = os.environ.get(env_key, "").strip()
        if secret:
            out = redact_api_secrets(out, secret)
    return redact_api_secrets(out)


def main() -> int:
    if ENV_PATH.is_file():
        print(f".env: đã nạp {LOADED} biến mới từ {ENV_PATH.name}", flush=True)
    else:
        print(f".env: KHÔNG tìm thấy {ENV_PATH.name} (đang dùng biến môi trường hệ thống)", flush=True)

    gateway = ai_engine._default_ai_gateway
    info = gateway.get_provider_info()
    print(provider_log_line(info), flush=True)
    if not info["active"]:
        print("✗ Chưa có AI provider nào sẵn sàng. Hãy cấu hình file .env và điền API key.", flush=True)
        print(f"  Lý do: {_scrub(info['reason'])}", flush=True)
        return 2

    print(f"→ Câu hỏi kiểm thử: {QUESTION}", flush=True)
    start = time.perf_counter()
    try:
        res, used_info = gateway.ping(
            QUESTION,
            system_instruction=SYSTEM,
            response_schema=SCHEMA,
        )
    except LLMGatewayError as exc:
        ms = (time.perf_counter() - start) * 1000
        code = f" [HTTP {exc.status_code}]" if exc.status_code else ""
        print(f"✗ THẤT BẠI sau {ms:.0f} ms | Model: {info['model']}{code}: {_scrub(exc.user_message)}")
        hint = {
            400: "Kiểm tra lại tên GEMINI_MODEL hoặc tham số request.",
            401: "API key sai, bị thu hồi hoặc hết hạn.",
            403: "API key không đủ quyền truy cập Generative Language API hoặc bị giới hạn dự án/khu vực.",
            404: "Tên model trong GEMINI_MODEL không tồn tại trên endpoint v1beta.",
            429: "Hết quota / vượt giới hạn tốc độ (rate limit).",
            500: "Máy chủ AI đang gặp lỗi nội bộ.",
            503: "Dịch vụ AI tạm quá tải, hãy thử lại sau ít giây.",
        }.get(exc.status_code or 0)
        if hint:
            print(f"  Gợi ý: {hint}")
        elif exc.status_code is None:
            print("  Gợi ý: kiểm tra kết nối mạng/proxy/firewall hoặc tăng GEMINI_TIMEOUT_SEC.")
        return 1
    except Exception as exc:
        ms = (time.perf_counter() - start) * 1000
        print(f"✗ THẤT BẠI sau {ms:.0f} ms | Model: {info['model']}: {type(exc).__name__}: {_scrub(str(exc))}")
        if info["provider"] == PROVIDER_OLLAMA:
            print("  Gợi ý: chạy `ollama serve` và `ollama pull <OLLAMA_MODEL>`.")
        return 1

    ms = (time.perf_counter() - start) * 1000
    text = res.get("text") if isinstance(res, dict) else None
    answer_str = _scrub(str(text or res))
    print(
        f"✓ THÀNH CÔNG [HTTP 200] | Model: {used_info['model']} | "
        f"Provider: {used_info['display']} | Thời gian phản hồi: {ms:.0f} ms"
    )
    print("─" * 64)
    print(answer_str)
    print("─" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())
