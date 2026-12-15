"""Native W3C Web Push Service (VAPID + pywebpush + SQLite account-scoped subscriptions)."""

import base64
import datetime
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Tuple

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


def ensure_vapid_keys() -> Dict[str, str]:
    """Load from env vars or file, or generate a persistent EC P-256 VAPID keypair."""
    env_priv = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
    env_pub = os.environ.get("VAPID_PUBLIC_KEY", "").strip()
    if env_priv and env_pub:
        return {
            "private_pem": env_priv.replace("\\n", "\n"),
            "public_b64": env_pub,
            "subject": os.environ.get("VAPID_SUBJECT", "mailto:studyboss@localhost").strip() or "mailto:studyboss@localhost",
        }

    if VAPID_FILE.exists():
        try:
            data = json.loads(VAPID_FILE.read_text(encoding="utf-8"))
            if data.get("private_pem") and data.get("public_b64"):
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
    VAPID_FILE.parent.mkdir(parents=True, exist_ok=True)
    VAPID_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def ensure_push_table(repo) -> None:
    with repo.atomic_transaction() as (conn, cur):
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS push_subscriptions (
                endpoint TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                subscription_json TEXT NOT NULL,
                device_label TEXT DEFAULT '',
                updated_at TEXT NOT NULL
            )
            """
        )


def save_subscription(repo, acc_id: str, sub: Dict[str, Any], device_label: str = "") -> Tuple[bool, str]:
    endpoint = str(sub.get("endpoint") or "").strip()
    keys = sub.get("keys") or {}
    if not endpoint or not keys.get("p256dh") or not keys.get("auth"):
        return False, "Thiếu thông tin Push Subscription hợp lệ từ trình duyệt!"
    ensure_push_table(repo)
    now = datetime.datetime.now().isoformat()
    with repo.atomic_transaction() as (conn, cur):
        # endpoint is PRIMARY KEY -> automatically reassigns device if user switched account!
        cur.execute(
            """
            INSERT INTO push_subscriptions (endpoint, account_id, subscription_json, device_label, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(endpoint) DO UPDATE SET
                account_id = excluded.account_id,
                subscription_json = excluded.subscription_json,
                device_label = excluded.device_label,
                updated_at = excluded.updated_at
            """,
            (endpoint, acc_id, json.dumps(sub, ensure_ascii=False), device_label[:80], now),
        )
    return True, "✅ Đã đăng ký thiết bị nhận Web Push thành công!"


def remove_subscription(repo, endpoint: str) -> None:
    if not endpoint:
        return
    ensure_push_table(repo)
    with repo.atomic_transaction() as (conn, cur):
        cur.execute("DELETE FROM push_subscriptions WHERE endpoint = ?", (endpoint,))


def count_account_subscriptions(repo, acc_id: str) -> int:
    ensure_push_table(repo)
    conn = repo.get_conn()
    try:
        row = conn.cursor().execute(
            "SELECT COUNT(*) AS c FROM push_subscriptions WHERE account_id = ?",
            (acc_id,),
        ).fetchone()
        return int(row["c"]) if row else 0
    finally:
        repo._close_conn(conn)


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

    ensure_push_table(repo)
    vapid = ensure_vapid_keys()
    conn = repo.get_conn()
    try:
        rows = conn.cursor().execute(
            "SELECT endpoint, subscription_json FROM push_subscriptions WHERE account_id = ?",
            (acc_id,),
        ).fetchall()
    finally:
        repo._close_conn(conn)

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
            last_err = str(exc)
            logger.warning("WebPush failed for %s: %s", ep[:40], exc)
        except Exception as exc:
            last_err = str(exc)
            logger.warning("WebPush unexpected error: %s", exc)

    for ep in stale_endpoints:
        remove_subscription(repo, ep)

    return {
        "ok": sent > 0,
        "sent": sent,
        "total": len(rows),
        "cleaned": len(stale_endpoints),
        "message": (
            f"🔔 Đã gửi thông báo Web Push tới {sent}/{len(rows)} thiết bị của bạn!"
            if sent > 0
            else f"⚠️ Không thể gửi tới thiết bị ({last_err[:120]})."
        ),
    }
