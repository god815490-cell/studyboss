"""Cấu hình AI Provider dùng CHUNG cho Tạo Quiz & Gia sư Gauss (chỉ đọc biến môi trường, không bao giờ trả về giá trị API key).

Biến môi trường:
- AI_PROVIDER: auto | gemini | openai_compatible | ollama   (mặc định auto)
- Gemini:            GEMINI_API_KEY, GEMINI_MODEL (hoặc GEMINI_MODEL_FAST)
- OpenAI-compatible: LLM_API_KEY, LLM_BASE_URL, LLM_MODEL
- Ollama:            OLLAMA_BASE_URL, OLLAMA_MODEL

Thứ tự ưu tiên khi AI_PROVIDER=auto: Gemini -> OpenAI-compatible -> Ollama (nếu đang chạy) -> Offline RAG.
"""

import os
from typing import Any, Callable, Dict, Optional
from urllib.parse import urlparse

PROVIDER_AUTO = "auto"
PROVIDER_GEMINI = "gemini"
PROVIDER_OPENAI = "openai_compatible"
PROVIDER_OLLAMA = "ollama"
PROVIDER_OFFLINE = "offline"
VALID_PROVIDERS = (PROVIDER_AUTO, PROVIDER_GEMINI, PROVIDER_OPENAI, PROVIDER_OLLAMA)

DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen"
OFFLINE_REASON_NO_KEY = "chưa cấu hình API key trong .env"

_KNOWN_HOSTS = (
    ("groq.com", "Groq"),
    ("openrouter.ai", "OpenRouter"),
    ("deepseek.com", "DeepSeek"),
    ("api.openai.com", "OpenAI"),
    ("together", "Together AI"),
    ("mistral.ai", "Mistral"),
)


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def requested_provider() -> str:
    raw = _env("AI_PROVIDER").lower().replace("-", "_")
    if raw in ("openai", "openai_compat"):
        raw = PROVIDER_OPENAI
    return raw if raw in VALID_PROVIDERS else PROVIDER_AUTO


def gemini_primary_model() -> str:
    raw = _env("GEMINI_MODEL_FAST") or _env("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    return raw.removeprefix("models/").strip() or DEFAULT_GEMINI_MODEL


def get_openai_config() -> Dict[str, str]:
    return {
        "api_key": _env("LLM_API_KEY"),
        "base_url": _env("LLM_BASE_URL").rstrip("/"),
        "model": _env("LLM_MODEL"),
    }


def openai_display_name(base_url: str) -> str:
    host = (urlparse(base_url).hostname or "").lower()
    for needle, label in _KNOWN_HOSTS:
        if needle in host:
            return label
    return "OpenAI-compatible"


def _gemini_ready() -> bool:
    return bool(_env("GEMINI_API_KEY"))


def _openai_ready() -> bool:
    cfg = get_openai_config()
    return bool(cfg["api_key"] and cfg["base_url"] and cfg["model"])


def _ollama_info(probe: Optional[Callable[[], Optional[str]]]) -> Optional[str]:
    """Trả về tên model Ollama nếu khả dụng. `probe` do tầng gateway truyền vào (tránh phụ thuộc ngược)."""
    if probe is None:
        return None
    try:
        return probe()
    except Exception:
        return None


def resolve_ai_provider(ollama_probe: Optional[Callable[[], Optional[str]]] = None) -> Dict[str, Any]:
    """
    Trả về dict: provider, model, display, label, online (LLM đám mây/API), active (có LLM thật), reason.
    KHÔNG chứa API key.
    """
    req = requested_provider()
    gem_model = gemini_primary_model()
    oa = get_openai_config()

    def gemini() -> Dict[str, Any]:
        return {"provider": PROVIDER_GEMINI, "model": gem_model, "display": "Gemini AI", "online": True}

    def openai() -> Dict[str, Any]:
        disp = openai_display_name(oa["base_url"])
        return {"provider": PROVIDER_OPENAI, "model": oa["model"], "display": disp, "online": True}

    def ollama(model: str) -> Dict[str, Any]:
        return {"provider": PROVIDER_OLLAMA, "model": model, "display": "Ollama Local", "online": False}

    result: Optional[Dict[str, Any]] = None
    reason = OFFLINE_REASON_NO_KEY

    if req == PROVIDER_GEMINI:
        if _gemini_ready():
            result = gemini()
        else:
            reason = "AI_PROVIDER=gemini nhưng thiếu GEMINI_API_KEY trong .env"
    elif req == PROVIDER_OPENAI:
        if _openai_ready():
            result = openai()
        else:
            missing = [k for k, v in (("LLM_API_KEY", oa["api_key"]), ("LLM_BASE_URL", oa["base_url"]), ("LLM_MODEL", oa["model"])) if not v]
            reason = f"AI_PROVIDER=openai_compatible nhưng thiếu {', '.join(missing)} trong .env"
    elif req == PROVIDER_OLLAMA:
        model = _env("OLLAMA_MODEL") or "qwen2.5:3b"
        if os.environ.get("OLLAMA_ENABLED", "").strip().lower() in ("0", "false", "off", "no"):
            reason = "AI_PROVIDER=ollama nhưng OLLAMA_ENABLED=0"
        else:
            result = ollama(_ollama_info(ollama_probe) or model)
    else:  # auto
        if _gemini_ready():
            result = gemini()
        elif _openai_ready():
            result = openai()
        else:
            om = _ollama_info(ollama_probe)
            if om:
                result = ollama(om)

    if result is None:
        return {
            "provider": PROVIDER_OFFLINE,
            "model": "",
            "display": "Gia sư Nội Bộ (Offline RAG)",
            "label": "Gia sư Nội Bộ (Offline RAG)",
            "online": False,
            "active": False,
            "reason": reason,
        }
    result["label"] = f"{result['display']} ({result['model']})"
    result["active"] = True
    result["reason"] = ""
    return result


def is_cloud_llm_active() -> bool:
    """True nếu đang cấu hình Gemini/OpenAI-compatible (gọi API thật qua mạng)."""
    return bool(resolve_ai_provider()["online"])


def provider_log_line(info: Dict[str, Any]) -> str:
    if info["active"]:
        if info["provider"] == PROVIDER_GEMINI:
            return f"[AI] Active Provider: gemini | Model: {info['model']}"
        return f"[AI] Active Provider: {info['provider']} ({info['display']}) | Model: {info['model']}"
    http_code = info.get("status_code")
    code_part = f"HTTP {http_code} | " if http_code else ""
    return f"[AI] Active Provider: Offline Fallback | {code_part}Lý do: {info['reason']}"
