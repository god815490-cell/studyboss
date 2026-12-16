"""Router xác thực, tài khoản, onboarding & cài đặt (0 raw SQL)."""

import os
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from dependencies import (
    ACCOUNT_COOKIE_NAME,
    GUEST_COOKIE_NAME,
    auth_rate_limiter,
    get_active_acc_id,
    get_auth_service,
    get_ephemeral_guest_id,
    set_signed_session_cookie,
)
from schemas.requests import (
    AccountCreateRequest,
    AccountSwitchRequest,
    LoginRequest,
    OnboardingRequest,
    ThemeRequest,
)

router = APIRouter(tags=["auth"])


@router.post("/api/login")
def api_login(request: Request, payload: LoginRequest):
    client_ip = request.client.host if request.client else "local"
    if not auth_rate_limiter.check(f"login:{client_ip}"):
        return JSONResponse(
            {"ok": False, "message": "⏳ Bạn thử đăng nhập quá nhiều lần. Vui lòng đợi 1 phút rồi thử lại!"},
            status_code=429,
        )
    status, data, acc_id = get_auth_service().login(payload.email, payload.password)
    resp = JSONResponse(data, status_code=status)
    if acc_id:
        old_guest = get_ephemeral_guest_id(request)
        if old_guest:
            get_auth_service().repo.cleanup_ephemeral_guests(old_guest)
        set_signed_session_cookie(resp, acc_id)
    return resp


@router.post("/api/logout")
def api_logout(request: Request):
    old_guest = get_ephemeral_guest_id(request)
    if old_guest:
        get_auth_service().repo.cleanup_ephemeral_guests(old_guest)
    resp = JSONResponse({"ok": True, "message": "👋 Đã đăng xuất an toàn! Chuyển về chế độ Học viên Trải nghiệm.", "redirect": "/login"})
    resp.delete_cookie(key=ACCOUNT_COOKIE_NAME)
    resp.delete_cookie(key=GUEST_COOKIE_NAME)
    return resp


@router.post("/api/account/switch")
def api_account_switch(request: Request, payload: AccountSwitchRequest):
    dev_mode = os.environ.get("DEV_MODE", "0") == "1"
    status, data, acc_id = get_auth_service().switch_account(payload.account_id, dev_mode=dev_mode)
    resp = JSONResponse(data, status_code=status)
    if acc_id:
        old_guest = get_ephemeral_guest_id(request)
        if old_guest:
            get_auth_service().repo.cleanup_ephemeral_guests(old_guest)
        set_signed_session_cookie(resp, acc_id)
    return resp


@router.post("/api/account/create")
def api_account_create(request: Request, payload: AccountCreateRequest):
    client_ip = request.client.host if request.client else "local"
    if not auth_rate_limiter.check(f"signup:{client_ip}"):
        return JSONResponse(
            {"ok": False, "message": "⏳ Quá nhiều yêu cầu tạo tài khoản từ địa chỉ này. Vui lòng thử lại sau 1 phút!"},
            status_code=429,
        )
    status, data, acc_id = get_auth_service().create_account(
        full_name=payload.full_name,
        email=payload.email or "",
        password=payload.password,
        rpg_class=payload.rpg_class,
    )
    resp = JSONResponse(data, status_code=status)
    if acc_id:
        old_guest = get_ephemeral_guest_id(request)
        if old_guest:
            get_auth_service().repo.cleanup_ephemeral_guests(old_guest)
        set_signed_session_cookie(resp, acc_id)
    return resp


@router.post("/api/onboarding")
def api_onboarding(request: Request, payload: OnboardingRequest):
    acc_id = get_active_acc_id(request)
    status, data = get_auth_service().save_onboarding(
        acc_id, payload.goal, payload.daily_minutes, payload.reminder_time, payload.rpg_class
    )
    return JSONResponse(data, status_code=status)


@router.post("/api/settings/theme")
def api_settings_theme(request: Request, payload: ThemeRequest):
    acc_id = get_active_acc_id(request)
    status, data = get_auth_service().update_theme(acc_id, payload.theme)
    return JSONResponse(data, status_code=status)


@router.get("/api/health")
def api_health():
    info = get_auth_service().repo.ping_db()
    return JSONResponse(info, status_code=200 if info.get("ok") else 503)


@router.post("/api/settings/reset")
def api_settings_reset(request: Request):
    acc_id = get_active_acc_id(request)
    status, data = get_auth_service().reset_database(acc_id)
    return JSONResponse(data, status_code=status)
