"""Native W3C Web Push Service (VAPID + pywebpush + SQLite account-scoped subscriptions)."""

import base64
import datetime
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

logger = logging.getLogger("studyboss.push")

BASE_DIR = Path(__file__).resolve().parent.parent
_db_path_env = os.environ.get("STUDYBOSS_DB_PATH", "").strip()
if _db_path_env:
    VAPID_FILE = Path(_db_path_env).resolve().parent / "vapid_keys.json"
elif os.environ.get("VERCEL"):
    VAPID_FILE = Path("/tmp/vapid_keys.json")
else:
    VAPID_FILE = BASE_DIR / "vapid_keys.json"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def ensure_vapid_keys(repo=None) -> Dict[str, str]:
    """Load VAPID keys from env vars -> Cloud DB app_meta -> local file, or generate & persist to Cloud DB."""
    env_priv = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
    env_pub = os.environ.get("VAPID_PUBLIC_KEY", "").strip()
    if env_priv and env_pub:
        return {
            "private_pem": env_priv.replace("\\n", "\n"),
            "public_b64": env_pub,
            "subject": os.environ.get("VAPID_SUBJECT", "mailto:studyboss@localhost").strip() or "mailto:studyboss@localhost",
        }

    # Ưu tiên đọc từ app_meta trong DB (dùng chung vĩnh viễn trên Turso Cloud cho mọi container Vercel!)
    if repo is not None and hasattr(repo, "get_app_meta_value"):
        raw_db = repo.get_app_meta_value("vapid_keys_json")
        if raw_db:
            try:
                data = json.loads(raw_db)
                if data.get("private_pem") and data.get("public_b64"):
                    return data
            except Exception:
                pass

    if VAPID_FILE.exists():
        try:
            data = json.loads(VAPID_FILE.read_text(encoding="utf-8"))
            if data.get("private_pem") and data.get("public_b64"):
                if repo is not None and hasattr(repo, "set_app_meta_value"):
                    try:
                        repo.set_app_meta_value("vapid_keys_json", json.dumps(data))
                    except Exception:
                        pass
                return data
        except Exception:
            pass

    priv_key = ec.generate_private_key(ec.SECP256R1())
    private_pem = priv_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    pub_bytes = priv_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    public_b64 = _b64url(pub_bytes)
    payload = {
        "private_pem": private_pem,
        "public_b64": public_b64,
        "subject": "mailto:studyboss@localhost",
    }
    if repo is not None and hasattr(repo, "set_app_meta_value"):
        try:
            repo.set_app_meta_value("vapid_keys_json", json.dumps(payload))
        except Exception:
            pass
    try:
        VAPID_FILE.parent.mkdir(parents=True, exist_ok=True)
        VAPID_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except Exception:
        pass
    return payload


def ensure_push_table(repo) -> None:
    repo.ensure_push_table()


from urllib.parse import urlparse


_ALLOWED_PUSH_EXACT_HOSTS = {
    "fcm.googleapis.com",
    "android.googleapis.com",
    "updates.push.services.mozilla.com",
    "push.services.mozilla.com",
    "web.push.apple.com",
}
_ALLOWED_PUSH_SUFFIXES = (
    ".push.apple.com",
    ".notify.windows.com",
    ".push.services.mozilla.com",
    ".push.samsungosp.com",
)


def _is_allowed_push_endpoint(endpoint: str) -> bool:
    try:
        parsed = urlparse(endpoint)
        host = (parsed.hostname or "").strip().lower()
        if parsed.scheme != "https" or not host or len(endpoint) > 1000:
            return False
        if host in _ALLOWED_PUSH_EXACT_HOSTS:
            return True
        return any(host.endswith(suf) for suf in _ALLOWED_PUSH_SUFFIXES)
    except Exception:
        return False


def save_subscription(repo, acc_id: str, sub: Dict[str, Any], device_label: str = "") -> Tuple[bool, str]:
    endpoint = str(sub.get("endpoint") or "").strip()
    keys = sub.get("keys") or {}
    if not endpoint or not isinstance(keys, dict) or not keys.get("p256dh") or not keys.get("auth"):
        return False, "Thiếu thông tin Push Subscription hợp lệ từ trình duyệt!"
    if not _is_allowed_push_endpoint(endpoint):
        return False, "Endpoint Web Push không thuộc máy chủ thông báo HTTPS hợp lệ!"
    clean_sub = {"endpoint": endpoint, "keys": {"p256dh": str(keys["p256dh"]), "auth": str(keys["auth"])}}
    saved = repo.save_push_subscription(acc_id, endpoint, clean_sub, device_label)
    if saved is False:
        return False, "Thiết bị này đang gắn với tài khoản khác — hãy tắt thông báo ở tài khoản cũ trước."
    return True, "✅ Đã đăng ký thiết bị nhận Web Push thành công!"


def remove_subscription(repo, endpoint: str, acc_id: Optional[str] = None) -> None:
    if not endpoint:
        return
    repo.remove_push_subscription(endpoint, acc_id=acc_id)


def count_account_subscriptions(repo, acc_id: str) -> int:
    return repo.count_push_subscriptions(acc_id)


def send_push_to_account(
    repo,
    acc_id: str,
    title: str,
    body: str,
    url: str = "/",
    tag: str = "studyboss",
) -> Dict[str, Any]:
    """Send a real Native Web Push notification to all registered devices of acc_id."""
    from pywebpush import WebPushException, webpush

    vapid = ensure_vapid_keys(repo)
    rows = repo.list_push_subscriptions(acc_id)

    if not rows:
        return {
            "ok": False,
            "sent": 0,
            "total": 0,
            "message": "Chưa có thiết bị nào bật Web Push cho tài khoản này! Hãy mở StudyBoss trên điện thoại (đăng nhập cùng tài khoản) rồi bấm '🔔 Bật Web Push'.",
        }

    payload_str = json.dumps(
        {
            "title": title,
            "body": body,
            "icon": "/static/img/monsters/voltchu.png",
            "badge": "/static/img/monsters/voltchu.png",
            "tag": tag,
            "url": url,
        },
        ensure_ascii=False,
    )

    sent = 0
    stale_endpoints: List[str] = []
    last_err = ""

    for r in rows:
        ep = r["endpoint"]
        if not _is_allowed_push_endpoint(ep):
            stale_endpoints.append(ep)
            continue
        try:
            sub_info = json.loads(r["subscription_json"])
            webpush(
                subscription_info=sub_info,
                data=payload_str,
                vapid_private_key=vapid["private_pem"],
                vapid_claims={"sub": vapid["subject"]},
                ttl=300,
            )
            sent += 1
        except WebPushException as exc:
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
            if status_code in (404, 410):
                stale_endpoints.append(ep)
            last_err = f"HTTP {status_code}" if status_code else "Push service error"
            logger.warning("WebPush failed for %s: %s", ep[:40], exc)
        except Exception as exc:
            last_err = "Push delivery error"
            logger.warning("WebPush unexpected error: %s", exc)

    for ep in stale_endpoints:
        remove_subscription(repo, ep, acc_id=acc_id)

    return {
        "ok": sent > 0,
        "sent": sent,
        "total": len(rows),
        "cleaned": len(stale_endpoints),
        "message": (
            f"🔔 Đã gửi thông báo Web Push tới {sent}/{len(rows)} thiết bị của bạn!"
            if sent > 0
            else f"⚠️ Không thể gửi tới thiết bị ({last_err or 'thiết bị đã hủy quyền'})."
        ),
    }
