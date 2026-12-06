"""SQLite read queries cho Gia sư AI Gauss: lịch sử chat tách theo môn (realm_id), ngữ cảnh RAG & điểm yếu."""

import json
import sqlite3
from typing import Any, Dict, List


def query_gauss_chat(conn: sqlite3.Connection, acc_id: str, realm_id: str = "", limit: int = 50) -> List[Dict[str, Any]]:
    if realm_id:
        rows = conn.execute(
            """
            SELECT * FROM (
                SELECT * FROM chat_messages
                WHERE account_id = ? AND realm_id = ?
                ORDER BY id DESC LIMIT ?
            ) ORDER BY id ASC
            """,
            (acc_id, realm_id, int(limit)),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT * FROM (
                SELECT * FROM chat_messages
                WHERE account_id = ?
                ORDER BY id DESC LIMIT ?
            ) ORDER BY id ASC
            """,
            (acc_id, int(limit)),
        ).fetchall()
    result = []
    for r in rows:
        rd = dict(r)
        result.append({
            "role": rd["role"],
            "realm_id": rd.get("realm_id") or "",
            "text": rd["text"],
            "formula": json.loads(rd.get("formula_json") or "[]"),
            "citations": json.loads(rd.get("citations_json") or "[]"),
            "ai_source": rd.get("ai_source") or "",
            "confidence_band": rd.get("confidence_band") or "medium",
            "source_excerpt": rd.get("source_excerpt") or "",
        })
    return result


def query_realm_tutor_context(conn: sqlite3.Connection, acc_id: str, realm_id: str = "") -> Dict[str, Any]:
    """Truy vấn nhẹ ngữ cảnh môn học + trí nhớ hội thoại tách biệt theo `realm_id` cho Gia sư Gauss."""
    user_row = conn.execute("SELECT name FROM accounts WHERE id = ?", (acc_id,)).fetchone()
    user_name = user_row["name"] if user_row else "Học viên"

    realm_row = None
    if realm_id:
        realm_row = conn.execute(
            "SELECT id, name, summary, raw_excerpt FROM realms WHERE account_id = ? AND id = ?",
            (acc_id, realm_id),
        ).fetchone()
    if not realm_row:
        realm_row = conn.execute(
            "SELECT id, name, summary, raw_excerpt FROM realms WHERE account_id = ? ORDER BY created_at DESC LIMIT 1",
            (acc_id,),
        ).fetchone()

    rid = realm_row["id"] if realm_row else (realm_id or "")

    # Trí nhớ hội thoại tách riêng theo môn (realm_id)
    if rid:
        chat_rows = conn.execute(
            """
            SELECT role, text
            FROM chat_messages
            WHERE account_id = ? AND realm_id = ?
            ORDER BY id DESC
            LIMIT 6
            """,
            (acc_id, rid),
        ).fetchall()
    else:
        chat_rows = conn.execute(
            """
            SELECT role, text
            FROM chat_messages
            WHERE account_id = ? AND realm_id = ''
            ORDER BY id DESC
            LIMIT 6
            """,
            (acc_id,),
        ).fetchall()
    chat_history = [{"role": r["role"], "text": r["text"]} for r in reversed(chat_rows)]

    if not realm_row:
        return {
            "user_name": user_name,
            "realm_id": "",
            "realm_name": "Chưa có giáo trình",
            "summary": "",
            "raw_excerpt": "",
            "nodes": [],
            "quiz_bank": [],
            "flashcards": [],
            "chunks": [],
            "chat_history": chat_history,
        }

    nodes = [
        dict(r)
        for r in conn.execute(
            "SELECT num, name, quote FROM realm_nodes WHERE account_id = ? AND realm_id = ? ORDER BY num ASC",
            (acc_id, rid),
        ).fetchall()
    ]
    quiz_bank = [
        dict(r)
        for r in conn.execute(
            "SELECT id, chapter, question, explanation, wrong_attempts FROM questions WHERE account_id = ? AND realm_id = ? ORDER BY q_num ASC",
            (acc_id, rid),
        ).fetchall()
    ]
    flashcards = [
        dict(r)
        for r in conn.execute(
            "SELECT id, tag, front, prompt, back FROM flashcards WHERE account_id = ? AND realm_id = ? ORDER BY fc_num ASC",
            (acc_id, rid),
        ).fetchall()
    ]
    chunks = [
        dict(r)
        for r in conn.execute(
            "SELECT page_num, chunk_index, content FROM realm_chunks WHERE account_id = ? AND realm_id = ? ORDER BY page_num ASC, chunk_index ASC",
            (acc_id, rid),
        ).fetchall()
    ]
    return {
        "user_name": user_name,
        "realm_id": rid,
        "realm_name": realm_row["name"],
        "summary": realm_row["summary"] or "",
        "raw_excerpt": realm_row["raw_excerpt"] or "",
        "nodes": nodes,
        "quiz_bank": quiz_bank,
        "flashcards": flashcards,
        "chunks": chunks,
        "chat_history": chat_history,
    }


def query_realm_weaknesses(conn: sqlite3.Connection, acc_id: str, realm_id: str, limit: int = 3) -> List[Dict[str, Any]]:
    if not realm_id:
        return []
    rows = conn.execute(
        """
        SELECT id, chapter, question, wrong_attempts
        FROM questions
        WHERE account_id = ? AND realm_id = ? AND wrong_attempts > 0
        ORDER BY wrong_attempts DESC, id ASC
        LIMIT ?
        """,
        (acc_id, realm_id, int(limit)),
    ).fetchall()
    return [dict(r) for r in rows]
