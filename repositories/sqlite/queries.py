"""Các truy vấn đọc SQLite: full state (tương thích ngược) và view-scoped queries (nhẹ, không over-fetch)."""

import collections
import datetime
import json
import os
import sqlite3
from typing import Any, Dict, List, Optional

from core.ai_config import resolve_ai_provider
from core.progression import current_iso_week_key
from repositories.sqlite.analytics import (
    build_schedule_payload,
    build_user_dto,
    compute_dynamic_calendar_and_stats,
    public_leaderboard_dto,
)
from repositories.sqlite.tutor_queries import (
    query_gauss_chat,
    query_realm_tutor_context,
    query_realm_weaknesses,
)


def _safe_json_list(raw: Any) -> List[str]:
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x).strip() for x in parsed if str(x).strip()]
    except Exception:
        pass
    return []


def _safe_json_object_list(raw: Any) -> List[Dict[str, Any]]:
    if isinstance(raw, list):
        return [dict(x) for x in raw if isinstance(x, dict)]
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [dict(x) for x in parsed if isinstance(x, dict)]
    except Exception:
        pass
    return []


def format_node_row(nd: dict) -> dict:
    """Chuẩn hóa 1 bản ghi `realm_nodes` gồm đầy đủ dải trang & tóm tắt chương."""
    row = dict(nd)
    p_start = max(1, int(row.get("page_start") or 1))
    p_end = max(p_start, int(row.get("page_end") or p_start))
    row["page_start"] = p_start
    row["page_end"] = p_end
    row["chapter_overview"] = str(row.get("chapter_overview") or "").strip()
    row["chapter_summary"] = str(row.get("chapter_summary") or "").strip()
    row["concepts"] = _safe_json_object_list(row.get("concepts_json"))
    row["formulas"] = _safe_json_object_list(row.get("formulas_json"))
    row["key_points"] = _safe_json_list(row.get("key_points_json"))
    row["pitfalls"] = _safe_json_list(row.get("pitfalls_json"))
    row["summary_citations"] = _safe_json_list(row.get("summary_citations_json"))
    row["summary_source"] = str(row.get("summary_source") or "").strip()
    row["summary_updated_at"] = str(row.get("summary_updated_at") or "").strip()
    return row


def _format_question_row(qd: dict, include_answers: bool = False) -> dict:
    conf_level = qd.get("confidence_level") or "high"
    item: Dict[str, Any] = {
        "id": qd["id"],
        "q_num": qd["q_num"],
        "node_num": int(qd.get("node_num") or 1),
        "realm_id": qd["realm_id"],
        "chapter": qd["chapter"],
        "difficulty": int(qd.get("difficulty") or 3),
        "bloom_level": qd.get("bloom_level") or "understand",
        "confidence_score": float(qd.get("confidence_score") if qd.get("confidence_score") is not None else 0.85),
        "confidence_level": conf_level,
        "confidence_band": conf_level,
        "source_page": int(qd.get("source_page") or 0),
        "ai_source": qd.get("ai_source") or "",
        "question": qd["question"],
        "options": json.loads(qd["options_json"]),
        "solved": bool(qd["solved"]),
        "in_dungeon": int(qd.get("wrong_attempts") or 0) > 0,
    }
    if include_answers:
        item["correct"] = int(qd["correct"])
        item["explanation"] = qd["explanation"]
        item["source_excerpt"] = qd.get("source_excerpt") or ""
    return item


def _format_flashcard_row(fd: dict, today_str: str) -> dict:
    nxt = fd.get("next_review_date") or ""
    is_due = (not nxt) or (nxt <= today_str)
    return {
        "id": fd["id"],
        "fc_num": fd["fc_num"],
        "realm_id": fd["realm_id"],
        "tag": fd["tag"],
        "front": fd["front"],
        "prompt": fd["prompt"],
        "back": fd["back"],
        "ai_source": fd.get("ai_source") or "",
        "confidence_band": fd.get("confidence_band") or "high",
        "source_excerpt": fd.get("source_excerpt") or "",
        "next_review_date": nxt,
        "is_due": is_due,
    }


def _build_realm_dto(r: dict, nodes: list, quiz_bank: list, flashcards: list) -> dict:
    done_cnt = sum(1 for n in nodes if "done" in (n.get("status") or ""))
    total_cnt = max(1, len(nodes))
    progress_pct = min(100, int((done_cnt / total_cnt) * 100)) if done_cnt > 0 else 15
    next_boss_node = next(
        (n for n in nodes if n.get("status") == "current"),
        nodes[0] if nodes else {"boss_name": "Rồng Học Thuật"},
    )
    return {
        "id": r["id"],
        "name": r["name"],
        "symbol": r["symbol"],
        "pages": r["pages"],
        "analyzed_pages": r["analyzed_pages"],
        "was_truncated": bool(r["was_truncated"]),
        "chapters_done": done_cnt,
        "chapters_total": len(nodes),
        "next_boss": next_boss_node.get("boss_name", "Rồng Học Thuật"),
        "progress": progress_pct,
        "summary": r["summary"],
        "ai_source": r["ai_source"],
        "ai_warning": r["ai_warning"] or "",
        "confidence_band": r.get("confidence_band") or "high",
        "source_excerpt": r.get("source_excerpt") or "",
        "raw_excerpt": r["raw_excerpt"] or "",
        "nodes": nodes,
        "quiz_bank": quiz_bank,
        "flashcards": flashcards,
    }


def query_user_summary(conn: sqlite3.Connection, acc_id: str) -> Optional[Dict[str, Any]]:
    row = conn.execute("SELECT * FROM accounts WHERE id = ?", (acc_id,)).fetchone()
    if not row:
        return None
    raw = dict(row)
    rank_row = conn.execute(
        "SELECT COUNT(*) + 1 AS rnk FROM accounts WHERE id NOT LIKE 'guest_%' AND total_xp > ?",
        (int(raw.get("total_xp") or 0),),
    ).fetchone()
    rank = int(rank_row["rnk"]) if rank_row else 1
    return build_user_dto(raw, rank)


def query_public_leaderboard(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    rows = [dict(r) for r in conn.execute("SELECT * FROM accounts WHERE id NOT LIKE 'guest_%' ORDER BY total_xp DESC").fetchall()]
    return [public_leaderboard_dto(a, idx + 1) for idx, a in enumerate(rows)]


def query_light_shell_state(conn: sqlite3.Connection, acc_id: str = "guest") -> Dict[str, Any]:
    """View-scoped state siêu nhẹ cho /landing, /login, /onboarding, /design-system.
    KHÔNG truy vấn bảng questions, flashcards, chat_messages, realm_chunks.
    """
    user = query_user_summary(conn, acc_id) or query_user_summary(conn, "guest")
    dev_mode = os.environ.get("DEV_MODE", "0") == "1"
    accounts = query_public_leaderboard(conn) if dev_mode else []
    today = datetime.date.today()
    vn_weekdays = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
    return {
        "user": user,
        "accounts": accounts,
        "leaderboard": accounts,
        "realms": [],
        "quiz_bank": [],
        "flashcards": [],
        "bosses": {},
        "boss_list": [],
        "boss": {},
        "quests": [],
        "shop_items": [],
        "gauss_chat": [],
        "raid_boss": {"hp": 0, "max_hp": 100000, "round_id": "", "logs": []},
        "adaptive": {"difficulty": 3, "streak_correct": 0, "streak_wrong": 0, "history": []},
        "schedule": [],
        "calendar_meta": {
            "month_label": f"Tháng {today.month}, {today.year}",
            "today_full": f"{vn_weekdays[today.weekday()]}, {today.day} tháng {today.month}, {today.year}",
            "week_number": today.isocalendar()[1],
            "week_key": current_iso_week_key(),
        },
        "has_gemini_key": resolve_ai_provider()["online"],
        "dev_mode": dev_mode,
    }


def query_realm_detail(
    conn: sqlite3.Connection, acc_id: str, realm_id: str, include_answers: bool = False
) -> Optional[Dict[str, Any]]:
    """Truy vấn chi tiết 1 môn học duy nhất (không load các môn khác, không load chat/leaderboard)."""
    r_row = conn.execute(
        "SELECT * FROM realms WHERE account_id = ? AND id = ?",
        (acc_id, realm_id),
    ).fetchone()
    if not r_row:
        return None
    r = dict(r_row)
    today_str = datetime.date.today().isoformat()
    nodes = [
        format_node_row(dict(n))
        for n in conn.execute(
            "SELECT * FROM realm_nodes WHERE account_id = ? AND realm_id = ? ORDER BY num ASC",
            (acc_id, realm_id),
        ).fetchall()
    ]
    quiz_bank = [
        _format_question_row(dict(q), include_answers=include_answers)
        for q in conn.execute(
            "SELECT * FROM questions WHERE account_id = ? AND realm_id = ? ORDER BY q_num ASC",
            (acc_id, realm_id),
        ).fetchall()
    ]
    flashcards = [
        _format_flashcard_row(dict(f), today_str)
        for f in conn.execute(
            "SELECT * FROM flashcards WHERE account_id = ? AND realm_id = ? ORDER BY fc_num ASC",
            (acc_id, realm_id),
        ).fetchall()
    ]
    return _build_realm_dto(r, nodes, quiz_bank, flashcards)


def query_bosses_state(conn: sqlite3.Connection, acc_id: str) -> Dict[str, Any]:
    boss_rows = [
        dict(r)
        for r in conn.execute("SELECT * FROM boss_progress WHERE account_id = ?", (acc_id,)).fetchall()
    ]
    for b in boss_rows:
        b["id"] = b["boss_id"]
        b["phase2_matched"] = json.loads(b.get("phase2_matched_json") or "[]")
    bosses_dict = {b["boss_id"]: b for b in boss_rows}
    return {
        "bosses": bosses_dict,
        "boss_list": boss_rows,
        "boss": bosses_dict.get("dragon", boss_rows[0] if boss_rows else {}),
    }


def query_quests_state(conn: sqlite3.Connection, acc_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM account_quests WHERE account_id = ? ORDER BY quest_id ASC", (acc_id,)
    ).fetchall()
    return [
        {
            "id": r["quest_id"], "title": r["title"], "sub": r["sub"],
            "reward": r["reward"], "reward_type": r["reward_type"],
            "progress": r["progress"], "target": r["target"],
            "done": bool(r["done"]), "claimed": bool(r["claimed"]),
        }
        for r in rows
    ]


def query_raid_state(conn: sqlite3.Connection) -> Dict[str, Any]:
    raid_row = conn.execute("SELECT * FROM raid_state WHERE id = 'main'").fetchone()
    if not raid_row:
        return {"hp": 34000, "max_hp": 100000, "round_id": "round-1", "logs": []}
    return {
        "hp": raid_row["hp"],
        "max_hp": raid_row["max_hp"],
        "round_id": raid_row["round_id"],
        "logs": json.loads(raid_row["logs_json"] or "[]"),
    }


def query_shop_items(conn: sqlite3.Connection, owned_map: dict, equipped_map: dict) -> List[Dict[str, Any]]:
    catalog_rows = [dict(r) for r in conn.execute("SELECT * FROM shop_catalog").fetchall()]
    shop_items = []
    for item in catalog_rows:
        cid = item["id"]
        cat = item["category"]
        owned_cnt = owned_map.get(cid, 1 if item["price"] == 0 else 0)
        is_eq = equipped_map.get(cat) == cid
        shop_items.append({**item, "owned_count": owned_cnt, "equipped": 1 if is_eq else 0})
    return shop_items


def query_full_state(conn: sqlite3.Connection, acc_id: str = "guest", include_answers: bool = False) -> Dict[str, Any]:
    cur = conn.cursor()
    raw_accounts = [
        dict(r)
        for r in cur.execute(
            "SELECT * FROM accounts WHERE id NOT LIKE 'guest_%' OR id = ? ORDER BY total_xp DESC",
            (acc_id,),
        ).fetchall()
    ]

    public_leaderboard = []
    active_raw = None
    active_rank = 1
    lb_rank = 0
    for a in raw_accounts:
        is_ephemeral = str(a["id"]).startswith("guest_")
        if not is_ephemeral:
            lb_rank += 1
            public_leaderboard.append(public_leaderboard_dto(a, lb_rank))
        if a["id"] == acc_id:
            active_raw = a
            active_rank = lb_rank if not is_ephemeral else lb_rank + 1

    if active_raw is None:
        active_raw = next((a for a in raw_accounts if a["id"] == "guest"), raw_accounts[0])
        active_rank = next((p["rank"] for p in public_leaderboard if p["id"] == active_raw["id"]), 1)

    actual_id = active_raw["id"]
    active_user = build_user_dto(active_raw, active_rank)
    inv_data = json.loads(active_raw.get("inventory_json") or "{}")
    owned_map = inv_data.get("owned", {})
    equipped_map = inv_data.get("equipped", {})

    shop_items = query_shop_items(conn, owned_map, equipped_map)
    boss_state = query_bosses_state(conn, actual_id)
    boss_rows = boss_state["boss_list"]

    realm_rows = [
        dict(r)
        for r in cur.execute(
            "SELECT * FROM realms WHERE account_id = ? ORDER BY created_at DESC", (actual_id,)
        ).fetchall()
    ]
    nodes_by_realm = collections.defaultdict(list)
    for n in cur.execute("SELECT * FROM realm_nodes WHERE account_id = ? ORDER BY num ASC", (actual_id,)).fetchall():
        nd = format_node_row(dict(n))
        nodes_by_realm[nd["realm_id"]].append(nd)

    today_str = datetime.date.today().isoformat()
    questions_by_realm = collections.defaultdict(list)
    for q in cur.execute("SELECT * FROM questions WHERE account_id = ? ORDER BY q_num ASC", (actual_id,)).fetchall():
        qd = dict(q)
        questions_by_realm[qd["realm_id"]].append(_format_question_row(qd, include_answers=include_answers))

    fc_by_realm = collections.defaultdict(list)
    for f in cur.execute("SELECT * FROM flashcards WHERE account_id = ? ORDER BY fc_num ASC", (actual_id,)).fetchall():
        fd = dict(f)
        fc_by_realm[fd["realm_id"]].append(_format_flashcard_row(fd, today_str))

    realms = [
        _build_realm_dto(r, nodes_by_realm[r["id"]], questions_by_realm[r["id"]], fc_by_realm[r["id"]])
        for r in realm_rows
    ]

    quests = query_quests_state(conn, actual_id)

    ad_row = cur.execute("SELECT * FROM account_adaptive WHERE account_id = ?", (actual_id,)).fetchone()
    adaptive = {
        "difficulty": ad_row["difficulty"],
        "streak_correct": ad_row["streak_correct"],
        "streak_wrong": ad_row["streak_wrong"],
        "history": json.loads(ad_row["history_json"] or "[]"),
    } if ad_row else {"difficulty": 3, "streak_correct": 0, "streak_wrong": 0, "history": []}

    gauss_chat = query_gauss_chat(conn, actual_id, realm_id="", limit=50)
    raid_boss = query_raid_state(conn)
    dyn = compute_dynamic_calendar_and_stats(cur, actual_id, boss_rows)
    default_quiz = realms[0]["quiz_bank"] if realms else []
    default_fc = realms[0]["flashcards"] if realms else []

    return {
        "user": active_user,
        "accounts": public_leaderboard,
        "leaderboard": public_leaderboard,
        "shop_items": shop_items,
        **boss_state,
        "realms": realms,
        "quiz_bank": default_quiz,
        "flashcards": default_fc,
        "quests": quests,
        "adaptive": adaptive,
        "gauss_chat": gauss_chat,
        "raid_boss": raid_boss,
        "has_gemini_key": resolve_ai_provider()["online"],
        "dev_mode": os.environ.get("DEV_MODE", "0") == "1",
        **dyn,
    }
