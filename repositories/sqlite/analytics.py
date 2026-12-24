"""DTO builders, tính toán lịch học/thống kê và SQL domain helpers dùng chung trong transaction."""

import datetime
import json
import sqlite3
from typing import Any, Dict, List, Optional

from core.progression import calculate_level_progress, current_iso_week_key


def build_user_dto(raw_row: dict, rank: int) -> dict:
    user = dict(raw_row)
    user.pop("password_hash", None)
    user["rank"] = rank
    user.update(calculate_level_progress(user.get("total_xp", 0)))
    user["weekly_chest_claimed"] = user.get("last_claimed_week") == current_iso_week_key()
    user["is_guest"] = user["id"] == "guest" or str(user["id"]).startswith("guest_")

    inv_data = json.loads(user.get("inventory_json") or "{}")
    owned_map = inv_data.get("owned", {})
    user["inventory"] = {
        "heal": owned_map.get("heal", 0),
        "fifty": owned_map.get("fifty", 0),
        "skip": owned_map.get("skip", 0),
        "freeze": owned_map.get("freeze", 0),
        **owned_map,
    }
    user["theme"] = user["theme_id"]
    user["avatar"] = user["avatar_icon"]
    return user


def public_leaderboard_dto(acc: dict, rank: int) -> dict:
    prog = calculate_level_progress(acc.get("total_xp", 0))
    return {
        "id": acc["id"],
        "name": acc["name"],
        "full_name": acc["full_name"],
        "title": acc.get("title") or "",
        "avatar_icon": acc.get("avatar_icon") or "🎓",
        "frame_id": acc.get("frame_id") or "frame_gold",
        "level": prog["level"],
        "current_level_xp": prog["current_level_xp"],
        "xp_next": prog["xp_next"],
        "total_xp": prog["total_xp"],
        "streak": int(acc.get("streak") or 0),
        "gold": int(acc.get("gold") or 0),
        "raid_damage": int(acc.get("raid_damage") or 0),
        "daily_minutes": int(acc.get("daily_minutes") or 15),
        "rank": rank,
    }


def build_schedule_payload(cur: sqlite3.Cursor, acc_id: str) -> Dict[str, Any]:
    today = datetime.date.today()
    monday = today - datetime.timedelta(days=today.weekday())
    iso_week = today.isocalendar()[1]
    vn_weekdays = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
    day_labels = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]

    ev_rows = [
        dict(r)
        for r in cur.execute(
            "SELECT * FROM schedule_events WHERE account_id = ? ORDER BY day_index ASC, time_str ASC",
            (acc_id,),
        ).fetchall()
    ]
    events_by_day: Dict[int, List[dict]] = {i: [] for i in range(7)}
    for ev in ev_rows:
        di = int(ev["day_index"]) if 0 <= int(ev["day_index"]) <= 6 else today.weekday()
        events_by_day[di].append({
            "id": ev["id"],
            "time": ev["time_str"],
            "title": ev["title"],
            "sub": ev["sub"],
            "type": ev["ev_type"],
            "done": bool(ev["done"]),
            "rewarded": bool(ev["rewarded"]),
        })

    schedule = []
    for i in range(7):
        d = monday + datetime.timedelta(days=i)
        is_today = d == today
        schedule.append({
            "day": "HÔM NAY" if is_today else day_labels[i],
            "date": d.day,
            "iso_date": d.isoformat(),
            "is_today": is_today,
            "events": events_by_day[i],
        })
    return {
        "schedule": schedule,
        "calendar_meta": {
            "month_label": f"Tháng {today.month}, {today.year}",
            "today_full": f"{vn_weekdays[today.weekday()]}, {today.day} tháng {today.month}, {today.year}",
            "week_number": iso_week,
            "week_key": current_iso_week_key(),
        },
    }


def compute_dynamic_calendar_and_stats(cur: sqlite3.Cursor, acc_id: str, bosses: list) -> dict:
    today = datetime.date.today()
    monday = today - datetime.timedelta(days=today.weekday())
    day_labels = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]
    sched_payload = build_schedule_payload(cur, acc_id)

    week_start_str = monday.isoformat()
    agg_rows = cur.execute(
        """
        SELECT log_date,
               COALESCE(SUM(xp_earned), 0) AS sum_xp,
               COUNT(CASE WHEN is_correct IS NOT NULL THEN 1 END) AS cnt_answered,
               COUNT(CASE WHEN is_correct = 1 THEN 1 END) AS cnt_correct
        FROM activity_logs
        WHERE account_id = ? AND log_date >= ?
        GROUP BY log_date
        """,
        (acc_id, week_start_str),
    ).fetchall()

    xp_by_day = {i: 0 for i in range(7)}
    total_answered = 0
    total_correct = 0
    for r in agg_rows:
        try:
            d_obj = datetime.date.fromisoformat(r["log_date"])
            idx = (d_obj - monday).days
            if 0 <= idx <= 6:
                xp_by_day[idx] += int(r["sum_xp"] or 0)
        except Exception:
            pass
        total_answered += int(r["cnt_answered"] or 0)
        total_correct += int(r["cnt_correct"] or 0)

    max_day_xp = max(100, max(xp_by_day.values()))
    daily_xp_bars = []
    for i in range(7):
        d = monday + datetime.timedelta(days=i)
        xp_v = xp_by_day[i]
        daily_xp_bars.append({
            "label": "Hôm nay" if d == today else day_labels[i],
            "xp": xp_v,
            "height_pct": min(100, max(6, int((xp_v / max_day_xp) * 100))) if xp_v > 0 else 4,
            "is_today": d == today,
        })

    accuracy_pct = int((total_correct / total_answered) * 100) if total_answered > 0 else 0
    bosses_defeated = sum(1 for b in bosses if b.get("defeated"))

    recent_rows = cur.execute(
        """
        SELECT id, log_date, event_type, xp_earned, gold_earned, is_correct, meta_text
        FROM activity_logs
        WHERE account_id = ? AND event_type IN ('quiz', 'boss', 'boss_catch', 'flashcard')
        ORDER BY id DESC
        LIMIT 15
        """,
        (acc_id,),
    ).fetchall()
    recent_history = [
        {
            "id": int(r["id"]),
            "date": str(r["log_date"] or ""),
            "type": str(r["event_type"] or "quiz"),
            "xp": int(r["xp_earned"] or 0),
            "gold": int(r["gold_earned"] or 0),
            "is_correct": None if r["is_correct"] is None else bool(r["is_correct"]),
            "meta": str(r["meta_text"] or ""),
        }
        for r in recent_rows
    ]

    return {
        **sched_payload,
        "stats_summary": {
            "total_answered": total_answered,
            "total_correct": total_correct,
            "accuracy_pct": accuracy_pct,
            "bosses_defeated": bosses_defeated,
            "daily_xp_bars": daily_xp_bars,
            "weekly_xp_total": sum(xp_by_day.values()),
            "recent_history": recent_history,
        },
    }


def reward_account_sql(cur: sqlite3.Cursor, acc_id: str, xp_add: int = 0, gold_add: int = 0, raid_dmg_add: int = 0) -> None:
    row = cur.execute("SELECT total_xp, gold, raid_damage FROM accounts WHERE id = ?", (acc_id,)).fetchone()
    if not row:
        return
    new_total_xp = max(0, int(row["total_xp"]) + int(xp_add))
    prog = calculate_level_progress(new_total_xp)
    cur.execute(
        """
        UPDATE accounts
        SET level = ?, xp = ?, xp_next = ?, total_xp = ?, gold = ?, raid_damage = ?
        WHERE id = ?
        """,
        (
            prog["level"], prog["current_level_xp"], prog["xp_next"], prog["total_xp"],
            int(row["gold"]) + int(gold_add),
            int(row["raid_damage"]) + int(raid_dmg_add),
            acc_id,
        ),
    )


def update_streak_on_activity(cur: sqlite3.Cursor, acc_id: str, today: Optional[datetime.date] = None) -> None:
    """Cập nhật chuỗi ngày học thực tế trong cùng transaction khi hoàn thành hoạt động đầu tiên trong ngày."""
    today_obj = today or datetime.date.today()
    today_str = today_obj.isoformat()
    yesterday_str = (today_obj - datetime.timedelta(days=1)).isoformat()
    two_days_ago_str = (today_obj - datetime.timedelta(days=2)).isoformat()

    row = cur.execute(
        "SELECT streak, freeze_count, last_active_date, last_freeze_date FROM accounts WHERE id = ?",
        (acc_id,),
    ).fetchone()
    if not row:
        return

    cur_streak = int(row["streak"] or 0)
    freeze_cnt = int(row["freeze_count"] or 0)
    last_active = (row["last_active_date"] or "").strip()
    last_freeze = (row["last_freeze_date"] or "").strip()

    if last_active == today_str:
        return

    used_freeze = False
    if last_active == yesterday_str or last_freeze == yesterday_str:
        new_streak = max(1, cur_streak + 1)
    elif last_active == two_days_ago_str and freeze_cnt > 0 and cur_streak > 0:
        new_streak = max(1, cur_streak + 1)
        used_freeze = True
    elif not last_active:
        had_yesterday = cur.execute(
            "SELECT 1 FROM activity_logs WHERE account_id = ? AND log_date = ? LIMIT 1",
            (acc_id, yesterday_str),
        ).fetchone()
        new_streak = max(1, cur_streak + 1) if had_yesterday else max(1, cur_streak)
    else:
        new_streak = 1

    if used_freeze:
        cur.execute(
            "UPDATE accounts SET streak = ?, freeze_count = ?, last_active_date = ?, last_freeze_date = ? WHERE id = ?",
            (new_streak, max(0, freeze_cnt - 1), today_str, yesterday_str, acc_id),
        )
    else:
        cur.execute(
            "UPDATE accounts SET streak = ?, last_active_date = ? WHERE id = ?",
            (new_streak, today_str, acc_id),
        )


def log_activity(
    cur: sqlite3.Cursor,
    acc_id: str,
    event_type: str,
    xp_earned: int = 0,
    gold_earned: int = 0,
    is_correct: Optional[int] = None,
    meta_text: str = "",
) -> None:
    today_obj = datetime.date.today()
    today_str = today_obj.isoformat()
    update_streak_on_activity(cur, acc_id, today_obj)
    cur.execute(
        """
        INSERT INTO activity_logs (account_id, log_date, event_type, xp_earned, gold_earned, is_correct, meta_text)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (acc_id, today_str, event_type, int(xp_earned), int(gold_earned), is_correct, meta_text),
    )
    cur.execute(
        """
        DELETE FROM activity_logs
        WHERE account_id = ? AND id NOT IN (
            SELECT id FROM activity_logs WHERE account_id = ? ORDER BY id DESC LIMIT 250
        )
        """,
        (acc_id, acc_id),
    )


def verify_question_sql(
    cur: sqlite3.Cursor, acc_id: str, question_id: int, selected_index: int, realm_id: str = ""
) -> Optional[dict]:
    if realm_id:
        row = cur.execute(
            "SELECT * FROM questions WHERE account_id = ? AND realm_id = ? AND id = ?",
            (acc_id, realm_id, question_id),
        ).fetchone()
    else:
        row = cur.execute(
            "SELECT * FROM questions WHERE account_id = ? AND id = ?",
            (acc_id, question_id),
        ).fetchone()
    if not row:
        return None
    row = dict(row)
    conf_level = row.get("confidence_level") or "high"
    return {
        "db_id": row["id"],
        "question_id": row["id"],
        "realm_id": row["realm_id"],
        "node_num": int(row.get("node_num") or 1),
        "difficulty": int(row.get("difficulty") or 3),
        "bloom_level": row.get("bloom_level") or "understand",
        "correct": int(selected_index) == int(row["correct"]),
        "correct_idx": int(row["correct"]),
        "explanation": row["explanation"] or "",
        "source_excerpt": row.get("source_excerpt") or "",
        "source_page": int(row.get("source_page") or 0),
        "confidence_score": float(row.get("confidence_score") if row.get("confidence_score") is not None else 0.85),
        "confidence_level": conf_level,
        "confidence_band": conf_level,
        "ai_source": row.get("ai_source") or "",
        "already_solved": bool(row["solved"]),
        "wrong_attempts": int(row.get("wrong_attempts") or 0),
    }
