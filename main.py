"""StudyBoss 3.1 Entrypoint — App factory, Middlewares (Security Headers + CSRF Guard) & Router wiring."""

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from core.env_loader import load_dotenv_file

BASE_DIR = Path(__file__).resolve().parent
# Tự động nạp file `.env` ở thư mục gốc nếu tồn tại (dùng setdefault, không ghi đè biến môi trường test)
load_dotenv_file(BASE_DIR / ".env", override=False)

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import database
from core.ai_config import provider_log_line
from database import default_repo, init_db
from dependencies import (
    ACCOUNT_COOKIE_NAME,
    DEV_MODE,
    STATIC_DIR,
    ai_rate_limiter,
    auth_rate_limiter,
    gameplay_service,
    get_ai_status,
    prepare_ephemeral_guest_if_needed,
    set_ephemeral_guest_cookie,
    study_service,
    tutor_service,
)
from routers import auth as auth_router
from routers import calendar as calendar_router
from routers import gameplay as gameplay_router
from routers import pages as pages_router
from routers import push as push_router
from routers import study as study_router
from schemas.requests import FORBIDDEN_CHEAT_FIELDS

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("studyboss.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db(False)
    database.default_repo.cleanup_ephemeral_guests()
    logger.info("%s", provider_log_line(get_ai_status()))
    logger.info("StudyBoss 3.1 đã khởi động (DEV_MODE=%s).", DEV_MODE)
    try:
        yield
    finally:
        try:
            database.default_repo.cleanup_ephemeral_guests()
            database.default_repo.wal_checkpoint_truncate()
        except Exception as exc:
            logger.warning("Cleanup/WAL checkpoint khi tắt server thất bại: %s", exc)


app = FastAPI(title="StudyBoss 3.1 — Củng Cố Học Tập AI RPG", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Đảm bảo schema SQLite luôn được khởi tạo ngay cả trên môi trường Serverless (Vercel)
try:
    init_db(False)
except Exception as _boot_exc:
    logger.warning("Khởi tạo DB lúc import gặp cảnh báo: %s", _boot_exc)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    new_guest_id = prepare_ephemeral_guest_if_needed(request)
    response = await call_next(request)
    if new_guest_id:
        set_ephemeral_guest_cookie(response, new_guest_id)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
        "font-src 'self' data: https://cdn.jsdelivr.net https://fonts.gstatic.com; "
        "img-src 'self' data: blob:; "
        "connect-src 'self'; "
        "frame-ancestors 'none';"
    )
    return response


@app.middleware("http")
async def csrf_origin_guard(request: Request, call_next):
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        _norm = lambda h: (h or "").split(",")[0].strip().lower().removesuffix(":80").removesuffix(":443")
        allowed_hosts = {_norm(request.headers.get("host", "")), _norm(request.headers.get("x-forwarded-host", ""))} - {""}
        check_url = request.headers.get("origin") or request.headers.get("referer")
        if check_url and allowed_hosts:
            parsed_host = _norm(urlparse(check_url).netloc)
            if parsed_host and parsed_host not in allowed_hosts:
                return JSONResponse(
                    {"ok": False, "message": "Từ chối truy cập: Nguồn gốc yêu cầu (Origin/Referer) không hợp lệ (CSRF Guard)."},
                    status_code=403,
                )
        sec_fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
        if sec_fetch_site and sec_fetch_site not in ("same-origin", "same-site", "none"):
            return JSONResponse(
                {"ok": False, "message": "Từ chối truy cập: Cross-site request bị chặn bởi CSRF Fetch-Metadata Guard."},
                status_code=403,
            )
        if os.environ.get("STRICT_CSRF_HEADER", "0") == "1" and request.url.path.startswith("/api/"):
            if request.headers.get("x-requested-with") != "StudyBoss-UI":
                return JSONResponse(
                    {"ok": False, "message": "Từ chối truy cập: Thiếu header xác thực X-Requested-With (CSRF Guard)."},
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


app.include_router(pages_router.router)
app.include_router(auth_router.router)
app.include_router(study_router.router)
app.include_router(gameplay_router.router)
app.include_router(calendar_router.router)
app.include_router(push_router.router)


if __name__ == "__main__":
    print(provider_log_line(get_ai_status()), flush=True)
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("main:app", host=host, port=port, reload=os.environ.get("DEBUG", "0") == "1", proxy_headers=True, forwarded_allow_ips="*")
