"""Concrete LLMGateway #3: OllamaGateway (Local LLM chạy 100% Offline qua localhost:11434)."""

import http.client
import json
import logging
import os
import re
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from core.ai_config import PROVIDER_OLLAMA
from core.interfaces import LLMGateway
from core.security import neutralize_prompt_tags, sanitize_obj
from gateways.document_extractor import MAX_AI_TEXT_CHARS
from gateways.errors import LLMGatewayError
from gateways.llm_gateway import BaseStructuredLLMGateway

logger = logging.getLogger("studyboss.ollama_gateway")

DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "qwen2.5:3b"
DEFAULT_OLLAMA_TIMEOUT_SEC = 45.0


def get_ollama_config() -> Dict[str, Any]:
    """Đọc cấu hình Ollama từ biến môi trường (không hardcode thông tin nhạy cảm)."""
    base_url = (os.environ.get("OLLAMA_BASE_URL", "").strip() or DEFAULT_OLLAMA_BASE_URL).rstrip("/")
    env_model = os.environ.get("OLLAMA_MODEL", "").strip()
    model = env_model or DEFAULT_OLLAMA_MODEL
    raw_timeout = os.environ.get("OLLAMA_TIMEOUT_SEC", "").strip()
    try:
        timeout = float(raw_timeout) if raw_timeout else DEFAULT_OLLAMA_TIMEOUT_SEC
    except ValueError:
        timeout = DEFAULT_OLLAMA_TIMEOUT_SEC
    timeout = min(180.0, max(5.0, timeout))
    enabled_flag = os.environ.get("OLLAMA_ENABLED", "").strip().lower() or "auto"
    if enabled_flag == "auto" and os.environ.get("AI_PROVIDER", "").strip().lower() == "ollama":
        enabled_flag = "1"
    return {
        "base_url": base_url,
        "model": model,
        "model_explicit": bool(env_model),
        "timeout": timeout,
        "enabled": enabled_flag,
    }


def _make_http_conn(base_url: str, timeout: float) -> Tuple[http.client.HTTPConnection, str]:
    parsed = urlparse(base_url)
    host = parsed.hostname or "localhost"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    prefix = (parsed.path or "").rstrip("/")
    if parsed.scheme == "https":
        return http.client.HTTPSConnection(host, port, timeout=timeout), prefix
    return http.client.HTTPConnection(host, port, timeout=timeout), prefix


def _probe_ollama_model(base_url: str, requested_model: str, timeout: float = 0.5) -> Optional[str]:
    """Kiểm tra nhanh `/api/tags` bằng `http.client` (<0.5s), trả về tên model đã cài nếu sẵn sàng."""
    conn = None
    try:
        conn, prefix = _make_http_conn(base_url, timeout)
        conn.request("GET", f"{prefix}/api/tags")
        resp = conn.getresponse()
        if resp.status != 200:
            return None
        data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        installed = [
            str(m.get("name") or "").strip()
            for m in (data.get("models") or [])
            if isinstance(m, dict) and m.get("name")
        ]
        if not installed:
            return None
        req_low = requested_model.lower()
        for name in installed:
            n_low = name.lower()
            if n_low == req_low or n_low.startswith(f"{req_low}:") or req_low.split(":")[0] == n_low.split(":")[0]:
                return name
        return None
    except Exception:
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def call_ollama_chat_json(
    prompt: str,
    system_instruction: str = "",
    *,
    base_url: Optional[str] = None,
    model: Optional[str] = None,
    timeout: Optional[float] = None,
    temperature: float = 0.25,
    history: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """Gọi Ollama `/api/chat` thuần `http.client` với JSON output mode và hỗ trợ multi-turn `history` (6 tin nhắn)."""
    cfg = get_ollama_config()
    eff_base = (base_url or cfg["base_url"]).rstrip("/")
    eff_model = model or cfg["model"]
    eff_timeout = float(timeout) if timeout else cfg["timeout"]

    messages = []
    if system_instruction:
        messages.append({"role": "system", "content": system_instruction})
    for turn in (history or [])[-6:]:
        t_text = neutralize_prompt_tags(str(turn.get("text") or "").strip()[:800])
        if not t_text:
            continue
        t_role = "assistant" if str(turn.get("role") or "").strip().lower() in ("assistant", "model") else "user"
        messages.append({"role": t_role, "content": t_text})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": eff_model,
        "messages": messages,
        "stream": False,
        "format": "json",
        "options": {
            "temperature": float(temperature),
        },
    }
    data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    conn, prefix = _make_http_conn(eff_base, eff_timeout)
    try:
        conn.request(
            "POST",
            f"{prefix}/api/chat",
            body=data_bytes,
            headers={"Content-Type": "application/json"},
        )
        resp = conn.getresponse()
        body_raw = resp.read().decode("utf-8", errors="ignore")
        if resp.status >= 400:
            raise LLMGatewayError(
                f"Ollama trả mã lỗi HTTP {resp.status}: {body_raw[:200]}",
                status_code=resp.status,
            )
        resp_data = json.loads(body_raw)
    finally:
        conn.close()

    content = ((resp_data.get("message") or {}).get("content") or "").strip()
    if not content:
        raise LLMGatewayError("Ollama trả về phản hồi rỗng.")
    content = re.sub(r"^```(?:json)?\s*", "", content)
    content = re.sub(r"\s*```$", "", content)
    return sanitize_obj(json.loads(content))


class OllamaGateway(BaseStructuredLLMGateway):
    """Triển khai độc lập `LLMGateway(ABC)` cho Ollama Local LLM (Offline)."""

    def __init__(
        self,
        fallback_gateway: Optional[LLMGateway] = None,
        chat_caller: Optional[Callable[..., Dict[str, Any]]] = None,
    ):
        super().__init__(fallback_gateway=fallback_gateway)
        self._chat_caller = chat_caller

    def resolve_available_model(self) -> Optional[str]:
        cfg = get_ollama_config()
        if cfg["enabled"] in ("0", "false", "off", "no"):
            return None
        if self._chat_caller is not None:
            return cfg["model"]
        if cfg["enabled"] in ("1", "true", "on", "yes"):
            return cfg["model"]
        return _probe_ollama_model(cfg["base_url"], cfg["model"], timeout=0.5)

    def is_available(self) -> bool:
        return self.resolve_available_model() is not None

    def _is_configured(self) -> bool:
        return self.is_available()

    def _provider_id(self) -> str:
        return PROVIDER_OLLAMA

    def _display_name(self) -> str:
        return "Ollama Local"

    def _get_models(self, role: str = "fast") -> List[str]:
        model = self.resolve_available_model() or get_ollama_config()["model"]
        return [model] if model else []

    def _rag_limits(self) -> Tuple[int, int]:
        return 4, 3800

    def _max_doc_chars(self) -> int:
        return min(MAX_AI_TEXT_CHARS, 12_000)

    def _enable_self_critique(self) -> bool:
        return False

    def _source_label_direct(self, model: str) -> str:
        return f"Ollama Local LLM ({model} · Offline)"

    def _source_label_pipeline(self, quiz_model: str) -> str:
        return f"Ollama Local LLM ({quiz_model} · Offline)"

    def _source_label_tutor(self, model: str) -> str:
        return f"Ollama Local ({model})"

    def _format_analyze_warning(self, err: Exception, active_model: str) -> str:
        return f"Ollama Local ({active_model}) tạm lỗi ({err}). Đã chuyển sang AI Nội Bộ NLP v2."

    def _call_json(
        self,
        *,
        prompt: str,
        system_instruction: str = "",
        response_schema: Optional[Dict[str, Any]] = None,
        timeout: Optional[float] = None,
        models: Optional[List[str]] = None,
        temperature: float = 0.25,
        max_output_tokens: Optional[int] = None,
        thinking_budget: Optional[int] = None,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        cfg = get_ollama_config()
        eff_model = (models[0] if models else None) or self.resolve_available_model() or cfg["model"]
        sys_text = system_instruction or ""
        if response_schema:
            sys_text += (
                "\n\nBẮT BUỘC trả về DUY NHẤT một JSON object hợp lệ khớp JSON Schema sau:\n"
                + json.dumps(response_schema, ensure_ascii=False)
            )
        caller = self._chat_caller or call_ollama_chat_json
        return caller(
            prompt=prompt,
            system_instruction=sys_text.strip(),
            base_url=cfg["base_url"],
            model=eff_model,
            timeout=timeout or cfg["timeout"],
            temperature=temperature,
            history=history,
        )


# Alias tương thích ngược cho toàn bộ module & test cũ
OllamaAIGateway = OllamaGateway

__all__ = [
    "DEFAULT_OLLAMA_BASE_URL",
    "DEFAULT_OLLAMA_MODEL",
    "DEFAULT_OLLAMA_TIMEOUT_SEC",
    "OllamaGateway",
    "OllamaAIGateway",
    "call_ollama_chat_json",
    "get_ollama_config",
]
