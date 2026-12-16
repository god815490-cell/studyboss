"""SQLite persistence cho nghiệp vụ học tập: Realms, Chunks, Questions, Flashcards, Gauss Chat."""

import datetime
import hashlib
import json
import re
import sqlite3
from typing import Any, Dict, List, Optional

from repositories.sqlite.analytics import log_activity, reward_account_sql
from repositories.sqlite.queries import format_node_row


def _make_node_boss_id(realm_id: str, node_num: int) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", realm_id.lower()).strip("_") or "realm"
    hash6 = hashlib.sha1(realm_id.encode("utf-8")).hexdigest()[:6]
    return f"boss_{slug[:10]}_{hash6}_n{node_num}"


def _insert_nodes_and_bosses(
    cur: sqlite3.Cursor, acc_id: str, realm_id: str, realm_name: str, ai_result: dict
) -> None:
    boss_info = ai_result["boss"]
    valid_svgs = {"slime", "dragon", "hydra", "golem", "titan", "phoenix", "kraken", "sphinx"}
    tier_cycle = [(750, 120, 80, "slime"), (1050, 200, 130, "dragon"), (1450, 320, 210, "hydra"), (2000, 480, 320, "titan")]
    quiz_bank = ai_result["quiz_bank"]
    total_quiz_count = len(quiz_bank)
    fc_count = len(ai_result["flashcards"])
    n_nodes = max(1, len(ai_result["nodes"]))

    for i, node in enumerate(ai_result["nodes"]):
        node_num = node["num"]
        chapter_quiz_cnt = sum(1 for q in quiz_bank if int(q.get("node_num", 1)) == int(node_num))
        node_quiz_count = chapter_quiz_cnt if chapter_quiz_cnt > 0 else total_quiz_count
        node_boss_id = _make_node_boss_id(realm_id, node_num)
        node_boss_name = boss_info["name"] if i == 0 else (node.get("boss_name") or boss_info["name"])
        tier_idx = 3 if (i == n_nodes - 1 and n_nodes >= 3) else min(i, 3)
        t_hp, t_xp, t_gold, t_svg = tier_cycle[tier_idx]
        raw_svg = str(node.get("boss_id") or "").strip().lower()
        node_svg = raw_svg if raw_svg in valid_svgs else (boss_info["svg_type"] if i == 0 and boss_info["svg_type"] in valid_svgs else t_svg)
        b_hp = int(boss_info["max_hp"]) if (n_nodes == 1) else t_hp
        b_xp = int(boss_info["reward_xp"]) if (n_nodes == 1) else t_xp
        b_gold = int(boss_info["reward_gold"]) if (n_nodes == 1) else t_gold
        chapter_label = f"Boss Học Phần · {realm_name[:22]}" if i == 0 else f"Boss Chương {node_num} · {realm_name[:20]}"
        node_quote = boss_info["quote"] if i == 0 else (node.get("quote") or boss_info["quote"])

        cur.execute(
            "INSERT OR REPLACE INTO boss_progress "
            "(account_id, boss_id, name, chapter_label, realm_id, hp, max_hp, weakness, quote, "
            "svg_type, accent_color, reward_xp, reward_gold, defeated, phase2_matched_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '#f5c542', ?, ?, 0, '[]')",
            (acc_id, node_boss_id, node_boss_name, chapter_label, realm_id, b_hp, b_hp, boss_info["weakness"], node_quote, node_svg, b_xp, b_gold),
        )
        p_start = max(1, int(node.get("page_start") or 1))
        p_end = max(p_start, int(node.get("page_end") or p_start))
        ch_overview = str(node.get("chapter_overview") or "").strip()
        ch_summary = str(node.get("chapter_summary") or "").strip()
        concepts_json = json.dumps(node.get("concepts") if isinstance(node.get("concepts"), list) else [], ensure_ascii=False)
        formulas_json = json.dumps(node.get("formulas") if isinstance(node.get("formulas"), list) else [], ensure_ascii=False)
        kp_json = json.dumps(node.get("key_points") if isinstance(node.get("key_points"), list) else [], ensure_ascii=False)
        pf_json = json.dumps(node.get("pitfalls") if isinstance(node.get("pitfalls"), list) else [], ensure_ascii=False)
        cites_json = json.dumps(
            node.get("summary_citations") if isinstance(node.get("summary_citations"), list) else [],
            ensure_ascii=False,
        )
        sum_source = str(node.get("summary_source") or "").strip()
        sum_updated = str(node.get("summary_updated_at") or "").strip()

        cur.execute(
            """
            INSERT INTO realm_nodes
            (account_id, realm_id, num, name, area, boss_id, boss_name, status, quiz_count, fc_count, accuracy, quote,
             page_start, page_end, chapter_overview, chapter_summary, concepts_json, formulas_json,
             key_points_json, pitfalls_json, summary_citations_json, summary_source, summary_updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                acc_id, realm_id, node_num, node["name"], node["area"],
                node_boss_id, node_boss_name, node["status"],
                node_quiz_count, fc_count, node["quote"],
                p_start, p_end, ch_overview, ch_summary, concepts_json, formulas_json,
                kp_json, pf_json, cites_json, sum_source, sum_updated,
            ),
        )


def _insert_questions_and_flashcards(
    cur: sqlite3.Cursor, acc_id: str, realm_id: str, ai_result: dict
) -> None:
    """Helper dùng chung cho cả Upload và Regenerate (xóa hoàn toàn code lặp INSERT)."""
    default_ai_source = str(ai_result.get("ai_source") or "AI Engine")
    default_conf_band = str(ai_result.get("confidence_band") or "high")
    default_excerpt = str(ai_result.get("source_excerpt") or "")

    for q in ai_result["quiz_bank"]:
        conf_lvl = q.get("confidence_level") or q.get("confidence_band") or default_conf_band
        cur.execute(
            """
            INSERT INTO questions
            (account_id, realm_id, q_num, node_num, chapter, difficulty, bloom_level, question,
             options_json, correct, explanation, source_excerpt, source_page,
             confidence_score, confidence_level, ai_source, solved, wrong_attempts)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0)
            """,
            (
                acc_id, realm_id, q["id"], int(q.get("node_num", 1)), q["chapter"],
                int(q.get("difficulty", 3)), q.get("bloom_level", "understand"),
                q["question"], json.dumps(q["options"], ensure_ascii=False), q["correct"],
                q["explanation"], q.get("source_excerpt", ""), int(q.get("source_page", 0)),
                float(q.get("confidence_score") if q.get("confidence_score") is not None else 0.85),
                conf_lvl, q.get("ai_source") or default_ai_source,
            ),
        )

    for fc in ai_result["flashcards"]:
        cur.execute(
            """
            INSERT INTO flashcards
            (account_id, realm_id, fc_num, tag, front, prompt, back,
             ai_source, confidence_band, source_excerpt, next_review_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '')
            """,
            (
                acc_id, realm_id, fc["id"], fc["tag"], fc["front"], fc["prompt"], fc["back"],
                fc.get("ai_source") or default_ai_source,
                fc.get("confidence_band") or default_conf_band,
                fc.get("source_excerpt") or default_excerpt,
            ),
        )


def create_realm_bundle_sql(
    repo,
    acc_id: str,
    clean_name: str,
    extract_meta: dict,
    ai_result: dict,
    doc_chunks: List[Dict[str, Any]],
) -> dict:
    now_iso = datetime.datetime.now().isoformat()
    with repo.atomic_transaction() as (conn, cur):
        base_slug = re.sub(r"[^a-z0-9]+", "-", clean_name.lower()).strip("-") or "realm"
        realm_id = base_slug
        idx_s = 1
        while cur.execute("SELECT 1 FROM realms WHERE account_id = ? AND id = ?", (acc_id, realm_id)).fetchone():
            idx_s += 1
            realm_id = f"{base_slug}-{idx_s}"

        cur.execute(
            """
            INSERT INTO realms
            (account_id, id, name, symbol, pages, analyzed_pages, was_truncated, summary,
             ai_source, ai_warning, confidence_band, source_excerpt, raw_excerpt, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                acc_id, realm_id, clean_name, ai_result["symbol"],
                extract_meta["total_pages"], extract_meta["analyzed_pages"],
                1 if extract_meta["was_truncated"] else 0,
                ai_result["summary"], ai_result["ai_source"], ai_result.get("ai_warning", ""),
                ai_result.get("confidence_band", "high"), ai_result.get("source_excerpt", ""),
                extract_meta["full_text"][:15000], now_iso,
            ),
        )

        if hasattr(conn, "begin_batch"):
            conn.begin_batch()
        try:
            for ch in doc_chunks:
                cur.execute(
                    "INSERT INTO realm_chunks (account_id, realm_id, page_num, chunk_index, content) VALUES (?, ?, ?, ?, ?)",
                    (acc_id, realm_id, ch["page_num"], ch["chunk_index"], ch["content"]),
                )
            _insert_nodes_and_bosses(cur, acc_id, realm_id, clean_name, ai_result)
            _insert_questions_and_flashcards(cur, acc_id, realm_id, ai_result)
        finally:
            if hasattr(conn, "end_batch"):
                conn.end_batch()

        reward_account_sql(cur, acc_id, xp_add=120, gold_add=80)
        log_activity(cur, acc_id, "upload", xp_earned=120, gold_earned=80, meta_text=clean_name)

    return repo.get_realm_detail(acc_id, realm_id, include_answers=False)


def get_realm_for_regeneration_sql(repo, acc_id: str, realm_id: str) -> Optional[dict]:
    conn = repo.get_conn()
    try:
        clean_realm_id = (realm_id or "").strip()
        if clean_realm_id:
            row = conn.execute(
                "SELECT id, name, pages, summary, raw_excerpt FROM realms WHERE account_id = ? AND id = ?",
                (acc_id, clean_realm_id),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT id, name, pages, summary, raw_excerpt FROM realms WHERE account_id = ? ORDER BY created_at DESC LIMIT 1",
                (acc_id,),
            ).fetchone()
        if not row:
            return None
        rd = dict(row)
        nodes = [
            dict(n)
            for n in conn.execute(
                "SELECT quote FROM realm_nodes WHERE account_id = ? AND realm_id = ? ORDER BY num ASC",
                (acc_id, rd["id"]),
            ).fetchall()
        ]
        rd["nodes"] = nodes
        return rd
    finally:
        repo._close_conn(conn)


def replace_realm_content_sql(
    repo, acc_id: str, realm_id: str, realm_name: str, ai_result: dict
) -> dict:
    with repo.atomic_transaction() as (conn, cur):
        cur.execute(
            """
            UPDATE realms
            SET summary = ?, ai_source = ?, ai_warning = ?, confidence_band = ?, source_excerpt = ?
            WHERE account_id = ? AND id = ?
            """,
            (
                ai_result["summary"], ai_result["ai_source"], ai_result.get("ai_warning", ""),
                ai_result.get("confidence_band", "high"), ai_result.get("source_excerpt", ""),
                acc_id, realm_id,
            ),
        )
        if hasattr(conn, "begin_batch"):
            conn.begin_batch()
        try:
            cur.execute("DELETE FROM boss_progress WHERE account_id = ? AND realm_id = ? AND boss_id LIKE 'boss_%'", (acc_id, realm_id))
            cur.execute("DELETE FROM realm_nodes WHERE account_id = ? AND realm_id = ?", (acc_id, realm_id))
            _insert_nodes_and_bosses(cur, acc_id, realm_id, realm_name, ai_result)
            cur.execute("DELETE FROM questions WHERE account_id = ? AND realm_id = ?", (acc_id, realm_id))
            cur.execute("DELETE FROM flashcards WHERE account_id = ? AND realm_id = ?", (acc_id, realm_id))
            _insert_questions_and_flashcards(cur, acc_id, realm_id, ai_result)
        finally:
            if hasattr(conn, "end_batch"):
                conn.end_batch()

    return repo.get_realm_detail(acc_id, realm_id, include_answers=False)


def delete_realm_sql(repo, acc_id: str, realm_id: str) -> Optional[str]:
    with repo.atomic_transaction() as (conn, cur):
        row = cur.execute("SELECT name FROM realms WHERE account_id = ? AND id = ?", (acc_id, realm_id)).fetchone()
        if not row:
            return None
        deleted_bids = {r["boss_id"] for r in cur.execute("SELECT boss_id FROM boss_progress WHERE account_id = ? AND realm_id = ?", (acc_id, realm_id)).fetchall()}
        cur.execute("DELETE FROM realms WHERE account_id = ? AND id = ?", (acc_id, realm_id))
        cur.execute("DELETE FROM boss_progress WHERE account_id = ? AND realm_id = ?", (acc_id, realm_id))
        if deleted_bids:
            acc_row = cur.execute("SELECT inventory_json FROM accounts WHERE id = ?", (acc_id,)).fetchone()
            if acc_row and acc_row["inventory_json"]:
                inv = json.loads(acc_row["inventory_json"])
                inv["caught_bosses"] = [b for b in (inv.get("caught_bosses") or []) if b not in deleted_bids]
                inv["shiny_bosses"] = [b for b in (inv.get("shiny_bosses") or []) if b not in deleted_bids]
                if inv.get("active_companion") in deleted_bids:
                    inv["active_companion"] = ""
                cur.execute("UPDATE accounts SET inventory_json = ? WHERE id = ?", (json.dumps(inv, ensure_ascii=False), acc_id))
        cur.execute("DELETE FROM chat_messages WHERE account_id = ? AND realm_id = ?", (acc_id, realm_id))
        cur.execute("UPDATE gauss_topics SET realm_id = NULL WHERE account_id = ? AND realm_id = ?", (acc_id, realm_id))
        return str(row["name"])


def append_chat_turn_sql(
    repo,
    acc_id: str,
    realm_id: str,
    question: str,
    reply: dict,
    rewardable: bool,
) -> Optional[dict]:
    now_iso = datetime.datetime.now().isoformat()
    rid = realm_id or ""
    with repo.atomic_transaction() as (conn, cur):
        cur.execute(
            """
            INSERT INTO chat_messages
            (account_id, realm_id, role, text, formula_json, citations_json, ai_source, confidence_band, source_excerpt, created_at)
            VALUES (?, ?, 'user', ?, '[]', '[]', '', '', '', ?)
            """,
            (acc_id, rid, question, now_iso),
        )
        cur.execute(
            """
            INSERT INTO chat_messages
            (account_id, realm_id, role, text, formula_json, citations_json, ai_source, confidence_band, source_excerpt, created_at)
            VALUES (?, ?, 'assistant', ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                acc_id,
                rid,
                reply.get("text", ""),
                json.dumps(reply.get("formula") or [], ensure_ascii=False),
                json.dumps(reply.get("citations") or [], ensure_ascii=False),
                str(reply.get("ai_source") or ""),
                str(reply.get("confidence_band") or "medium"),
                str(reply.get("source_excerpt") or ""),
                now_iso,
            ),
        )
        cur.execute(
            """
            DELETE FROM chat_messages
            WHERE account_id = ? AND id NOT IN (
                SELECT id FROM chat_messages WHERE account_id = ? ORDER BY id DESC LIMIT 100
            )
            """,
            (acc_id, acc_id),
        )
        if rewardable:
            reward_account_sql(cur, acc_id, xp_add=15, gold_add=10)
            log_activity(cur, acc_id, "gauss", xp_earned=15, gold_earned=10)
    return repo.get_user_summary(acc_id)


def get_node_and_chunks_for_summary_sql(
    repo,
    account_id: str,
    realm_id: str,
    node_id: int,
) -> Optional[Dict[str, Any]]:
    """Đọc 1 chương (kiểm tra chặt account_id chống IDOR) và các chunk thuộc đúng dải page_start..page_end."""
    conn = repo.get_conn()
    try:
        realm_row = conn.execute(
            "SELECT id, name, pages, summary, raw_excerpt FROM realms WHERE account_id = ? AND id = ?",
            (account_id, realm_id),
        ).fetchone()
        if not realm_row:
            return None

        node_row = conn.execute(
            "SELECT * FROM realm_nodes WHERE account_id = ? AND realm_id = ? AND id = ?",
            (account_id, realm_id, int(node_id)),
        ).fetchone()
        if not node_row:
            return None

        node = format_node_row(dict(node_row))
        p_start = node["page_start"]
        p_end = node["page_end"]

        chunks = [
            dict(r)
            for r in conn.execute(
                """
                SELECT page_num, chunk_index, content
                FROM realm_chunks
                WHERE account_id = ? AND realm_id = ? AND page_num >= ? AND page_num <= ?
                ORDER BY page_num ASC, chunk_index ASC
                """,
                (account_id, realm_id, p_start, p_end),
            ).fetchall()
        ]
        # Nếu DB cũ/môn mẫu chưa có chunk khớp dải trang, fallback lấy chunk của realm
        if not chunks:
            chunks = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT page_num, chunk_index, content
                    FROM realm_chunks
                    WHERE account_id = ? AND realm_id = ?
                    ORDER BY page_num ASC, chunk_index ASC
                    LIMIT 15
                    """,
                    (account_id, realm_id),
                ).fetchall()
            ]
        return {
            "realm": dict(realm_row),
            "node": node,
            "chunks": chunks,
        }
    finally:
        repo._close_conn(conn)


def update_node_summary_sql(
    repo,
    account_id: str,
    realm_id: str,
    node_id: int,
    *,
    overview: str,
    chapter_summary: str,
    concepts: Optional[List[Dict[str, Any]]] = None,
    formulas: Optional[List[Dict[str, Any]]] = None,
    key_points: List[str],
    pitfalls: List[str],
    summary_citations: List[str],
    summary_source: str,
    summary_updated_at: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Cập nhật vĩnh viễn tóm tắt chương vào SQLite (kiểm tra chặt account_id chống IDOR)."""
    updated_at = summary_updated_at or datetime.datetime.now().isoformat()
    with repo.atomic_transaction() as (conn, cur):
        existing = cur.execute(
            "SELECT id FROM realm_nodes WHERE id = ? AND account_id = ? AND realm_id = ?",
            (int(node_id), account_id, realm_id),
        ).fetchone()
        if not existing:
            return None

        cur.execute(
            """
            UPDATE realm_nodes
            SET chapter_overview = ?,
                chapter_summary = ?,
                concepts_json = ?,
                formulas_json = ?,
                key_points_json = ?,
                pitfalls_json = ?,
                summary_citations_json = ?,
                summary_source = ?,
                summary_updated_at = ?
            WHERE id = ? AND account_id = ? AND realm_id = ?
            """,
            (
                str(overview or "").strip(),
                str(chapter_summary or "").strip(),
                json.dumps(list(concepts or []), ensure_ascii=False),
                json.dumps(list(formulas or []), ensure_ascii=False),
                json.dumps(list(key_points or []), ensure_ascii=False),
                json.dumps(list(pitfalls or []), ensure_ascii=False),
                json.dumps(list(summary_citations or []), ensure_ascii=False),
                str(summary_source or "").strip(),
                updated_at,
                int(node_id),
                account_id,
                realm_id,
            ),
        )
        row = cur.execute(
            "SELECT * FROM realm_nodes WHERE id = ? AND account_id = ? AND realm_id = ?",
            (int(node_id), account_id, realm_id),
        ).fetchone()
        return format_node_row(dict(row)) if row else None
