"""SQLite persistence cho nghiệp vụ học tập: Realms, Chunks, Questions, Flashcards, Gauss Chat."""

import datetime
import hashlib
import json
import re
import sqlite3
from typing import Any, Dict, List, Optional

from repositories.sqlite.analytics import log_activity, reward_account_sql


def _make_node_boss_id(realm_id: str, node_num: int) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", realm_id.lower()).strip("_") or "realm"
    hash6 = hashlib.sha1(realm_id.encode("utf-8")).hexdigest()[:6]
    return f"boss_{slug[:10]}_{hash6}_n{node_num}"


def _insert_nodes_and_bosses(
    cur: sqlite3.Cursor, acc_id: str, realm_id: str, realm_name: str, ai_result: dict
) -> None:
    boss_info = ai_result["boss"]
    valid_svgs = {"slime", "dragon", "hydra", "golem", "titan"}
    quiz_bank = ai_result["quiz_bank"]
    total_quiz_count = len(quiz_bank)
    fc_count = len(ai_result["flashcards"])

    for i, node in enumerate(ai_result["nodes"]):
        node_num = node["num"]
        chapter_quiz_cnt = sum(1 for q in quiz_bank if int(q.get("node_num", 1)) == int(node_num))
        node_quiz_count = chapter_quiz_cnt if chapter_quiz_cnt > 0 else total_quiz_count
        node_boss_id = _make_node_boss_id(realm_id, node_num)
        node_boss_name = boss_info["name"] if i == 0 else (node.get("boss_name") or boss_info["name"])
        raw_svg = str(node.get("boss_id") or "").strip().lower()
        node_svg = boss_info["svg_type"] if i == 0 else (raw_svg if raw_svg in valid_svgs else boss_info["svg_type"])
        chapter_label = (
            f"Boss Học Phần · {realm_name[:22]}"
            if i == 0
            else f"Boss Chương {node_num} · {realm_name[:20]}"
        )
        node_quote = boss_info["quote"] if i == 0 else (node.get("quote") or boss_info["quote"])

        cur.execute(
            """
            INSERT OR REPLACE INTO boss_progress
            (account_id, boss_id, name, chapter_label, realm_id, hp, max_hp, weakness, quote,
             svg_type, accent_color, reward_xp, reward_gold, defeated, phase2_matched_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '#f5c542', ?, ?, 0, '[]')
            """,
            (
                acc_id, node_boss_id, node_boss_name, chapter_label, realm_id,
                boss_info["hp"], boss_info["max_hp"], boss_info["weakness"],
                node_quote, node_svg,
                boss_info["reward_xp"], boss_info["reward_gold"],
            ),
        )
        cur.execute(
            """
            INSERT INTO realm_nodes
            (account_id, realm_id, num, name, area, boss_id, boss_name, status, quiz_count, fc_count, accuracy, quote)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                acc_id, realm_id, node_num, node["name"], node["area"],
                node_boss_id, node_boss_name, node["status"],
                node_quiz_count, fc_count, node["quote"],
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

        for ch in doc_chunks:
            cur.execute(
                """
                INSERT INTO realm_chunks (account_id, realm_id, page_num, chunk_index, content)
                VALUES (?, ?, ?, ?, ?)
                """,
                (acc_id, realm_id, ch["page_num"], ch["chunk_index"], ch["content"]),
            )

        _insert_nodes_and_bosses(cur, acc_id, realm_id, clean_name, ai_result)
        _insert_questions_and_flashcards(cur, acc_id, realm_id, ai_result)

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
        cur.execute(
            "DELETE FROM boss_progress WHERE account_id = ? AND realm_id = ? AND boss_id LIKE 'boss_%'",
            (acc_id, realm_id),
        )
        cur.execute("DELETE FROM realm_nodes WHERE account_id = ? AND realm_id = ?", (acc_id, realm_id))
        _insert_nodes_and_bosses(cur, acc_id, realm_id, realm_name, ai_result)

        cur.execute("DELETE FROM questions WHERE account_id = ? AND realm_id = ?", (acc_id, realm_id))
        cur.execute("DELETE FROM flashcards WHERE account_id = ? AND realm_id = ?", (acc_id, realm_id))
        _insert_questions_and_flashcards(cur, acc_id, realm_id, ai_result)

    return repo.get_realm_detail(acc_id, realm_id, include_answers=False)


def delete_realm_sql(repo, acc_id: str, realm_id: str) -> Optional[str]:
    with repo.atomic_transaction() as (conn, cur):
        row = cur.execute("SELECT name FROM realms WHERE account_id = ? AND id = ?", (acc_id, realm_id)).fetchone()
        if not row:
            return None
        cur.execute("DELETE FROM realms WHERE account_id = ? AND id = ?", (acc_id, realm_id))
        cur.execute(
            "DELETE FROM boss_progress WHERE account_id = ? AND realm_id = ? AND boss_id LIKE 'boss_%'",
            (acc_id, realm_id),
        )
        cur.execute("DELETE FROM chat_messages WHERE account_id = ? AND realm_id = ?", (acc_id, realm_id))
        cur.execute(
            "UPDATE gauss_topics SET realm_id = NULL WHERE account_id = ? AND realm_id = ?",
            (acc_id, realm_id),
        )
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
