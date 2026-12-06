"""Read queries & row mappers cho cây 3 tầng (`Môn học` -> `Chủ đề` -> `Bài toán`) của Gauss Split AI Studio."""

import json
import sqlite3
from typing import Any, Dict, List, Optional

ALLOWED_TOPIC_COLORS = ("#D95D39", "#2EAE7D", "#3B6EF6")
DEFAULT_UNCATEGORIZED_TOPIC = "Chưa phân loại"
FREE_SUBJECT_NAME = "Tự do / Ngoài giáo trình"
FREE_SUBJECT_KEY = "free"
FREE_SUBJECT_ALIASES = {
    "",
    "tự do",
    "tu do",
    "tự do / ngoài giáo trình",
    "tu do / ngoai giao trinh",
    "ngoài giáo trình",
    "ngoai giao trinh",
    "kiến thức chung",
    "kien thuc chung",
    "free",
}

TOPIC_COLS = "id, account_id, realm_id, custom_subject_name, name, accent_color, created_at, updated_at"
CONV_JOIN_SELECT = """
    SELECT c.id, c.account_id, c.topic_id, c.title, c.state_json, c.created_at, c.updated_at,
           t.name AS topic_name, t.accent_color AS topic_color,
           t.realm_id AS topic_realm_id, t.custom_subject_name AS topic_custom_subject,
           r.name AS realm_name
    FROM gauss_conversations c
    JOIN gauss_topics t ON t.id = c.topic_id AND t.account_id = c.account_id
    LEFT JOIN realms r ON r.account_id = t.account_id AND r.id = t.realm_id
    WHERE c.id = ? AND c.account_id = ?
"""


def normalize_custom_subject(raw: Optional[str]) -> Optional[str]:
    clean = str(raw or "").strip()[:80]
    if not clean or clean.casefold() in FREE_SUBJECT_ALIASES:
        return None
    return clean


def account_owns_realm_cur(cur: sqlite3.Cursor, acc_id: str, realm_id: str) -> bool:
    return bool(cur.execute("SELECT 1 FROM realms WHERE account_id = ? AND id = ?", (acc_id, realm_id)).fetchone())


def account_owns_realm_sql(repo, acc_id: str, realm_id: str) -> bool:
    """Kiểm tra `realm_id` có thuộc quyền sở hữu của `acc_id` không (chống IDOR)."""
    clean_rid = (realm_id or "").strip()
    if not clean_rid:
        return False
    conn = repo.get_conn()
    try:
        return account_owns_realm_cur(conn.cursor(), acc_id, clean_rid)
    finally:
        repo._close_conn(conn)


def load_realm_name_map(cur: sqlite3.Cursor, acc_id: str) -> Dict[str, str]:
    rows = cur.execute("SELECT id, name FROM realms WHERE account_id = ?", (acc_id,)).fetchall()
    return {str(r["id"]): str(r["name"]) for r in rows}


def subject_meta_for_topic(
    realm_id: Optional[str],
    custom_subject_name: Optional[str],
    realm_name_map: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    rid = (realm_id or "").strip() or None
    r_map = realm_name_map or {}
    if rid and (not r_map or rid in r_map):
        return {
            "subject_type": "realm",
            "subject_key": f"realm:{rid}",
            "subject_name": r_map.get(rid) or rid,
            "has_rag": True,
        }
    c_sub = normalize_custom_subject(custom_subject_name)
    if c_sub:
        return {
            "subject_type": "custom",
            "subject_key": f"custom:{c_sub.casefold()}",
            "subject_name": c_sub,
            "has_rag": False,
        }
    return {
        "subject_type": "free",
        "subject_key": FREE_SUBJECT_KEY,
        "subject_name": FREE_SUBJECT_NAME,
        "has_rag": False,
    }


def topic_row_to_dict(
    row: sqlite3.Row,
    conversations: Optional[List[Dict[str, Any]]] = None,
    realm_name_map: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    convs = conversations if conversations is not None else []
    rid = row["realm_id"]
    c_sub = row["custom_subject_name"] if "custom_subject_name" in row.keys() else None
    meta = subject_meta_for_topic(rid, c_sub, realm_name_map=realm_name_map)
    return {
        "id": row["id"],
        "account_id": row["account_id"],
        "realm_id": rid if meta["subject_type"] == "realm" else None,
        "custom_subject_name": c_sub if meta["subject_type"] == "custom" else None,
        "subject_type": meta["subject_type"],
        "subject_key": meta["subject_key"],
        "subject_name": meta["subject_name"],
        "has_rag": meta["has_rag"],
        "name": row["name"],
        "accent_color": row["accent_color"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "conversation_count": len(convs),
        "conversations": convs,
    }


def _safe_parse_state(raw_json: Optional[str]) -> Dict[str, Any]:
    try:
        parsed = json.loads(raw_json or "{}")
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def conv_row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    keys = row.keys()
    rid = row["topic_realm_id"] if "topic_realm_id" in keys else None
    c_sub = row["topic_custom_subject"] if "topic_custom_subject" in keys else None
    r_name = row["realm_name"] if "realm_name" in keys else None
    r_map = {str(rid): str(r_name)} if (rid and r_name) else ({} if rid else None)
    meta = subject_meta_for_topic(rid if r_name else None, c_sub, realm_name_map=r_map)
    if rid and not r_name:
        meta = subject_meta_for_topic(None, c_sub, realm_name_map={})
    return {
        "id": row["id"],
        "account_id": row["account_id"],
        "topic_id": row["topic_id"],
        "topic_name": row["topic_name"] if "topic_name" in keys else "",
        "topic_color": row["topic_color"] if "topic_color" in keys else "#D95D39",
        "realm_id": rid if (rid and r_name) else None,
        "custom_subject_name": c_sub if meta["subject_type"] == "custom" else None,
        "subject_type": meta["subject_type"],
        "subject_key": meta["subject_key"],
        "subject_name": meta["subject_name"],
        "has_rag": meta["has_rag"],
        "title": row["title"],
        "state": _safe_parse_state(row["state_json"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def build_gauss_tree_sql(repo, acc_id: str) -> Dict[str, Any]:
    """Dựng cây 3 tầng (`Môn học` -> `Chủ đề` -> `Bài toán`) tách biệt hoàn toàn theo `account_id`."""
    conn = repo.get_conn()
    try:
        cur = conn.cursor()
        realm_rows = cur.execute(
            "SELECT id, name, symbol, pages, created_at FROM realms "
            "WHERE account_id = ? ORDER BY created_at DESC, name ASC",
            (acc_id,),
        ).fetchall()
        topic_rows = cur.execute(
            f"SELECT {TOPIC_COLS} FROM gauss_topics WHERE account_id = ? ORDER BY updated_at DESC, created_at DESC",
            (acc_id,),
        ).fetchall()
        conv_rows = cur.execute(
            "SELECT id, topic_id, title, created_at, updated_at FROM gauss_conversations "
            "WHERE account_id = ? ORDER BY updated_at DESC, created_at DESC",
            (acc_id,),
        ).fetchall()
    finally:
        repo._close_conn(conn)

    realm_name_map = {str(r["id"]): str(r["name"]) for r in realm_rows}
    by_topic: Dict[str, List[Dict[str, Any]]] = {}
    for c in conv_rows:
        by_topic.setdefault(c["topic_id"], []).append(dict(c))

    all_topics = [topic_row_to_dict(t, by_topic.get(t["id"], []), realm_name_map=realm_name_map) for t in topic_rows]
    topics_by_realm: Dict[str, List[Dict[str, Any]]] = {}
    custom_groups: Dict[str, Dict[str, Any]] = {}
    free_topics: List[Dict[str, Any]] = []

    for t in all_topics:
        if t["subject_type"] == "realm" and t["realm_id"]:
            topics_by_realm.setdefault(t["realm_id"], []).append(t)
        elif t["subject_type"] == "custom" and t["custom_subject_name"]:
            ckey = t["custom_subject_name"].casefold()
            custom_groups.setdefault(ckey, {"name": t["custom_subject_name"], "topics": []})["topics"].append(t)
        else:
            free_topics.append(t)

    subjects: List[Dict[str, Any]] = []
    for r in realm_rows:
        rid = str(r["id"])
        r_topics = topics_by_realm.get(rid, [])
        subjects.append({
            "key": f"realm:{rid}",
            "type": "realm",
            "id": rid,
            "realm_id": rid,
            "custom_subject_name": None,
            "name": str(r["name"]),
            "has_rag": True,
            "badge": "RAG PDF",
            "pages": int(r["pages"] or 1),
            "topic_count": len(r_topics),
            "conversation_count": sum(t["conversation_count"] for t in r_topics),
            "topics": r_topics,
        })

    for ckey, grp in custom_groups.items():
        c_topics = grp["topics"]
        subjects.append({
            "key": f"custom:{ckey}",
            "type": "custom",
            "id": None,
            "realm_id": None,
            "custom_subject_name": grp["name"],
            "name": grp["name"],
            "has_rag": False,
            "badge": "Môn tự tạo",
            "pages": 0,
            "topic_count": len(c_topics),
            "conversation_count": sum(t["conversation_count"] for t in c_topics),
            "topics": c_topics,
        })

    subjects.append({
        "key": FREE_SUBJECT_KEY,
        "type": "free",
        "id": None,
        "realm_id": None,
        "custom_subject_name": None,
        "name": FREE_SUBJECT_NAME,
        "has_rag": False,
        "badge": "Tự do",
        "pages": 0,
        "topic_count": len(free_topics),
        "conversation_count": sum(t["conversation_count"] for t in free_topics),
        "topics": free_topics,
    })

    return {
        "subjects": subjects,
        "topics": all_topics,
        "counts": {
            "subjects": len(subjects),
            "uploaded_subjects": len(realm_rows),
            "custom_subjects": len(custom_groups),
            "topics": len(all_topics),
            "conversations": len(conv_rows),
        },
    }


def list_gauss_topics_sql(repo, acc_id: str) -> List[Dict[str, Any]]:
    """Liệt kê tất cả thư mục chủ đề của `acc_id` kèm danh sách bài tóm tắt và metadata môn học."""
    return build_gauss_tree_sql(repo, acc_id)["topics"]
