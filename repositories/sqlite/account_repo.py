"""SQLite persistence cho tài khoản (Auth, Onboarding, Theme) và lịch học (Calendar CRUD)."""

import json
import re
import uuid
from typing import Optional, Tuple

from core.progression import calculate_level_progress, total_xp_from_level
from repositories.sqlite.analytics import log_activity, reward_account_sql
from repositories.sqlite.seed_data import seed_account_world


def get_account_auth_by_email_sql(repo, email: str) -> Optional[dict]:
    conn = repo.get_conn()
    try:
        row = conn.execute(
            "SELECT id, full_name, password_hash FROM accounts WHERE LOWER(email) = ?",
            (email.strip().lower(),),
        ).fetchone()
        return dict(row) if row else None
    finally:
        repo._close_conn(conn)


def create_account_tx(
    repo, full_name: str, email: str, password_hash: str, rpg_class: str
) -> Tuple[int, dict, Optional[str]]:
    full_name = (full_name or "").strip()
    if not full_name:
        return 422, {"ok": False, "message": "Họ tên không được để trống."}, None
    short_name = full_name.split()[-1]
    base_id = re.sub(r"[^a-z0-9]+", "", full_name.lower())[:12] or "knight"
    if base_id == "guest" or base_id.startswith("guest"):
        base_id = "hocvien"

    with repo.atomic_transaction() as (conn, cur):
        acc_id = base_id
        suffix = 1
        while cur.execute("SELECT 1 FROM accounts WHERE id = ?", (acc_id,)).fetchone():
            suffix += 1
            acc_id = f"{base_id}_{suffix}"

        clean_email = (email or "").strip().lower() or f"{acc_id}@studyboss.vn"
        if cur.execute("SELECT 1 FROM accounts WHERE LOWER(email) = ?", (clean_email,)).fetchone():
            return 409, {"ok": False, "message": "Email này đã được đăng ký!"}, None

        default_inv = json.dumps({
            "owned": {"heal": 3, "fifty": 4, "skip": 2, "freeze": 1, "av_knight": 1, "th_night": 1, "fr_gold": 1},
            "equipped": {"avatar": "av_knight", "theme": "th_night", "frame": "fr_gold"},
        })
        prog = calculate_level_progress(total_xp_from_level(10, 500))
        cur.execute(
            """
            INSERT INTO accounts (
                id, name, full_name, title, email, password_hash, is_admin, avatar_icon,
                theme_id, frame_id, level, xp, xp_next, total_xp, streak, gold, freeze_count,
                hearts, max_hearts, goal, daily_minutes, reminder_time, rpg_class,
                last_claimed_week, raid_damage, last_quest_reset_date, active_mine_id,
                inventory_json, last_active_date, last_freeze_date
            ) VALUES (?,?,?,?,?,?,0,?,'night','frame_gold',?,?,?,?,1,1500,1,5,5,'high_score',15,'20:30',?,'',5000,'',0,?,'','')
            """,
            (
                acc_id, short_name, full_name, f"Tân Binh {rpg_class}",
                clean_email, password_hash, short_name[0].upper(),
                prog["level"], prog["current_level_xp"], prog["xp_next"], prog["total_xp"],
                rpg_class, default_inv,
            ),
        )
        if hasattr(conn, "begin_batch"):
            conn.begin_batch()
        _ok = False
        try:
            seed_account_world(cur, acc_id, short_name, is_starter_hero=False)
            _ok = True
        finally:
            if hasattr(conn, "end_batch"):
                (conn.end_batch if _ok else getattr(conn, "abort_batch", conn.end_batch))()

    return 200, {
        "ok": True,
        "message": f"🎉 Đã tạo tài khoản '{full_name}' (Email: {clean_email} · Cấp 10 · 1.500 🪙)!",
        "account_id": acc_id,
    }, acc_id


def create_ephemeral_guest_tx(repo) -> str:
    """Tạo phiên Khách tạm thời (id dạng guest_<hex>) tách biệt hoàn toàn, sẽ bị xóa khi đóng trình duyệt / tắt server."""
    guest_id = f"guest_{uuid.uuid4().hex[:10]}"
    default_inv = json.dumps({
        "owned": {"heal": 3, "fifty": 4, "skip": 2, "freeze": 1, "av_knight": 1, "th_night": 1, "th_sunset": 1, "fr_gold": 1},
        "equipped": {"avatar": "av_knight", "theme": "th_night", "frame": "fr_gold"},
    })
    prog = calculate_level_progress(total_xp_from_level(5, 450))
    with repo.atomic_transaction() as (conn, cur):
        cur.execute(
            """
            INSERT INTO accounts (
                id, name, full_name, title, email, password_hash, is_admin, avatar_icon,
                theme_id, frame_id, level, xp, xp_next, total_xp, streak, gold, freeze_count,
                hearts, max_hearts, goal, daily_minutes, reminder_time, rpg_class,
                last_claimed_week, raid_damage, last_quest_reset_date, active_mine_id,
                inventory_json, last_active_date, last_freeze_date
            ) VALUES (?,?,?,?,?,?,0,'🎓','night','frame_gold',?,?,?,?,3,950,1,5,5,'high_score',15,'20:30','Chiến binh','',3200,'',0,?,'','')
            """,
            (
                guest_id,
                "Học viên",
                "Học viên Trải nghiệm (Phiên tạm)",
                "Tân Binh Học Thuật",
                f"{guest_id}@ephemeral.studyboss.local",
                "!",
                prog["level"],
                prog["current_level_xp"],
                prog["xp_next"],
                prog["total_xp"],
                default_inv,
            ),
        )
        if hasattr(conn, "begin_batch"):
            conn.begin_batch()
        _ok = False
        try:
            seed_account_world(cur, guest_id, "Học viên", is_starter_hero=True)
            _ok = True
        finally:
            if hasattr(conn, "end_batch"):
                (conn.end_batch if _ok else getattr(conn, "abort_batch", conn.end_batch))()
    return guest_id


def cleanup_ephemeral_guests_tx(repo, guest_id: Optional[str] = None) -> int:
    """Xóa sạch phiên Khách tạm thời (ON DELETE CASCADE toàn bộ PDF/quiz/chat tạm) khỏi SQLite."""
    if guest_id is None and getattr(repo, "_is_turso", False):
        return 0
    with repo.atomic_transaction() as (conn, cur):
        if guest_id:
            if not str(guest_id).startswith("guest_"):
                return 0
            cur.execute("DELETE FROM accounts WHERE id = ?", (guest_id,))
            return int(cur.rowcount or 0)
        cur.execute("DELETE FROM accounts WHERE id LIKE 'guest_%'")
        return int(cur.rowcount or 0)


def update_onboarding_tx(
    repo, acc_id: str, goal: str, daily_minutes: int, reminder_time: str, rpg_class: str
) -> dict:
    with repo.atomic_transaction() as (conn, cur):
        cur.execute(
            "UPDATE accounts SET goal = ?, daily_minutes = ?, reminder_time = ?, rpg_class = ? WHERE id = ?",
            (goal, daily_minutes, reminder_time, rpg_class, acc_id),
        )
    return repo.get_user_summary(acc_id)


def update_theme_tx(repo, acc_id: str, theme: str) -> Tuple[int, dict]:
    with repo.atomic_transaction() as (conn, cur):
        shop_row = cur.execute(
            "SELECT id, name, price FROM shop_catalog WHERE category = 'theme' AND meta_value = ? AND price > 0",
            (theme,),
        ).fetchone()
        if shop_row:
            acc_row = cur.execute(
                "SELECT inventory_json FROM accounts WHERE id = ?",
                (acc_id,),
            ).fetchone()
            inv = json.loads((acc_row["inventory_json"] if acc_row else None) or "{}")
            owned = inv.get("owned") or {}
            if not owned.get(shop_row["id"]):
                return 403, {
                    "ok": False,
                    "message": f"🔒 Bạn chưa sở hữu chủ đề '{shop_row['name']}' (cần mở khóa tại Cửa hàng).",
                }
        cur.execute("UPDATE accounts SET theme_id = ? WHERE id = ?", (theme, acc_id))
    return 200, {"ok": True, "theme": theme, "message": "🎨 Đã đổi giao diện chủ đề!"}


def calendar_add_tx(
    repo, acc_id: str, day_index: int, time_str: str, title: str, sub: str, ev_type: str
) -> Tuple[int, dict]:
    ev_id = f"ev_{uuid.uuid4().hex[:8]}"
    with repo.atomic_transaction() as (conn, cur):
        cur.execute(
            """
            INSERT INTO schedule_events (account_id, id, day_index, time_str, title, sub, ev_type, done, rewarded)
            VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0)
            """,
            (acc_id, ev_id, day_index, time_str.strip(), title.strip(), sub.strip(), ev_type),
        )
    sched = repo.get_schedule_only(acc_id)["schedule"]
    day_label = sched[day_index]["day"]
    return 200, {
        "ok": True,
        "message": f"📅 Đã thêm '{time_str} {title}' vào {day_label}!",
        "schedule": sched,
        "user": repo.get_user_summary(acc_id),
    }


def calendar_toggle_tx(repo, acc_id: str, event_id: str) -> Tuple[int, dict]:
    with repo.atomic_transaction() as (conn, cur):
        row = cur.execute(
            "SELECT * FROM schedule_events WHERE account_id = ? AND id = ?",
            (acc_id, event_id),
        ).fetchone()
        if not row:
            return 404, {"ok": False, "message": "Không tìm thấy sự kiện lịch học!"}

        new_done = 0 if row["done"] else 1
        already_rewarded = bool(row["rewarded"])

        if new_done == 1 and not already_rewarded:
            cur.execute("UPDATE schedule_events SET done = 1, rewarded = 1 WHERE account_id = ? AND id = ?", (acc_id, event_id))
            reward_account_sql(cur, acc_id, xp_add=25, gold_add=20)
            log_activity(cur, acc_id, "calendar", xp_earned=25, gold_earned=20, meta_text=row["title"])
            msg = f"✓ Đã hoàn thành '{row['title']}'! Thưởng +25 XP & +20 🪙 (1 lần/mục)!"
        elif new_done == 1 and already_rewarded:
            cur.execute("UPDATE schedule_events SET done = 1 WHERE account_id = ? AND id = ?", (acc_id, event_id))
            msg = f"✓ Đã đánh dấu lại '{row['title']}' (mục này đã nhận thưởng trước đó)."
        else:
            cur.execute("UPDATE schedule_events SET done = 0 WHERE account_id = ? AND id = ?", (acc_id, event_id))
            msg = f"Đã chuyển '{row['title']}' về trạng thái chưa xong."

    return 200, {
        "ok": True,
        "message": msg,
        "schedule": repo.get_schedule_only(acc_id)["schedule"],
        "user": repo.get_user_summary(acc_id),
    }


def calendar_delete_tx(repo, acc_id: str, event_id: str) -> Tuple[int, dict]:
    with repo.atomic_transaction() as (conn, cur):
        cur.execute("DELETE FROM schedule_events WHERE account_id = ? AND id = ?", (acc_id, event_id))
    return 200, {
        "ok": True,
        "message": "🗑️ Đã xóa mục lịch học!",
        "schedule": repo.get_schedule_only(acc_id)["schedule"],
        "user": repo.get_user_summary(acc_id),
    }
