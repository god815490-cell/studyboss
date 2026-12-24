"""Router Native W3C Web Push (VAPID) — 100% tích hợp sẵn, không cần app thứ 3."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from dependencies import auth_rate_limiter, get_active_acc_id, get_repo
from schemas.requests import PushSubscribeRequest, PushTestRequest, PushUnsubscribeRequest
from services.push_service import (
    count_account_subscriptions,
    ensure_vapid_keys,
    remove_subscription,
    save_subscription,
    send_push_to_account,
)

router = APIRouter(tags=["push"])


@router.get("/api/push/vapid-public-key")
def api_push_vapid_key(request: Request):
    acc_id = get_active_acc_id(request)
    repo = get_repo()
    vapid = ensure_vapid_keys(repo)
    cnt = count_account_subscriptions(repo, acc_id)
    return JSONResponse({
        "ok": True,
        "public_key": vapid["public_b64"],
        "subscribed_count": cnt,
        "account_id": acc_id,
    })


@router.post("/api/push/subscribe")
def api_push_subscribe(request: Request, payload: PushSubscribeRequest):
    device_label = str(payload.device_label or request.headers.get("user-agent", "")[:60])
    acc_id = get_active_acc_id(request)
    repo = get_repo()
    ok, msg = save_subscription(repo, acc_id, payload.subscription, device_label=device_label)
    cnt = count_account_subscriptions(repo, acc_id)
    return JSONResponse({"ok": ok, "message": msg, "subscribed_count": cnt}, status_code=200 if ok else 400)


@router.post("/api/push/unsubscribe")
def api_push_unsubscribe(request: Request, payload: PushUnsubscribeRequest):
    acc_id = get_active_acc_id(request)
    repo = get_repo()
    remove_subscription(repo, payload.endpoint.strip(), acc_id=acc_id)
    cnt = count_account_subscriptions(repo, acc_id)
    return JSONResponse({"ok": True, "subscribed_count": cnt, "message": "🔕 Đã hủy nhận Web Push trên thiết bị này."})


@router.post("/api/push/send-test")
def api_push_send_test(request: Request, payload: PushTestRequest):
    acc_id = get_active_acc_id(request)
    client_ip = request.client.host if request.client else "local"
    if not auth_rate_limiter.check(f"push_test:{acc_id}:{client_ip}"):
        return JSONResponse({"ok": False, "message": "⏳ Gửi thử thông báo quá nhanh — vui lòng đợi 1 phút!"}, status_code=429)
    kind = payload.kind
    repo = get_repo()
    user = repo.get_user_summary(acc_id)
    acc_name = user.get("name") or "Học viên"
    streak = int(user.get("streak") or 0)

    if kind == "streak":
        title = f"🔥 StudyBoss · {acc_name}"
        msg_body = f"Chuỗi {streak} ngày đang cháy rực! Vào làm nhanh 3 câu Quiz giữ lửa nhé!"
    elif kind == "boss":
        title = f"🐉 StudyBoss · {acc_name}"
        msg_body = "Thần Long Rayquaza đang chờ bạn tại Đấu Trường! Đạt Combo 3 để kích hoạt Mega Shiny!"
    else:
        title = f"⏰ StudyBoss Nhắc Học · {acc_name}"
        msg_body = f"Đến giờ ôn bài theo Lịch Học PokéNav rồi {acc_name} ơi! Mở game học ngay nhé!"

    res = send_push_to_account(
        repo,
        acc_id,
        title=title,
        body=msg_body,
        url="/",
        tag=f"studyboss-{acc_id}-{kind}",
    )
    return JSONResponse(res, status_code=200 if res.get("ok") else 400)
