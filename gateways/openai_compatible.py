"""Concrete LLMGateway #2: OpenAICompatibleGateway (Groq / OpenRouter / DeepSeek / OpenAI).

Đọc cấu hình qua `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` và gọi chuẩn `/chat/completions`.
Hoàn toàn độc lập với `gemini_gateway.py` (zero circular import). Key gửi qua header Authorization và không bao giờ ghi log.
"""

import json
import logging
import re
import socket
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from core.ai_config import PROVIDER_OPENAI, get_openai_config, openai_display_name
from core.interfaces import LLMGateway
from core.security import neutralize_prompt_tags, sanitize_obj
from gateways.errors import LLMGatewayError, get_llm_timeout
from gateways.llm_gateway import BaseStructuredLLMGateway

logger = logging.getLogger("studyboss.openai_gateway")


def _redact(text: str, secret: str) -> str:
    return text.replace(secret, "***") if secret else text


def call_openai_compatible_json(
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
    """Gọi endpoint OpenAI-compatible `/chat/completions`, hỗ trợ JSON mode, multi-turn `history` (6 tin nhắn) và auto-retry."""
    cfg = get_openai_config()
    key, base, default_model = cfg["api_key"], cfg["base_url"], cfg["model"]
    if not (key and base):
        raise LLMGatewayError("Chưa cấu hình LLM_API_KEY / LLM_BASE_URL trong .env.")

    request_timeout = float(timeout) if timeout else get_llm_timeout()
    target_models = [m for m in (models or []) if m] or ([default_model] if default_model else [])
    if not target_models:
        raise LLMGatewayError("Chưa cấu hình LLM_MODEL trong .env.")

    sys_text = system_instruction or ""
    if response_schema:
        sys_text += (
            "\n\nBẮT BUỘC trả về DUY NHẤT một JSON object hợp lệ (không markdown, không giải thích ngoài JSON) "
            "đúng JSON Schema sau:\n" + json.dumps(response_schema, ensure_ascii=False)
        )
    else:
        sys_text += "\n\nBẮT BUỘC trả về DUY NHẤT một JSON object hợp lệ."

    messages: List[Dict[str, str]] = [{"role": "system", "content": sys_text.strip()}]
    for turn in (history or [])[-6:]:
        t_text = neutralize_prompt_tags(str(turn.get("text") or "").strip()[:800])
        if t_text:
            role = "assistant" if str(turn.get("role") or "").lower() in ("assistant", "model") else "user"
            messages.append({"role": role, "content": t_text})
    messages.append({"role": "user", "content": prompt})

    url = f"{base}/chat/completions"
    last_error: Optional[LLMGatewayError] = None

    for model in target_models:
        use_json_mode = True
        attempt = 0
        while attempt < 3:
            payload: Dict[str, Any] = {
                "model": model,
                "messages": messages,
                "temperature": float(temperature),
            }
            if max_output_tokens:
                payload["max_tokens"] = int(max_output_tokens)
            if use_json_mode:
                payload["response_format"] = {"type": "json_object"}
            req = urllib.request.Request(
                url,
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {key}",
                    "User-Agent": "StudyBoss/3.1",
                },
                method="POST",
            )
            attempt += 1
            try:
                with urllib.request.urlopen(req, timeout=request_timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                choices = data.get("choices") or []
                if not choices:
                    raise LLMGatewayError(f"API ({model}) không trả về choices nào.")
                content = ((choices[0].get("message") or {}).get("content") or "").strip()
                if not content:
                    raise LLMGatewayError(f"API ({model}) trả về nội dung rỗng.")
                if choices[0].get("finish_reason") == "length":
                    raise LLMGatewayError(f"Phản hồi từ {model} bị cắt ngắn do vượt giới hạn token (finish_reason=length).")
                content = re.sub(r"^```(?:json)?\s*", "", content)
                content = re.sub(r"\s*```$", "", content)
                try:
                    return sanitize_obj(json.loads(content))
                except json.JSONDecodeError:
                    m = re.search(r"\{.*\}", content, re.S)
                    if not m:
                        raise LLMGatewayError(f"Phản hồi JSON từ {model} không hợp lệ.")
                    return sanitize_obj(json.loads(m.group(0)))
            except urllib.error.HTTPError as http_err:
                status = http_err.code
                body = ""
                try:
                    body = _redact(http_err.read().decode("utf-8", errors="ignore")[:300], key)
                except Exception:
                    pass
                logger.error("LLM HTTP %s (%s, lần %d): %s", status, model, attempt, body)
                if use_json_mode and status in (400, 422) and ("response_format" in body.lower() or "json" in body.lower()):
                    use_json_mode = False
                    continue
                if status in (401, 403):
                    raise LLMGatewayError(
                        f"LLM_API_KEY không hợp lệ hoặc không có quyền truy cập (HTTP {status}).", status_code=status
                    )
                if status == 404:
                    last_error = LLMGatewayError(
                        f"Sai LLM_BASE_URL hoặc tên model '{model}' không tồn tại (HTTP 404).", status_code=status
                    )
                    break
                if status in (429, 500, 502, 503, 504):
                    last_error = LLMGatewayError(
                        f"API đang quá tải hoặc hết quota tạm thời (HTTP {status}).", status_code=status
                    )
                    if attempt < 2:
                        time.sleep(1.5)
                        continue
                    break
                last_error = LLMGatewayError(f"API trả mã lỗi HTTP {status}: {body[:120]}", status_code=status)
                break
            except (socket.timeout, TimeoutError):
                logger.error("LLM timeout (%s) sau %.0fs", model, request_timeout)
                last_error = LLMGatewayError(f"API phản hồi quá chậm (timeout {request_timeout:.0f}s).")
                break
            except urllib.error.URLError as url_err:
                logger.error("LLM network error (%s): %s", model, url_err)
                last_error = LLMGatewayError(f"Không kết nối được tới {base} (mất mạng, sai URL hoặc bị chặn).")
                break
            except LLMGatewayError as ge:
                if ge.fail_fast:
                    raise
                last_error = ge
                break
            except Exception as exc:
                logger.error("LLM parse/unexpected error (%s): %s", model, exc)
                last_error = LLMGatewayError(f"Phản hồi JSON từ {model} không hợp lệ hoặc bị cắt giữa chừng.")
                break

    raise last_error or LLMGatewayError("Không thể gọi LLM API.")


class OpenAICompatibleGateway(BaseStructuredLLMGateway):
    """Triển khai độc lập `LLMGateway(ABC)` cho Groq, OpenRouter, DeepSeek và mọi API chuẩn OpenAI."""

    def __init__(
        self,
        fallback_gateway: Optional[LLMGateway] = None,
        json_caller: Optional[Callable[..., Dict[str, Any]]] = None,
    ):
        super().__init__(fallback_gateway=fallback_gateway)
        self._json_caller = json_caller

    def _is_configured(self) -> bool:
        cfg = get_openai_config()
        return bool(cfg["api_key"] and cfg["base_url"] and cfg["model"])

    def _provider_id(self) -> str:
        return PROVIDER_OPENAI

    def _display_name(self) -> str:
        return openai_display_name(get_openai_config()["base_url"])

    def _get_models(self, role: str = "fast") -> List[str]:
        model = get_openai_config()["model"]
        return [model] if model else []

    def _call_json(self, **kwargs) -> Dict[str, Any]:
        if self._json_caller is not None:
            try:
                return self._json_caller(**kwargs)
            except TypeError:
                base_kwargs = {
                    k: v for k, v in kwargs.items()
                    if k in ("prompt", "system_instruction", "response_schema", "timeout")
                }
                return self._json_caller(**base_kwargs)
        return call_openai_compatible_json(**kwargs)


__all__ = [
    "OpenAICompatibleGateway",
    "call_openai_compatible_json",
]
