"""Concrete LLMGateway #1: GeminiGateway (Google Gemini REST API, độc lập hoàn toàn)."""

import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from core.ai_config import PROVIDER_GEMINI, gemini_primary_model
from core.interfaces import LLMGateway
from core.security import neutralize_prompt_tags, parse_llm_json_safe, sanitize_obj
from gateways.errors import (
    DEFAULT_GEMINI_TIMEOUT_SEC,
    GeminiAPIError,
    LLMGatewayError,
    get_gemini_timeout,
)
from gateways.llm_gateway import BaseStructuredLLMGateway

logger = logging.getLogger("studyboss.gemini_gateway")
_LAST_USED_MODEL_LOCAL = threading.local()


def get_last_used_gemini_model() -> str:
    """Trả về tên model Gemini thực tế vừa xử lý thành công trên luồng hiện tại (kể cả khi fallback)."""
    return str(getattr(_LAST_USED_MODEL_LOCAL, "model", "") or "")

GEMINI_API_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_GEMINI_MODEL_FAST = "gemini-4-hydrogen"
DEFAULT_GEMINI_MODEL_QUIZ = "gemini-4-hydrogen"
DEFAULT_GEMINI_MODEL_FALLBACK = "gemini-3.5-flash-lite"
DEFAULT_GEMINI_MAX_OUTPUT_TOKENS = 16384
DEFAULT_GEMINI_MAX_TEXT_CHARS = 36_000
_MODEL_COOLDOWN_UNTIL: Dict[str, float] = {}
_MODEL_COOLDOWN_LOCK = threading.Lock()
_COOLDOWN_SECONDS = 60.0

_SECRET_TOKEN_RE = re.compile(r"\b(?:AIza[0-9A-Za-z_\-]{10,}|AQ\.[0-9A-Za-z_\-\.]{10,})")


def redact_api_secrets(text: str, secret: str = "") -> str:
    """Che giấu triệt để API key (cả chuẩn AQ. mới và AIza cũ) khỏi log & thông báo lỗi."""
    if not text:
        return ""
    out = text.replace(secret, "***") if secret else text
    return _SECRET_TOKEN_RE.sub("***", out)


def _extract_google_error_message(raw_body: str, secret: str = "") -> str:
    safe_body = redact_api_secrets((raw_body or "").strip(), secret)
    if not safe_body:
        return ""
    try:
        parsed = json.loads(safe_body)
        if isinstance(parsed, dict):
            err_obj = parsed.get("error")
            if isinstance(err_obj, dict):
                msg = str(err_obj.get("message") or "").strip()
                status_str = str(err_obj.get("status") or "").strip()
                if msg and status_str:
                    return redact_api_secrets(f"{status_str} - {msg}", secret)
                if msg:
                    return redact_api_secrets(msg, secret)
            elif err_obj:
                return redact_api_secrets(str(err_obj), secret)
    except Exception:
        pass
    return safe_body[:240]


def get_gemini_models(role: str = "fast") -> List[str]:
    """
    Đọc danh sách model Gemini theo vai trò từ biến môi trường:
    - GEMINI_MODEL / GEMINI_MODEL_FAST: sinh khái niệm, RPG, Flashcard, Gauss Tutor (mặc định gemini-3.8-flash)
    - GEMINI_MODEL_QUIZ: sinh Quiz theo thang Bloom & Self-Critique
    - GEMINI_MODEL_FALLBACK: model dự phòng khi model chính gặp 429/503
    """
    fast_m = (gemini_primary_model() or DEFAULT_GEMINI_MODEL_FAST).removeprefix("models/").strip()
    quiz_raw = os.environ.get("GEMINI_MODEL_QUIZ", "").strip().removeprefix("models/").strip()
    quiz_m = quiz_raw or fast_m or DEFAULT_GEMINI_MODEL_QUIZ
    fb_raw = os.environ.get("GEMINI_MODEL_FALLBACK", "").strip().removeprefix("models/").strip()
    fb_m = fb_raw or DEFAULT_GEMINI_MODEL_FALLBACK

    primary = quiz_m if role == "quiz" else fast_m
    ordered: List[str] = []
    # Luôn ưu tiên gemini-3.5-flash-lite làm dự phòng bậc 1 trên Vercel để failover dưới 7 giây (tránh chuỗi 2 model chậm liên tiếp)
    chain = (primary, "gemini-3.5-flash-lite", fb_m) if os.environ.get("VERCEL") else (primary, fb_m, "gemini-3.5-flash-lite", "gemini-3.8-flash")
    for m in chain:
        if m and m not in ordered:
            ordered.append(m)
    return ordered


def _get_max_output_tokens() -> int:
    raw = os.environ.get("GEMINI_MAX_OUTPUT_TOKENS", "").strip()
    try:
        val = int(raw) if raw else DEFAULT_GEMINI_MAX_OUTPUT_TOKENS
    except ValueError:
        val = DEFAULT_GEMINI_MAX_OUTPUT_TOKENS
    return max(1024, min(65536, val))


def _get_thinking_budget(role: str) -> Optional[int]:
    """Lấy mức suy luận cho vai trò quiz (mặc định 1024 / MEDIUM) hoặc fast (0 -> LOW trên Gemini 3.8+)."""
    raw = os.environ.get("GEMINI_THINKING_BUDGET", "").strip()
    if raw:
        try:
            return max(0, min(8192, int(raw)))
        except ValueError:
            pass
    if role == "quiz":
        return 1024
    return 0


def _build_thinking_config(model_name: str, thinking_budget: Optional[int]) -> Optional[Dict[str, Any]]:
    """Tạo thinkingConfig tương thích từng thế hệ model (Gemini 3.8+/4 dùng thinkingLevel, 2.5 dùng thinkingBudget)."""
    if thinking_budget is None:
        return None
    low = (model_name or "").lower()
    if "lite" in low:
        return None
    if any(tag in low for tag in ("gemini-3.8", "gemini-3.7", "gemini-3.6", "gemini-3.1-pro", "gemini-4")):
        level = "LOW" if int(thinking_budget) <= 256 else "MEDIUM"
        return {"thinkingLevel": level}
    if "2.5" in low:
        return {"thinkingBudget": int(thinking_budget)}
    return None


def call_gemini_json(
    prompt: str,
    system_instruction: str = "",
    response_schema: Optional[Dict[str, Any]] = None,
    timeout: Optional[float] = None,
    *,
    models: Optional[List[str]] = None,
    temperature: float = 0.35,
    max_output_tokens: Optional[int] = None,
    thinking_budget: Optional[int] = None,
    history: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """
    Gọi Gemini REST API chỉ đọc key từ biến môi trường GEMINI_API_KEY:
    - Gửi key qua header x-goog-api-key (không đính trên URL).
    - Timeout mặc định 35s (ghi đè bằng `timeout` hoặc biến môi trường GEMINI_TIMEOUT_SEC).
    - Hỗ trợ `history` (6 tin nhắn gần nhất) khi gọi Gia sư Gauss.
    - Retry có backoff cho 429/503, fail-fast cho 401/403.
    """
    effective_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not effective_key:
        raise GeminiAPIError("Chưa cấu hình biến môi trường GEMINI_API_KEY.")

    request_timeout = float(timeout) if timeout else get_gemini_timeout()
    raw_target_models = models or get_gemini_models("fast")
    # Nếu có nhiều model, tạm đẩy model vừa bị 503/timeout trong 60s qua xuống cuối để failover tức thì (<2s)
    cooling_set: set[str] = set()
    if len(raw_target_models) > 1:
        now_mono = time.monotonic()
        with _MODEL_COOLDOWN_LOCK:
            healthy = [m for m in raw_target_models if _MODEL_COOLDOWN_UNTIL.get(m.removeprefix("models/").strip(), 0.0) <= now_mono]
            cooling = [m for m in raw_target_models if m not in healthy]
        cooling_set = {m.removeprefix("models/").strip() for m in cooling}
        target_models = healthy + cooling
    else:
        target_models = list(raw_target_models)
    eff_max_tokens = int(max_output_tokens) if max_output_tokens else _get_max_output_tokens()
    last_error: Optional[GeminiAPIError] = None
    _LAST_USED_MODEL_LOCAL.model = ""

    # Xây dựng danh sách contents theo chuẩn Gemini multi-turn (luân phiên user/model)
    contents: List[Dict[str, Any]] = []
    for turn in (history or [])[-6:]:
        t_text = neutralize_prompt_tags(str(turn.get("text") or "").strip()[:800])
        if not t_text:
            continue
        t_role = "model" if str(turn.get("role") or "").strip().lower() in ("assistant", "model") else "user"
        if contents and contents[-1]["role"] == t_role:
            contents[-1]["parts"][0]["text"] += "\n" + t_text
        else:
            contents.append({"role": t_role, "parts": [{"text": t_text}]})
    while contents and contents[0]["role"] == "model":
        contents.pop(0)
    if contents and contents[-1]["role"] == "user":
        contents[-1]["parts"][0]["text"] += "\n\n" + prompt
    else:
        contents.append({"role": "user", "parts": [{"text": prompt}]})

    on_vercel = bool(os.environ.get("VERCEL"))
    for idx_m, raw_model in enumerate(target_models):
        model = raw_model.removeprefix("models/").strip()
        is_cooling = model in cooling_set
        has_fallback_left = idx_m < len(target_models) - 1
        has_healthy_fallback = any(
            m.removeprefix("models/").strip() not in cooling_set
            for m in target_models[idx_m + 1 :]
        )
        # Không bao giờ cấp full timeout/2 lần thử cho model đang cooldown; chỉ giữ 4.5s/1 lần thử
        if is_cooling:
            per_model_timeout = min(request_timeout, 4.5 if on_vercel else 8.0)
        elif has_fallback_left and "lite" not in model.lower():
            per_model_timeout = min(request_timeout, 5.5 if on_vercel else 12.0)
        else:
            per_model_timeout = request_timeout
        # Gọi trực tiếp Native Gemini endpoint (KHÔNG đính ?key= trên URL, KHÔNG chuyển hướng key AQ. sang Vertex AI)
        url = f"{GEMINI_API_BASE_URL}/{model}:generateContent"
        gen_config: Dict[str, Any] = {
            "temperature": float(temperature),
            "maxOutputTokens": eff_max_tokens,
            "responseMimeType": "application/json",
        }
        if response_schema:
            gen_config["responseSchema"] = response_schema
        thinking_cfg = _build_thinking_config(model, thinking_budget)
        if thinking_cfg is not None:
            gen_config["thinkingConfig"] = thinking_cfg

        dropped_thinking = False
        if len(target_models) == 1:
            max_attempts = 3
        elif on_vercel and (is_cooling or has_healthy_fallback):
            max_attempts = 1
        else:
            max_attempts = 2
        attempt = 0
        while attempt < max_attempts:
            payload: Dict[str, Any] = {
                "contents": contents,
                "generationConfig": gen_config,
            }
            if system_instruction:
                payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

            data_bytes = json.dumps(payload).encode("utf-8")
            # Truyền GEMINI_API_KEY (opaque string: AQ.* hoặc AIza*) ĐÚNG MỘT LẦN qua header x-goog-api-key
            req = urllib.request.Request(
                url,
                data=data_bytes,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": effective_key,
                },
                method="POST",
            )
            current_attempt = attempt
            attempt += 1
            try:
                with urllib.request.urlopen(req, timeout=per_model_timeout) as resp:
                    resp_data = json.loads(resp.read().decode("utf-8"))

                feedback = resp_data.get("promptFeedback") or {}
                if feedback.get("blockReason"):
                    reason = feedback.get("blockReason")
                    logger.warning("Gemini (%s) chặn nội dung: blockReason=%s", model, reason)
                    raise GeminiAPIError(
                        f"Gemini từ chối xử lý do chính sách nội dung ({reason}).",
                        fail_fast=True,
                    )

                candidates = resp_data.get("candidates") or []
                if not candidates:
                    logger.warning("Gemini (%s) không trả về candidates nào.", model)
                    raise GeminiAPIError("Gemini không trả về nội dung phản hồi.")

                cand0 = candidates[0]
                finish_reason = cand0.get("finishReason", "STOP")
                if finish_reason in ("SAFETY", "RECITATION", "BLOCKLIST"):
                    logger.warning("Gemini (%s) dừng bất thường: finishReason=%s", model, finish_reason)
                    raise GeminiAPIError(
                        f"Phản hồi từ Gemini bị giới hạn ({finish_reason}).",
                        fail_fast=True,
                    )
                if finish_reason == "MAX_TOKENS":
                    logger.warning("Gemini (%s) bị cắt cụt phản hồi do MAX_TOKENS.", model)
                    raise GeminiAPIError("Phản hồi từ Gemini bị cắt ngắn do vượt quá giới hạn token (MAX_TOKENS).")

                parts = (cand0.get("content") or {}).get("parts") or []
                text_parts = [p.get("text", "") for p in parts if not p.get("thought") and p.get("text")]
                if not text_parts:
                    text_parts = [p.get("text", "") for p in parts if p.get("text")]
                if not text_parts:
                    raise GeminiAPIError("Gemini trả về phần nội dung rỗng.")

                raw_text = "\n".join(text_parts).strip()
                parsed = parse_llm_json_safe(raw_text)
                _LAST_USED_MODEL_LOCAL.model = model
                with _MODEL_COOLDOWN_LOCK:
                    _MODEL_COOLDOWN_UNTIL.pop(model, None)
                return sanitize_obj(parsed)

            except urllib.error.HTTPError as http_err:
                status = http_err.code
                raw_err = ""
                try:
                    raw_err = http_err.read().decode("utf-8", errors="ignore")[:600]
                except Exception:
                    pass
                safe_err_body = redact_api_secrets(raw_err[:300], effective_key)
                google_msg = _extract_google_error_message(raw_err, effective_key)

                if status == 400 and "thinking" in safe_err_body.lower() and "thinkingConfig" in gen_config and not dropped_thinking:
                    dropped_thinking = True
                    gen_config.pop("thinkingConfig", None)
                    attempt -= 1
                    continue

                logger.error("Gemini HTTP %s (%s, attempt %d): %s", status, model, current_attempt + 1, safe_err_body)

                if status in (401, 403):
                    detail = f" ({google_msg})" if google_msg else ""
                    raise GeminiAPIError(
                        f"Gemini API Key không hợp lệ hoặc không có quyền truy cập (HTTP 401/403){detail}.",
                        status_code=status,
                    )
                if status in (429, 500, 502, 503, 504):
                    if has_fallback_left:
                        with _MODEL_COOLDOWN_LOCK:
                            _MODEL_COOLDOWN_UNTIL[model] = time.monotonic() + _COOLDOWN_SECONDS
                    detail = f" ({google_msg})" if google_msg else ""
                    last_error = GeminiAPIError(
                        f"Gemini API đang quá tải hoặc hết hạn mức tạm thời (HTTP {status}){detail}.",
                        status_code=status,
                    )
                    if current_attempt < max_attempts - 1:
                        delay = 1.5 * (current_attempt + 1)
                        retry_after = http_err.headers.get("Retry-After") if http_err.headers else None
                        if retry_after is not None:
                            try:
                                parsed_delay = float(str(retry_after).strip())
                                if parsed_delay > 0:
                                    delay = min(5.0, parsed_delay)
                            except (ValueError, TypeError):
                                pass
                        time.sleep(delay)
                        continue
                    break
                detail = f": {google_msg}" if google_msg else "."
                last_error = GeminiAPIError(
                    f"Gemini API trả mã lỗi HTTP {status} (model={model}){detail}",
                    status_code=status,
                )
                break

            except urllib.error.URLError as url_err:
                safe_url_err = redact_api_secrets(str(url_err), effective_key)
                logger.error("Gemini network error (%s): %s", model, safe_url_err)
                last_error = GeminiAPIError("Không kết nối được tới máy chủ Gemini (mất mạng hoặc timeout).")
                break

            except TimeoutError:
                logger.error("Gemini read timeout (%s) sau %.1fs.", model, per_model_timeout)
                if has_fallback_left:
                    with _MODEL_COOLDOWN_LOCK:
                        _MODEL_COOLDOWN_UNTIL[model] = time.monotonic() + _COOLDOWN_SECONDS
                if last_error is None or last_error.status_code is None:
                    last_error = GeminiAPIError(f"Gemini phản hồi quá chậm (timeout {per_model_timeout:.0f}s).")
                if len(target_models) == 1 and request_timeout < 20.0 and current_attempt < 1:
                    time.sleep(1.5)
                    continue
                break

            except GeminiAPIError as ge:
                if ge.fail_fast:
                    raise
                last_error = ge
                break

            except Exception as exc:
                safe_exc = redact_api_secrets(str(exc), effective_key)
                logger.error("Gemini parse/unexpected error (%s): %s", model, safe_exc)
                last_error = GeminiAPIError("Phản hồi JSON từ Gemini không hợp lệ hoặc bị cắt giữa chừng.")
                break

    raise last_error or GeminiAPIError("Không thể gọi Gemini API.")


class GeminiGateway(BaseStructuredLLMGateway):
    """Triển khai độc lập `LLMGateway(ABC)` cho Google Gemini REST API."""

    def __init__(
        self,
        fallback_gateway: Optional[LLMGateway] = None,
        json_caller: Optional[Callable[..., Dict[str, Any]]] = None,
    ):
        super().__init__(fallback_gateway=fallback_gateway)
        self._json_caller = json_caller

    def _is_configured(self) -> bool:
        return bool(os.environ.get("GEMINI_API_KEY", "").strip())

    def _provider_id(self) -> str:
        return PROVIDER_GEMINI

    def _display_name(self) -> str:
        return "Gemini AI"

    def _get_models(self, role: str = "fast") -> List[str]:
        return get_gemini_models(role)

    def _thinking_budget(self, role: str) -> Optional[int]:
        return _get_thinking_budget(role)

    def _source_label_pipeline(self, quiz_model: str) -> str:
        return f"Gemini AI Dual-Model ({quiz_model} · Bloom Pipeline)"

    def _resolve_used_model(self, fallback_model: str) -> str:
        return get_last_used_gemini_model() or fallback_model

    def _call_json(self, **kwargs) -> Dict[str, Any]:
        _LAST_USED_MODEL_LOCAL.model = ""
        if self._json_caller is not None:
            try:
                return self._json_caller(**kwargs)
            except TypeError:
                base_kwargs = {
                    k: v for k, v in kwargs.items()
                    if k in ("prompt", "system_instruction", "response_schema", "timeout")
                }
                return self._json_caller(**base_kwargs)
        return call_gemini_json(**kwargs)


# Alias tương thích ngược cho toàn bộ module & test cũ
GeminiAIGateway = GeminiGateway

__all__ = [
    "GEMINI_API_BASE_URL",
    "DEFAULT_GEMINI_TIMEOUT_SEC",
    "DEFAULT_GEMINI_MODEL_FAST",
    "DEFAULT_GEMINI_MODEL_QUIZ",
    "DEFAULT_GEMINI_MODEL_FALLBACK",
    "GeminiGateway",
    "GeminiAIGateway",
    "GeminiAPIError",
    "LLMGatewayError",
    "call_gemini_json",
    "get_gemini_models",
    "get_gemini_timeout",
    "redact_api_secrets",
]
