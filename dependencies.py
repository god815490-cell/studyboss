"""Dependency Injection container, session/cookie helpers, AI status cache & view renderer."""

import os
import time
from pathlib import Path
from typing import Optional

from fastapi import Request
from fastapi.templating import Jinja2Templates

import ai_engine
import database
from core.ai_config import resolve_ai_provider
from core.rate_limit import SimpleRateLimiter
from core.security import sanitize_obj
from gateways.document_extractor import DefaultDocumentExtractor
from services.auth_service import AuthService
from services.calendar_service import CalendarService
from services.gameplay_service import GameplayService
from services.study_service import StudyService
from services.tutor_service import TutorService

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

ACCOUNT_COOKIE_NAME = "studyboss_session"
GUEST_COOKIE_NAME = "studyboss_guest_session"
DEV_MODE = os.environ.get("DEV_MODE", "0") == "1"
HTTPS_ONLY = os.environ.get("HTTPS_ONLY", "1" if os.environ.get("VERCEL") else "0") == "1"
MAX_UPLOAD_SIZE = 15 * 1024 * 1024  # 15 MB
UPLOAD_CHUNK_SIZE = 64 * 1024        # 64 KB

EMPTY_REALM_FALLBACK = {
    "id": "",
    "name": "Chưa có giáo trình",
    "symbol": r"$\Omega$",
    "pages": 0,
    "analyzed_pages": 0,
    "was_truncated": False,
    "chapters_done": 0,
    "chapters_total": 0,
    "next_boss": "Chưa mở khóa",
    "progress": 0,
    "summary": "Bạn chưa có giáo trình nào. Hãy quay lại Sảnh chính và tải lên file PDF/DOCX/TXT để AI tự động tạo lộ trình học!",
    "ai_source": "Chưa có dữ liệu",
    "ai_warning": "",
    "confidence_band": "low",
    "source_excerpt": "",
    "nodes": [],
    "chapters": [],
    "quiz_bank": [],
    "flashcards": [],
}

# Dependency Injection: Repository -> Gateways (Hybrid 3-Tier Cascade) -> Services
_ollama_gateway = ai_engine._default_ollama_gateway
_ai_gateway = ai_engine._default_ai_gateway

tutor_service = TutorService(repo=database.default_repo, ai_gateway=_ai_gateway)
study_service = StudyService(
    repo=database.default_repo,
    extractor=DefaultDocumentExtractor(),
    ai_gateway=_ai_gateway,
    tutor_service=tutor_service,
)
gameplay_service = GameplayService(repo=database.default_repo)
auth_service = AuthService(repo=database.default_repo)
calendar_service = CalendarService(repo=database.default_repo)

ai_rate_limiter = SimpleRateLimiter(max_requests=15, window_seconds=60)
auth_rate_limiter = SimpleRateLimiter(max_requests=12, window_seconds=60)
upload_rate_limiter = SimpleRateLimiter(max_requests=6, window_seconds=60)

_ai_status_cache: dict = {}


def get_repo():
    """Tra cứu động repository hiện hành (tương thích monkeypatch `database.default_repo` trong test)."""
    return database.default_repo


def get_auth_service() -> AuthService:
    auth_service.repo = database.default_repo
    return auth_service


def get_calendar_service() -> CalendarService:
    calendar_service.repo = database.default_repo
    return calendar_service


def get_ai_status() -> dict:
    """Trạng thái AI hiện hành (provider/model/label/reason) — KHÔNG chứa API key."""
    sig = tuple(os.environ.get(k, "") for k in (
        "AI_PROVIDER", "GEMINI_API_KEY", "GEMINI_MODEL", "GEMINI_MODEL_FAST", "GEMINI_MODEL_QUIZ",
        "LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL",
        "OLLAMA_ENABLED", "OLLAMA_BASE_URL", "OLLAMA_MODEL",
    ))
    cached = _ai_status_cache.get("v")
    now = time.monotonic()
    if cached and cached[0] == sig and now - cached[1] < 30:
        return cached[2]
    info = resolve_ai_provider(ollama_probe=_ollama_gateway.resolve_available_model)
    _ai_status_cache["v"] = (sig, now, info)
    return info


def get_active_ai_provider_label() -> str:
    return get_ai_status()["label"]


def set_signed_session_cookie(response, acc_id: str) -> None:
    response.set_cookie(
        key=ACCOUNT_COOKIE_NAME,
        value=database.sign_cookie_value(acc_id),
        httponly=True,
        samesite="lax",
        secure=HTTPS_ONLY,
        max_age=30 * 24 * 3600,
    )
    response.delete_cookie(key=GUEST_COOKIE_NAME)


def set_ephemeral_guest_cookie(response, guest_id: str) -> None:
    """Cookie phiên tạm (KHÔNG đặt max_age/expires) — trình duyệt tự xóa ngay khi đóng web."""
    response.set_cookie(
        key=GUEST_COOKIE_NAME,
        value=database.sign_cookie_value(guest_id),
        httponly=True,
        samesite="lax",
        secure=HTTPS_ONLY,
    )


def get_ephemeral_guest_id(request: Request) -> Optional[str]:
    in_state = getattr(request.state, "ephemeral_guest_id", None)
    if in_state and str(in_state).startswith("guest_"):
        return str(in_state)
    raw_guest = request.cookies.get(GUEST_COOKIE_NAME)
    verified = database.verify_cookie_value(raw_guest)
    if verified and verified.startswith("guest_") and database.default_repo.account_exists(verified):
        return verified
    return None


def prepare_ephemeral_guest_if_needed(request: Request) -> Optional[str]:
    """Cấp phiên Khách tạm thời (chỉ trên route giao diện/state thật, bỏ qua auth/static/health)."""
    path = request.url.path
    if path.startswith("/static") or path in (
        "/api/health", "/sw.js", "/favicon.ico", "/robots.txt",
        "/api/login", "/api/logout", "/api/account/create", "/api/account/switch",
    ):
        return None
    if not (path == "/" or path.startswith("/api/town") or path in ("/dashboard", "/quiz", "/boss", "/shop", "/calendar", "/stats", "/map", "/realm", "/quests", "/gauss", "/flashcard")):
        return None
    host = (request.headers.get("host") or "").split(":")[0].strip().lower()
    if host == "testserver":
        return None
    raw_session = request.cookies.get(ACCOUNT_COOKIE_NAME)
    verified_user = database.verify_cookie_value(raw_session)
    if verified_user and database.default_repo.account_exists(verified_user):
        return None
    if get_ephemeral_guest_id(request):
        return None
    guest_id = database.default_repo.create_ephemeral_guest()
    request.state.ephemeral_guest_id = guest_id
    return guest_id


def get_active_acc_id(request: Request) -> str:
    ephemeral_new = getattr(request.state, "ephemeral_guest_id", None)
    if ephemeral_new:
        return ephemeral_new
    raw_cookie = request.cookies.get(ACCOUNT_COOKIE_NAME)
    verified_id = database.verify_cookie_value(raw_cookie)
    if verified_id and database.default_repo.account_exists(verified_id):
        return verified_id
    guest_id = get_ephemeral_guest_id(request)
    if guest_id:
        return guest_id
    return "guest"


def pick_realm_safe(state: dict, realm_id: str = "") -> dict:
    realms = state.get("realms") or []
    if not realms:
        return dict(EMPTY_REALM_FALLBACK)
    if realm_id:
        found = next((r for r in realms if r["id"] == realm_id), None)
        if found:
            return found
    return realms[0]


def render_screen(
    request: Request,
    screen_id: str,
    template_file: str,
    title: str,
    show_sidebar: bool = True,
    extra: Optional[dict] = None,
    preloaded_state: Optional[dict] = None,
):
    repo = get_repo()
    acc_id = preloaded_state["user"]["id"] if preloaded_state else get_active_acc_id(request)
    state = sanitize_obj(
        preloaded_state if preloaded_state is not None else repo.get_full_state(acc_id, include_answers=False)
    )

    assets_flags = {
        "has_local_tailwind": (STATIC_DIR / "css" / "tailwind.min.css").is_file(),
        "has_local_katex": (STATIC_DIR / "katex" / "katex.min.js").is_file() and (STATIC_DIR / "katex" / "katex.min.css").is_file(),
        "has_local_dompurify": (STATIC_DIR / "js" / "purify.min.js").is_file(),
    }

    ctx = {
        "request": request,
        "active_page": screen_id,
        "page_title": title,
        "show_sidebar": show_sidebar,
        "data": state,
        "ai_status": get_ai_status(),
        **assets_flags,
    }
    if extra:
        ctx.update(sanitize_obj(extra))

    response = templates.TemplateResponse(request=request, name=template_file, context=ctx)
    if not request.cookies.get(ACCOUNT_COOKIE_NAME) and acc_id == "guest":
        set_signed_session_cookie(response, "guest")
    return response
