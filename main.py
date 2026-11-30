import asyncio
import collections
import json
import logging
import os
import re
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Literal, Optional
from urllib.parse import urlparse

import uvicorn
from fastapi import FastAPI, File, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field

import ai_engine
from core.progression import calculate_level_progress, total_xp_from_level
from core.security import hash_password, sanitize_obj, verify_password
from database import (
    default_repo,
    get_full_state,
    init_db,
    sign_cookie_value,
    verify_cookie_value,
)
from gateways.document_extractor import DefaultDocumentExtractor
from gateways.gemini_gateway import GeminiAIGateway
from gateways.local_fallback_gateway import RuleBasedAIGateway
from services.gameplay_service import GameplayService
from services.study_service import StudyService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("studyboss.main")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

ACCOUNT_COOKIE_NAME = "studyboss_session"
DEV_MODE = os.environ.get("DEV_MODE", "0") == "1"
HTTPS_ONLY = os.environ.get("HTTPS_ONLY", "0") == "1"
MAX_UPLOAD_SIZE = 15 * 1024 * 1024  # 15 MB
UPLOAD_CHUNK_SIZE = 64 * 1024        # 64 KB
FORBIDDEN_CHEAT_FIELDS = {
    "gold", "xp", "damage", "correct", "player_score",
    "opp_score", "amount", "xp_gain", "gold_gain",
}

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
    "nodes": [],
    "chapters": [],
    "quiz_bank": [],
    "flashcards": [],
}

# Dependency Injection: Repository -> Gateways -> Services
_ai_gateway = GeminiAIGateway(
    fallback_gateway=RuleBasedAIGateway(),
    json_caller=lambda **kwargs: ai_engine.call_gemini_json(**kwargs),
)
study_service = StudyService(
    repo=default_repo,
    extractor=DefaultDocumentExtractor(),
    ai_gateway=_ai_gateway,
)
gameplay_service = GameplayService(repo=default_repo)


# ==================== SLIDING-WINDOW RATE LIMITER ====================

class SimpleRateLimiter:
    def __init__(self, max_requests: int = 15, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._hits: dict = collections.defaultdict(collections.deque)

    def check(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 500:
                stale_keys = [k for k, d in self._hits.items() if not d or (now - d[-1]) > self.window_seconds]
                for sk in stale_keys:
                    del self._hits[sk]

            dq = self._hits[key]
            while dq and (now - dq[0]) > self.window_seconds:
                dq.popleft()
            if len(dq) >= self.max_requests:
                return False
            dq.append(now)
            return True


ai_rate_limiter = SimpleRateLimiter(max_requests=15, window_seconds=60)
auth_rate_limiter = SimpleRateLimiter(max_requests=12, window_seconds=60)


# ==================== LIFESPAN & MIDDLEWARES ====================

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db(False)
    logger.info("StudyBoss 3.1 đã khởi động (DEV_MODE=%s).", DEV_MODE)
    yield


app = FastAPI(title="StudyBoss 3.1 - AI Study RPG (Thesis Final)", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Thêm Security Headers bảo vệ XSS, Clickjacking, MIME-sniffing."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if HTTPS_ONLY:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com https://cdn.jsdelivr.net https://cdnjs.cloudflare.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.jsdelivr.net https://cdnjs.cloudflare.com; "
        "font-src 'self' https://fonts.gstatic.com https://cdn.jsdelivr.net https://cdnjs.cloudflare.com data:; "
        "img-src 'self' data:; "
        "connect-src 'self';"
    )
    return response


@app.middleware("http")
async def csrf_origin_guard(request: Request, call_next):
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        host = request.headers.get("host", "")
        origin = request.headers.get("origin")
        referer = request.headers.get("referer")
        check_url = origin or referer
        if check_url and host:
            parsed = urlparse(check_url)
            if parsed.netloc and parsed.netloc != host:
                return JSONResponse(
                    {"ok": False, "message": "Từ chối truy cập: Nguồn gốc yêu cầu (Origin/Referer) không hợp lệ (CSRF Guard)."},
                    status_code=403,
                )
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    for err in exc.errors():
        loc = err.get("loc", ())
        if err.get("type") == "extra_forbidden" and any(str(x) in FORBIDDEN_CHEAT_FIELDS for x in loc):
            return JSONResponse(
                {"ok": False, "message": "Từ chối truy cập: Không được phép gửi trực tiếp vàng, XP, sát thương hoặc đáp án từ client!"},
                status_code=400,
            )
    details = "; ".join(f"{'.'.join(str(x) for x in e.get('loc', []) if x != 'body')}: {e.get('msg')}" for e in exc.errors())
    return JSONResponse({"ok": False, "message": f"Dữ liệu gửi lên không hợp lệ ({details})."}, status_code=422)


# ==================== PYDANTIC REQUEST MODELS ====================

class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

class OnboardingRequest(StrictRequest):
    goal: Literal["high_score", "deep_understand", "quick_review"] = "high_score"
    daily_minutes: int = Field(default=15, ge=5, le=240)
    reminder_time: str = Field(default="20:30", pattern=r"^\d{2}:\d{2}$")
    rpg_class: Literal["Chiến binh", "Pháp sư", "Hộ vệ"] = "Chiến binh"

class LoginRequest(StrictRequest):
    email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)

class AccountSwitchRequest(StrictRequest):
    account_id: str = Field(..., min_length=1, max_length=40)

class AccountCreateRequest(StrictRequest):
    full_name: str = Field(..., min_length=1, max_length=80)
    email: Optional[str] = Field(default="", max_length=120)
    password: str = Field(default="studyboss123", min_length=6, max_length=128)
    rpg_class: Literal["Chiến binh", "Pháp sư", "Hộ vệ"] = "Chiến binh"

class RealmDeleteRequest(StrictRequest):
    realm_id: str = Field(..., min_length=1, max_length=80)

class CalendarAddRequest(StrictRequest):
    day_index: int = Field(..., ge=0, le=6)
    time: str = Field(default="20:30", max_length=20)
    title: str = Field(..., min_length=1, max_length=100)
    sub: str = Field(default="15 phút", max_length=60)
    type: Literal["quiz", "boss", "flashcard", "dungeon", "ai", "freeze"] = "quiz"

class CalendarEventIdRequest(StrictRequest):
    event_id: str = Field(..., min_length=1, max_length=64)

class RegenerateRealmRequest(StrictRequest):
    realm_id: str = Field(default="giai-tich-1", min_length=1, max_length=80)
    topic: str = Field(default="", max_length=500)

class GaussAskRequest(StrictRequest):
    question: str = Field(..., min_length=1, max_length=1000)
    realm_id: str = Field(default="", max_length=80)

class GoldEarnRequest(StrictRequest):
    problem_id: int = Field(..., ge=0, le=20)
    selected_index: int = Field(..., ge=0, le=3)

class QuizAnswerRequest(StrictRequest):
    question_id: int = Field(..., ge=1, le=10_000_000)
    selected_index: int = Field(..., ge=0, le=3)
    realm_id: str = Field(default="", max_length=80)

class Phase2Pair(StrictRequest):
    left_id: int = Field(..., ge=0, le=3)
    right_id: int = Field(..., ge=0, le=3)

class BossActionRequest(StrictRequest):
    action: Literal["attack", "heal", "fifty", "skip", "reset", "revive"]
    boss_id: str = Field(default="dragon", min_length=1, max_length=64)
    realm_id: str = Field(default="", max_length=80)
    question_id: Optional[int] = Field(default=None, ge=1, le=10_000_000)
    selected_index: Optional[int] = Field(default=None, ge=0, le=3)
    pairs: Optional[List[Phase2Pair]] = None

class DuelAnswerItem(StrictRequest):
    question_id: int = Field(..., ge=1, le=10_000_000)
    selected_index: int = Field(..., ge=0, le=3)

class ArenaDuelRequest(StrictRequest):
    opponent_id: str = Field(..., min_length=1, max_length=40)
    match_id: str = Field(..., min_length=16, max_length=100)
    answers: List[DuelAnswerItem] = Field(..., min_length=1, max_length=5)

class RaidAttackRequest(StrictRequest):
    question_id: int = Field(..., ge=1, le=10_000_000)
    selected_index: int = Field(..., ge=0, le=3)
    teammate_assist: bool = True

class ShopBuyRequest(StrictRequest):
    item: str = Field(..., min_length=1, max_length=64)

class FlashcardReviewRequest(StrictRequest):
    rating: Literal["again", "hard", "good"] = "good"
    flashcard_id: int = Field(..., ge=1, le=10_000_000)

class QuestClaimRequest(StrictRequest):
    id: str = Field(..., min_length=1, max_length=40)

class MapUnlockRequest(StrictRequest):
    realm_id: str = Field(default="giai-tich-1", min_length=1, max_length=80)
    node_num: int = Field(..., ge=1, le=20)

class ThemeRequest(StrictRequest):
    theme: Literal["night", "sunset", "emerald", "void"] = "night"


# ==================== AUTH, COOKIES & VIEW HELPERS ====================

def set_signed_session_cookie(response, acc_id: str):
    response.set_cookie(
        key=ACCOUNT_COOKIE_NAME,
        value=sign_cookie_value(acc_id),
        httponly=True,
        samesite="lax",
        secure=HTTPS_ONLY,
        max_age=30 * 24 * 3600,
    )


def get_active_acc_id(request: Request) -> str:
    raw_cookie = request.cookies.get(ACCOUNT_COOKIE_NAME)
    verified_id = verify_cookie_value(raw_cookie)
    if not verified_id:
        return "guest"
    return verified_id if default_repo.account_exists(verified_id) else "guest"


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
    acc_id = preloaded_state["user"]["id"] if preloaded_state else get_active_acc_id(request)
    state = sanitize_obj(preloaded_state if preloaded_state is not None else get_full_state(acc_id, include_answers=False))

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
        **assets_flags,
    }
    if extra:
        ctx.update(sanitize_obj(extra))

    response = templates.TemplateResponse(request=request, name=template_file, context=ctx)
    if not request.cookies.get(ACCOUNT_COOKIE_NAME) and acc_id == "guest":
        set_signed_session_cookie(response, "guest")
    return response


# ==================== PAGE ROUTES ====================

@app.get("/", response_class=HTMLResponse)
def root_view(request: Request):
    return render_screen(request, "dashboard", "dashboard.html", "Sảnh chính", True)

@app.get("/landing", response_class=HTMLResponse)
def landing_view(request: Request):
    return render_screen(request, "landing", "landing.html", "Trang chủ StudyBoss", False)

@app.get("/login", response_class=HTMLResponse)
def login_view(request: Request):
    return render_screen(request, "login", "login.html", "Đăng nhập & Bảo mật", False)

@app.get("/onboarding", response_class=HTMLResponse)
def onboarding_view(request: Request):
    return render_screen(request, "onboarding", "onboarding.html", "Chọn lối chơi của bạn", False)

@app.get("/dashboard", response_class=HTMLResponse)
def dashboard_view(request: Request):
    return render_screen(request, "dashboard", "dashboard.html", "Sảnh chính", True)

@app.get("/realm", response_class=HTMLResponse)
def realm_view(request: Request, id: str = ""):
    acc_id = get_active_acc_id(request)
    state = get_full_state(acc_id, include_answers=False)
    realm = dict(pick_realm_safe(state, id))
    realm["chapters"] = [
        {
            "num": n["num"],
            "title": f"Ch.{n['num']} {n['name']}",
            "boss": n["boss_name"],
            "boss_id": n["boss_id"],
            "accuracy": n.get("accuracy", 0),
            "quiz_count": n.get("quiz_count", 15),
            "fc_count": n.get("fc_count", 12),
            "status": "done" if "done" in n["status"] else ("current" if n["status"] == "current" else "locked"),
            "summary": n.get("quote", ""),
        }
        for n in realm.get("nodes", [])
    ]
    return render_screen(request, "realm", "realm.html", f"Vùng đất {realm['name']}", True, {"realm": realm}, preloaded_state=state)

@app.get("/quiz", response_class=HTMLResponse)
def quiz_view(request: Request, realm_id: str = ""):
    acc_id = get_active_acc_id(request)
    state = get_full_state(acc_id, include_answers=False)
    active_realm = pick_realm_safe(state, realm_id)
    return render_screen(
        request, "quiz", "quiz.html", f"Quiz: {active_realm['name']}", False,
        {"active_realm": active_realm, "active_quiz_bank": active_realm["quiz_bank"]},
        preloaded_state=state,
    )

@app.get("/boss", response_class=HTMLResponse)
def boss_view(request: Request, boss_id: str = "dragon", realm_id: str = ""):
    acc_id = get_active_acc_id(request)
    state = get_full_state(acc_id, include_answers=False)
    selected_boss = state["bosses"].get(boss_id, state["boss"])
    realm = pick_realm_safe(state, realm_id or selected_boss.get("realm_id", ""))
    return render_screen(
        request, "boss", "boss.html", f"Đánh Boss: {selected_boss.get('name', 'Boss')}", False,
        {"current_boss": selected_boss, "boss_quiz": realm["quiz_bank"], "active_realm_id": realm["id"]},
        preloaded_state=state,
    )

@app.get("/boss-phase2", response_class=HTMLResponse)
def boss_phase2_view(request: Request, boss_id: str = "dragon"):
    acc_id = get_active_acc_id(request)
    state = get_full_state(acc_id, include_answers=False)
    selected_boss = state["bosses"].get(boss_id, state["boss"])
    return render_screen(
        request, "boss-phase2", "boss_phase2.html", f"Trận Boss GĐ2: {selected_boss.get('name', 'Boss')}", False,
        {"current_boss": selected_boss},
        preloaded_state=state,
    )

@app.get("/calendar", response_class=HTMLResponse)
def calendar_view(request: Request):
    return render_screen(request, "calendar", "calendar.html", "Lịch hành trình", True)

@app.get("/stats", response_class=HTMLResponse)
def stats_view(request: Request):
    return render_screen(request, "stats", "stats.html", "Sổ tay chiến tích", True)

@app.get("/shop", response_class=HTMLResponse)
def shop_view(request: Request):
    return render_screen(request, "shop", "shop.html", "Cửa hàng phép thuật", True)

@app.get("/quests", response_class=HTMLResponse)
def quests_view(request: Request):
    return render_screen(request, "quests", "quests.html", "Bảng nhiệm vụ & Mỏ vàng", True)

@app.get("/map", response_class=HTMLResponse)
def map_view(request: Request, realm_id: str = ""):
    acc_id = get_active_acc_id(request)
    state = get_full_state(acc_id, include_answers=False)
    active_realm = pick_realm_safe(state, realm_id)
    return render_screen(request, "map", "map.html", "Bản đồ hành trình", True, {"active_realm": active_realm}, preloaded_state=state)

@app.get("/flashcard", response_class=HTMLResponse)
def flashcard_view(request: Request, realm_id: str = ""):
    acc_id = get_active_acc_id(request)
    state = get_full_state(acc_id, include_answers=False)
    active_realm = pick_realm_safe(state, realm_id)
    return render_screen(
        request, "flashcard", "flashcard.html", f"Flashcard: {active_realm['name']}", True,
        {"active_realm": active_realm, "active_flashcards": active_realm["flashcards"]},
        preloaded_state=state,
    )

@app.get("/arena", response_class=HTMLResponse)
def arena_view(request: Request):
    return render_screen(request, "arena", "arena.html", "Đấu trường bạn bè & Bảng xếp hạng", True)

@app.get("/raid", response_class=HTMLResponse)
def raid_view(request: Request):
    return render_screen(request, "raid", "raid.html", "Raid nhóm lớp: Titan Ôn Thi", True)

@app.get("/adaptive", response_class=HTMLResponse)
def adaptive_view(request: Request):
    return render_screen(request, "adaptive", "adaptive.html", "Độ khó thích ứng", True)

@app.get("/gauss", response_class=HTMLResponse)
def gauss_view(request: Request, realm_id: str = "", question_id: int = 0):
    acc_id = get_active_acc_id(request)
    state = get_full_state(acc_id, include_answers=False)
    active_realm = pick_realm_safe(state, realm_id)
    initial_question = ""
    if question_id > 0:
        question = next((q for q in active_realm.get("quiz_bank", []) if int(q.get("id", 0)) == question_id), None)
        if question:
            initial_question = question["question"]
    return render_screen(
        request, "gauss", "gauss.html", "Gia sư AI - Hiền triết Gauss", True,
        {"active_realm": active_realm, "initial_question": initial_question},
        preloaded_state=state,
    )

@app.get("/weekly-summary", response_class=HTMLResponse)
def weekly_summary_view(request: Request):
    return render_screen(request, "weekly-summary", "weekly_summary.html", "Tổng kết tuần", True)

@app.get("/notifications", response_class=HTMLResponse)
def notifications_view(request: Request):
    return render_screen(request, "notifications", "notifications.html", "Kịch bản thông báo", True)

@app.get("/design-system", response_class=HTMLResponse)
def design_system_view(request: Request):
    return render_screen(request, "settings", "design_system.html", "Cài đặt & Design System", True)


# ==================== AUTHENTICATION & ACCOUNT APIs ====================

@app.post("/api/login")
def api_login(request: Request, payload: LoginRequest):
    client_ip = request.client.host if request.client else "local"
    if not auth_rate_limiter.check(f"login:{client_ip}"):
        return JSONResponse(
            {"ok": False, "message": "⏳ Bạn thử đăng nhập quá nhiều lần. Vui lòng đợi 1 phút rồi thử lại!"},
            status_code=429,
        )

    email = payload.email.strip().lower()
    conn = default_repo.get_conn()
    try:
        row = conn.execute("SELECT id, full_name, password_hash FROM accounts WHERE LOWER(email) = ?", (email,)).fetchone()
    finally:
        conn.close()

    if not row or not verify_password(payload.password, row["password_hash"]):
        return JSONResponse({"ok": False, "message": "❌ Email hoặc mật khẩu không đúng!"}, status_code=401)

    resp = JSONResponse({"ok": True, "message": f"🏰 Chào mừng {row['full_name']} quay lại cổng thành!", "redirect": "/dashboard"})
    set_signed_session_cookie(resp, row["id"])
    return resp


@app.post("/api/logout")
def api_logout():
    resp = JSONResponse({"ok": True, "message": "👋 Đã đăng xuất an toàn! Chuyển về chế độ Học viên Trải nghiệm.", "redirect": "/login"})
    resp.delete_cookie(key=ACCOUNT_COOKIE_NAME)
    return resp


@app.post("/api/account/switch")
def api_account_switch(payload: AccountSwitchRequest):
    if not DEV_MODE:
        return JSONResponse(
            {"ok": False, "message": "🔒 Chế độ chuyển nhanh tài khoản chỉ mở khi bật DEV_MODE=1. Vui lòng đăng nhập bằng mật khẩu tại /login."},
            status_code=403,
        )
    user = default_repo.get_user_summary(payload.account_id)
    if not user:
        return JSONResponse({"ok": False, "message": "Không tìm thấy tài khoản!"}, status_code=404)

    resp = JSONResponse({"ok": True, "message": f"👤 Đã chuyển sang tài khoản {user['full_name']} (Hạng #{user['rank']})!", "user": user})
    set_signed_session_cookie(resp, payload.account_id)
    return resp


@app.post("/api/account/create")
def api_account_create(request: Request, payload: AccountCreateRequest):
    client_ip = request.client.host if request.client else "local"
    if not auth_rate_limiter.check(f"signup:{client_ip}"):
        return JSONResponse(
            {"ok": False, "message": "⏳ Quá nhiều yêu cầu tạo tài khoản từ địa chỉ này. Vui lòng thử lại sau 1 phút!"},
            status_code=429,
        )

    full_name = payload.full_name.strip()
    short_name = full_name.split()[-1]
    base_id = re.sub(r"[^a-z0-9]+", "", full_name.lower())[:12] or "knight"
    pw_hash = hash_password(payload.password)

    with default_repo.atomic_transaction() as (conn, cur):
        acc_id = base_id
        suffix = 1
        while cur.execute("SELECT 1 FROM accounts WHERE id = ?", (acc_id,)).fetchone():
            suffix += 1
            acc_id = f"{base_id}_{suffix}"

        email = (payload.email or "").strip().lower() or f"{acc_id}@studyboss.vn"
        if cur.execute("SELECT 1 FROM accounts WHERE LOWER(email) = ?", (email,)).fetchone():
            return JSONResponse({"ok": False, "message": "Email này đã được đăng ký!"}, status_code=409)

        default_inv = json.dumps({
            "owned": {"heal": 3, "fifty": 4, "skip": 2, "freeze": 1, "av_knight": 1, "th_night": 1, "fr_gold": 1},
            "equipped": {"avatar": "av_knight", "theme": "th_night", "frame": "fr_gold"},
        })
        prog = calculate_level_progress(total_xp_from_level(10, 500))
        cur.execute("""
        INSERT INTO accounts VALUES (?,?,?,?,?,?,0,?,'night','frame_gold',?,?,?,?,1,1500,1,5,5,'high_score',15,'20:30',?,'',5000,'',0,?)
        """, (
            acc_id, short_name, full_name, f"Tân Binh {payload.rpg_class}",
            email, pw_hash, short_name[0].upper(),
            prog["level"], prog["current_level_xp"], prog["xp_next"], prog["total_xp"],
            payload.rpg_class, default_inv,
        ))
        default_repo.seed_account_world(cur, acc_id, short_name, is_starter_hero=False)

    resp = JSONResponse({
        "ok": True,
        "message": f"🎉 Đã tạo tài khoản '{full_name}' (Email: {email} · Cấp 10 · 1.500 🪙)!",
        "account_id": acc_id,
    })
    set_signed_session_cookie(resp, acc_id)
    return resp


@app.post("/api/onboarding")
def api_onboarding(request: Request, payload: OnboardingRequest):
    acc_id = get_active_acc_id(request)
    with default_repo.atomic_transaction() as (conn, cur):
        cur.execute(
            "UPDATE accounts SET goal = ?, daily_minutes = ?, reminder_time = ?, rpg_class = ? WHERE id = ?",
            (payload.goal, payload.daily_minutes, payload.reminder_time, payload.rpg_class, acc_id),
        )
    goal_names = {"high_score": "Thi đạt điểm cao", "deep_understand": "Hiểu sâu kiến thức", "quick_review": "Ôn nhanh trước thi"}
    return JSONResponse({
        "ok": True,
        "message": f"✅ Đã lưu lối chơi: {goal_names[payload.goal]} · {payload.daily_minutes} phút/ngày · Nhắc lúc {payload.reminder_time} · Hệ {payload.rpg_class}!",
        "user": default_repo.get_user_summary(acc_id),
    })


@app.post("/api/realm/delete")
def api_realm_delete(request: Request, payload: RealmDeleteRequest):
    acc_id = get_active_acc_id(request)
    status, data = study_service.delete_realm(acc_id, payload.realm_id)
    return JSONResponse(data, status_code=status)


# ==================== SCHEDULE APIs ====================

@app.post("/api/calendar/add")
def api_calendar_add(request: Request, payload: CalendarAddRequest):
    acc_id = get_active_acc_id(request)
    ev_id = f"ev_{uuid.uuid4().hex[:8]}"
    with default_repo.atomic_transaction() as (conn, cur):
        cur.execute("""
        INSERT INTO schedule_events (account_id, id, day_index, time_str, title, sub, ev_type, done, rewarded)
        VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0)
        """, (acc_id, ev_id, payload.day_index, payload.time.strip(), payload.title.strip(), payload.sub.strip(), payload.type))

    sched = default_repo.get_schedule_only(acc_id)["schedule"]
    day_label = sched[payload.day_index]["day"]
    return JSONResponse({
        "ok": True,
        "message": f"📅 Đã thêm '{payload.time} {payload.title}' vào {day_label}!",
        "schedule": sched,
        "user": default_repo.get_user_summary(acc_id),
    })


@app.post("/api/calendar/toggle")
def api_calendar_toggle(request: Request, payload: CalendarEventIdRequest):
    acc_id = get_active_acc_id(request)
    with default_repo.atomic_transaction() as (conn, cur):
        row = cur.execute("SELECT * FROM schedule_events WHERE account_id = ? AND id = ?", (acc_id, payload.event_id)).fetchone()
        if not row:
            return JSONResponse({"ok": False, "message": "Không tìm thấy sự kiện lịch học!"}, status_code=404)

        new_done = 0 if row["done"] else 1
        already_rewarded = bool(row["rewarded"])

        if new_done == 1 and not already_rewarded:
            cur.execute("UPDATE schedule_events SET done = 1, rewarded = 1 WHERE account_id = ? AND id = ?", (acc_id, payload.event_id))
            default_repo.reward_account_sql(cur, acc_id, xp_add=25, gold_add=20)
            default_repo.log_activity(cur, acc_id, "calendar", xp_earned=25, gold_earned=20, meta_text=row["title"])
            msg = f"✓ Đã hoàn thành '{row['title']}'! Thưởng +25 XP & +20 🪙 (1 lần/mục)!"
        elif new_done == 1 and already_rewarded:
            cur.execute("UPDATE schedule_events SET done = 1 WHERE account_id = ? AND id = ?", (acc_id, payload.event_id))
            msg = f"✓ Đã đánh dấu lại '{row['title']}' (mục này đã nhận thưởng trước đó)."
        else:
            cur.execute("UPDATE schedule_events SET done = 0 WHERE account_id = ? AND id = ?", (acc_id, payload.event_id))
            msg = f"Đã chuyển '{row['title']}' về trạng thái chưa xong."

    return JSONResponse({
        "ok": True,
        "message": msg,
        "schedule": default_repo.get_schedule_only(acc_id)["schedule"],
        "user": default_repo.get_user_summary(acc_id),
    })


@app.post("/api/calendar/delete")
def api_calendar_delete(request: Request, payload: CalendarEventIdRequest):
    acc_id = get_active_acc_id(request)
    with default_repo.atomic_transaction() as (conn, cur):
        cur.execute("DELETE FROM schedule_events WHERE account_id = ? AND id = ?", (acc_id, payload.event_id))
    return JSONResponse({
        "ok": True,
        "message": "🗑️ Đã xóa mục lịch học!",
        "schedule": default_repo.get_schedule_only(acc_id)["schedule"],
        "user": default_repo.get_user_summary(acc_id),
    })


# ==================== AI PDF UPLOAD & GAUSS TUTOR APIs ====================

@app.post("/api/upload-pdf")
async def api_upload_pdf(request: Request, file: UploadFile = File(...)):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    client_ip = request.client.host if request.client else "local"
    if not ai_rate_limiter.check(f"ai:{acc_id}:{client_ip}"):
        return JSONResponse(
            {"ok": False, "message": "⏳ Bạn thao tác AI quá nhanh (tối đa 15 lần/phút). Vui lòng đợi ít giây rồi thử lại!"},
            status_code=429,
        )

    filename = file.filename or "Giao_trinh_moi.pdf"
    clean_name = re.sub(r"\.(pdf|txt|docx|md)$", "", filename, flags=re.IGNORECASE).replace("_", " ").strip()[:80] or "Giáo trình mới"

    chunks = []
    total_bytes = 0
    while True:
        chunk = await file.read(UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > MAX_UPLOAD_SIZE:
            await file.close()
            return JSONResponse(
                {"ok": False, "message": "⚠️ File tải lên vượt quá giới hạn 15MB! Vui lòng chọn file nhỏ hơn hoặc chia nhỏ giáo trình."},
                status_code=413,
            )
        chunks.append(chunk)

    content_bytes = b"".join(chunks)
    if total_bytes == 0:
        return JSONResponse({"ok": False, "message": "⚠️ File tải lên đang rỗng (0 byte)!"}, status_code=400)

    try:
        extract_meta = await asyncio.to_thread(study_service.extract_document, filename, content_bytes)
    except ValueError as err:
        return JSONResponse({"ok": False, "message": f"⚠️ {str(err)}"}, status_code=400)

    text_only = re.sub(r"\[Trang \d+\]|\s+", "", extract_meta["full_text"] or "")
    if len(text_only) < 20:
        return JSONResponse(
            {
                "ok": False,
                "message": "⚠️ Không đọc được chữ trong tài liệu! File PDF này có thể là bản chụp ảnh (scan) không có lớp văn bản (text layer). Vui lòng dùng file PDF có thể bôi đen chữ hoặc file DOCX/TXT.",
            },
            status_code=400,
        )

    try:
        ai_result = await asyncio.to_thread(
            study_service.analyze_document, clean_name, extract_meta["full_text"], extract_meta["total_pages"]
        )
    except ValueError as err:
        return JSONResponse({"ok": False, "message": f"⚠️ {str(err)}"}, status_code=422)

    new_realm = await asyncio.to_thread(study_service.save_uploaded_realm, acc_id, clean_name, extract_meta, ai_result)

    trunc_note = ""
    if extract_meta["was_truncated"]:
        trunc_note = f" (Tài liệu dài: AI đã phân tích {extract_meta['analyzed_pages']}/{extract_meta['total_pages']} trang · {extract_meta['analyzed_chars']:,} ký tự đầu)."

    warn_note = f" [{new_realm['ai_warning']}]" if new_realm.get("ai_warning") else ""
    return JSONResponse({
        "ok": True,
        "realm": new_realm,
        "ai_source": new_realm["ai_source"],
        "ai_warning": new_realm.get("ai_warning", ""),
        "was_truncated": extract_meta["was_truncated"],
        "quiz_count": len(new_realm["quiz_bank"]),
        "fc_count": len(new_realm["flashcards"]),
        "message": f"✨ Đã đọc '{clean_name}': Tạo {len(new_realm['nodes'])} chương, {len(new_realm['quiz_bank'])} Quiz, {len(new_realm['flashcards'])} Flashcard (+120 XP · +80 🪙)!{trunc_note}{warn_note}",
    })


@app.post("/api/ai/regenerate-realm")
async def api_ai_regenerate_realm(request: Request, payload: RegenerateRealmRequest):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    client_ip = request.client.host if request.client else "local"
    if not ai_rate_limiter.check(f"ai:{acc_id}:{client_ip}"):
        return JSONResponse({"ok": False, "message": "⏳ Quá nhiều yêu cầu AI (tối đa 15 lần/phút). Vui lòng đợi ít giây!"}, status_code=429)

    try:
        realm = await asyncio.to_thread(study_service.regenerate_realm, acc_id, payload.realm_id, payload.topic.strip())
    except ValueError as err:
        return JSONResponse({"ok": False, "message": f"⚠️ {str(err)}"}, status_code=422)

    warn = f" ({realm['ai_warning']})" if realm.get("ai_warning") else ""
    return JSONResponse({
        "ok": True,
        "message": f"🤖 {realm['ai_source']}: Đã cập nhật Tóm tắt, {len(realm['quiz_bank'])} Quiz & {len(realm['flashcards'])} Flashcard mới!{warn}",
        "realm": realm,
    })


@app.post("/api/gauss/ask")
async def api_gauss_ask(request: Request, payload: GaussAskRequest):
    acc_id = await asyncio.to_thread(get_active_acc_id, request)
    client_ip = request.client.host if request.client else "local"
    if not ai_rate_limiter.check(f"ai:{acc_id}:{client_ip}"):
        return JSONResponse({"ok": False, "message": "⏳ Bạn hỏi Gauss quá nhanh (tối đa 15 lần/phút). Đợi ít giây nhé!"}, status_code=429)

    reply, updated_user = await asyncio.to_thread(study_service.ask_gauss, acc_id, payload.question.strip(), payload.realm_id)
    return JSONResponse({"ok": True, "reply": reply, "user": updated_user})


# ==================== ANTI-CHEAT GAMEPLAY APIs ====================

@app.post("/api/gold/earn")
def api_gold_earn(request: Request, payload: GoldEarnRequest):
    status, data = gameplay_service.earn_gold(get_active_acc_id(request), payload.problem_id, payload.selected_index)
    return JSONResponse(data, status_code=status)


@app.post("/api/quiz/answer")
def api_quiz_answer(request: Request, payload: QuizAnswerRequest):
    status, data = gameplay_service.answer_quiz(get_active_acc_id(request), payload.question_id, payload.selected_index, payload.realm_id)
    return JSONResponse(data, status_code=status)


@app.post("/api/boss/action")
def api_boss_action(request: Request, payload: BossActionRequest):
    status, data = gameplay_service.boss_action(
        get_active_acc_id(request),
        action=payload.action,
        boss_id=payload.boss_id,
        realm_id=payload.realm_id,
        question_id=payload.question_id,
        selected_index=payload.selected_index,
        pairs=payload.pairs,
    )
    return JSONResponse(data, status_code=status)


@app.post("/api/arena/duel")
def api_arena_duel(request: Request, payload: ArenaDuelRequest):
    status, data = gameplay_service.arena_duel(get_active_acc_id(request), payload.opponent_id, payload.match_id, payload.answers)
    return JSONResponse(data, status_code=status)


@app.post("/api/raid/attack")
def api_raid_attack(request: Request, payload: RaidAttackRequest):
    status, data = gameplay_service.raid_attack(get_active_acc_id(request), payload.question_id, payload.selected_index, payload.teammate_assist)
    return JSONResponse(data, status_code=status)


@app.post("/api/raid/reset")
def api_raid_reset(request: Request):
    status, data = gameplay_service.raid_reset(get_active_acc_id(request))
    return JSONResponse(data, status_code=status)


@app.post("/api/shop/buy")
def api_shop_buy(request: Request, payload: ShopBuyRequest):
    status, data = gameplay_service.shop_buy(get_active_acc_id(request), payload.item)
    return JSONResponse(data, status_code=status)


@app.post("/api/flashcard/review")
def api_flashcard_review(request: Request, payload: FlashcardReviewRequest):
    status, data = gameplay_service.review_flashcard(get_active_acc_id(request), payload.flashcard_id, payload.rating)
    return JSONResponse(data, status_code=status)


@app.post("/api/quests/claim")
def api_quest_claim(request: Request, payload: QuestClaimRequest):
    status, data = gameplay_service.claim_quest(get_active_acc_id(request), payload.id)
    return JSONResponse(data, status_code=status)


@app.post("/api/quests/reset")
def api_quests_reset(request: Request):
    status, data = gameplay_service.reset_quests(get_active_acc_id(request))
    return JSONResponse(data, status_code=status)


@app.post("/api/weekly/claim")
def api_weekly_claim(request: Request):
    status, data = gameplay_service.claim_weekly_chest(get_active_acc_id(request))
    return JSONResponse(data, status_code=status)


@app.post("/api/map/unlock")
def api_map_unlock(request: Request, payload: MapUnlockRequest):
    status, data = gameplay_service.unlock_map_node(get_active_acc_id(request), payload.realm_id, payload.node_num)
    return JSONResponse(data, status_code=status)


@app.post("/api/freeze/use")
def api_use_freeze(request: Request):
    status, data = gameplay_service.use_freeze(get_active_acc_id(request))
    return JSONResponse(data, status_code=status)


@app.post("/api/settings/theme")
def api_settings_theme(request: Request, payload: ThemeRequest):
    acc_id = get_active_acc_id(request)
    with default_repo.atomic_transaction() as (conn, cur):
        cur.execute("UPDATE accounts SET theme_id = ? WHERE id = ?", (payload.theme, acc_id))
    return JSONResponse({"ok": True, "theme": payload.theme, "message": "🎨 Đã đổi giao diện chủ đề!"})


@app.post("/api/settings/reset")
def api_settings_reset(request: Request):
    acc_id = get_active_acc_id(request)
    user = default_repo.get_user_summary(acc_id)
    if not user or not user.get("is_admin"):
        return JSONResponse(
            {"ok": False, "message": "🔒 Chỉ tài khoản Quản trị viên đã đăng nhập mới có quyền Reset Database!"},
            status_code=403,
        )
    init_db(True)
    return JSONResponse({"ok": True, "message": "✅ Đã khôi phục Database gốc thành công!"})


if __name__ == "__main__":
    debug_reload = os.environ.get("DEBUG", "0") == "1"
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=debug_reload)
