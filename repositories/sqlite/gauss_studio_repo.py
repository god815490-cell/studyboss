"""SQLite schema & IDOR-safe CRUD cho `gauss_topics` & `gauss_conversations` (3 tầng Môn học -> Chủ đề -> Bài toán)."""

import datetime
import json
import sqlite3
import uuid
from typing import Any, Dict, List, Optional, Tuple

from repositories.sqlite.gauss_tree_queries import (
    ALLOWED_TOPIC_COLORS,
    CONV_JOIN_SELECT,
    DEFAULT_UNCATEGORIZED_TOPIC,
    FREE_SUBJECT_KEY,
    FREE_SUBJECT_NAME,
    TOPIC_COLS,
    account_owns_realm_cur,
    account_owns_realm_sql,
    build_gauss_tree_sql,
    conv_row_to_dict,
    list_gauss_topics_sql,
    load_realm_name_map,
    normalize_custom_subject,
    topic_row_to_dict,
)


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def _normalize_color(color: Optional[str], index_hint: int = 0) -> str:
    c = str(color or "").strip().upper()
    return c if c in ALLOWED_TOPIC_COLORS else ALLOWED_TOPIC_COLORS[index_hint % len(ALLOWED_TOPIC_COLORS)]


def ensure_gauss_studio_schema(cur: sqlite3.Cursor) -> None:
    """Tạo bảng `gauss_topics` & `gauss_conversations` và nâng cấp cột an toàn trên DB cũ (WAL-ready)."""
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS gauss_topics (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL,
            realm_id TEXT DEFAULT NULL,
            custom_subject_name TEXT DEFAULT NULL,
            name TEXT NOT NULL,
            accent_color TEXT NOT NULL DEFAULT '#D95D39',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
        )
        """
    )
    existing_cols = {r["name"] for r in cur.execute("PRAGMA table_info(gauss_topics)").fetchall()}
    if "custom_subject_name" not in existing_cols:
        cur.execute("ALTER TABLE gauss_topics ADD COLUMN custom_subject_name TEXT DEFAULT NULL")

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS gauss_conversations (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL,
            topic_id TEXT NOT NULL,
            title TEXT NOT NULL,
            state_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE,
            FOREIGN KEY (topic_id) REFERENCES gauss_topics(id) ON DELETE CASCADE
        )
        """
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_gauss_topics_acc_updated ON gauss_topics(account_id, updated_at DESC)")
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_gauss_topics_acc_realm_updated "
        "ON gauss_topics(account_id, realm_id, updated_at DESC)"
    )
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_gauss_conv_acc_topic_updated "
        "ON gauss_conversations(account_id, topic_id, updated_at DESC)"
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_gauss_conv_acc_updated ON gauss_conversations(account_id, updated_at DESC)")


def _resolve_subject_fields(
    cur: sqlite3.Cursor,
    acc_id: str,
    realm_id: Optional[str],
    custom_subject_name: Optional[str],
) -> Tuple[Optional[str], Optional[str]]:
    clean_realm = (realm_id or "").strip()[:80] or None
    if clean_realm:
        if not account_owns_realm_cur(cur, acc_id, clean_realm):
            raise LookupError("Không tìm thấy môn học/giáo trình hoặc bạn không có quyền truy cập.")
        return clean_realm, None
    return None, normalize_custom_subject(custom_subject_name)


def create_gauss_topic_sql(
    repo,
    acc_id: str,
    name: str,
    accent_color: Optional[str] = None,
    realm_id: Optional[str] = None,
    custom_subject_name: Optional[str] = None,
) -> Dict[str, Any]:
    clean_name = (name or "").strip()[:80] or DEFAULT_UNCATEGORIZED_TOPIC
    now, topic_id = _utc_now_iso(), f"top_{uuid.uuid4().hex[:12]}"

    with repo.atomic_transaction() as (_, cur):
        clean_realm, clean_custom = _resolve_subject_fields(cur, acc_id, realm_id, custom_subject_name)
        cnt_row = cur.execute("SELECT COUNT(*) AS cnt FROM gauss_topics WHERE account_id = ?", (acc_id,)).fetchone()
        eff_color = _normalize_color(accent_color, int(cnt_row["cnt"]) if cnt_row else 0)
        cur.execute(
            "INSERT INTO gauss_topics "
            "(id, account_id, realm_id, custom_subject_name, name, accent_color, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (topic_id, acc_id, clean_realm, clean_custom, clean_name, eff_color, now, now),
        )
        realm_map = load_realm_name_map(cur, acc_id)
        row = cur.execute(
            f"SELECT {TOPIC_COLS} FROM gauss_topics WHERE id = ? AND account_id = ?",
            (topic_id, acc_id),
        ).fetchone()
    return topic_row_to_dict(row, [], realm_name_map=realm_map)


def find_or_create_gauss_topic_sql(
    repo,
    acc_id: str,
    suggested_name: str,
    realm_id: Optional[str] = None,
    custom_subject_name: Optional[str] = None,
    accent_color: Optional[str] = None,
) -> Dict[str, Any]:
    """Tìm chủ đề trùng tên trong đúng Môn học (`realm_id` / `custom_subject_name` / `Tự do`), chưa có thì tạo mới."""
    clean_name = (suggested_name or "").strip()[:80] or DEFAULT_UNCATEGORIZED_TOPIC
    target_key, now = clean_name.casefold(), _utc_now_iso()

    with repo.atomic_transaction() as (_, cur):
        clean_realm, clean_custom = _resolve_subject_fields(cur, acc_id, realm_id, custom_subject_name)
        target_custom_key = (clean_custom or "").casefold()
        realm_map = load_realm_name_map(cur, acc_id)

        existing_rows = cur.execute(
            f"SELECT {TOPIC_COLS} FROM gauss_topics WHERE account_id = ?",
            (acc_id,),
        ).fetchall()
        for row in existing_rows:
            row_realm = (row["realm_id"] or "").strip() or None
            row_custom = (normalize_custom_subject(row["custom_subject_name"]) or "").casefold()
            if (
                str(row["name"] or "").strip().casefold() == target_key
                and row_realm == clean_realm
                and row_custom == target_custom_key
            ):
                cur.execute(
                    "UPDATE gauss_topics SET updated_at = ? WHERE id = ? AND account_id = ?",
                    (now, row["id"], acc_id),
                )
                refreshed = cur.execute(
                    f"SELECT {TOPIC_COLS} FROM gauss_topics WHERE id = ? AND account_id = ?",
                    (row["id"], acc_id),
                ).fetchone()
                return topic_row_to_dict(refreshed, [], realm_name_map=realm_map)

        topic_id = f"top_{uuid.uuid4().hex[:12]}"
        eff_color = _normalize_color(accent_color, len(existing_rows))
        cur.execute(
            "INSERT INTO gauss_topics "
            "(id, account_id, realm_id, custom_subject_name, name, accent_color, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (topic_id, acc_id, clean_realm, clean_custom, clean_name, eff_color, now, now),
        )
        created = cur.execute(
            f"SELECT {TOPIC_COLS} FROM gauss_topics WHERE id = ? AND account_id = ?",
            (topic_id, acc_id),
        ).fetchone()
    return topic_row_to_dict(created, [], realm_name_map=realm_map)


def get_gauss_topic_sql(repo, acc_id: str, topic_id: str) -> Optional[Dict[str, Any]]:
    """Lấy 1 chủ đề theo ID, bắt buộc kiểm tra `account_id` (chống IDOR)."""
    conn = repo.get_conn()
    try:
        cur = conn.cursor()
        row = cur.execute(
            f"SELECT {TOPIC_COLS} FROM gauss_topics WHERE id = ? AND account_id = ?",
            (topic_id, acc_id),
        ).fetchone()
        if not row:
            return None
        realm_map = load_realm_name_map(cur, acc_id)
        conv_rows = cur.execute(
            "SELECT id, topic_id, title, created_at, updated_at FROM gauss_conversations "
            "WHERE topic_id = ? AND account_id = ? ORDER BY updated_at DESC",
            (topic_id, acc_id),
        ).fetchall()
    finally:
        repo._close_conn(conn)
    return topic_row_to_dict(row, [dict(c) for c in conv_rows], realm_name_map=realm_map)


def update_gauss_topic_sql(
    repo,
    acc_id: str,
    topic_id: str,
    name: Optional[str] = None,
    accent_color: Optional[str] = None,
    *,
    update_subject: bool = False,
    realm_id: Optional[str] = None,
    custom_subject_name: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Đổi tên, đổi màu, hoặc chuyển chủ đề sang Môn học khác (kiểm tra `account_id` và quyền sở hữu `realm_id`)."""
    now = _utc_now_iso()
    with repo.atomic_transaction() as (_, cur):
        existing = cur.execute(
            f"SELECT {TOPIC_COLS} FROM gauss_topics WHERE id = ? AND account_id = ?",
            (topic_id, acc_id),
        ).fetchone()
        if not existing:
            return None

        new_name = name.strip()[:80] if isinstance(name, str) and name.strip() else existing["name"]
        new_color = (
            _normalize_color(accent_color)
            if isinstance(accent_color, str) and accent_color.strip().upper() in ALLOWED_TOPIC_COLORS
            else existing["accent_color"]
        )
        new_realm_id = existing["realm_id"]
        new_custom_subject = existing["custom_subject_name"]
        if update_subject:
            new_realm_id, new_custom_subject = _resolve_subject_fields(cur, acc_id, realm_id, custom_subject_name)

        cur.execute(
            "UPDATE gauss_topics "
            "SET name = ?, accent_color = ?, realm_id = ?, custom_subject_name = ?, updated_at = ? "
            "WHERE id = ? AND account_id = ?",
            (new_name, new_color, new_realm_id, new_custom_subject, now, topic_id, acc_id),
        )
        realm_map = load_realm_name_map(cur, acc_id)
        updated = cur.execute(
            f"SELECT {TOPIC_COLS} FROM gauss_topics WHERE id = ? AND account_id = ?",
            (topic_id, acc_id),
        ).fetchone()
        conv_rows = cur.execute(
            "SELECT id, topic_id, title, created_at, updated_at FROM gauss_conversations "
            "WHERE topic_id = ? AND account_id = ? ORDER BY updated_at DESC",
            (topic_id, acc_id),
        ).fetchall()
    return topic_row_to_dict(updated, [dict(c) for c in conv_rows], realm_name_map=realm_map)


def delete_gauss_topic_sql(
    repo, acc_id: str, topic_id: str, delete_conversations: bool = False
) -> Optional[Dict[str, Any]]:
    """Xóa chủ đề an toàn không lỗi khóa ngoại: chuyển bài về 'Chưa phân loại' cùng môn (hoặc xóa nếu cờ bật)."""
    now = _utc_now_iso()
    with repo.atomic_transaction() as (_, cur):
        target = cur.execute(
            "SELECT id, name, realm_id, custom_subject_name FROM gauss_topics WHERE id = ? AND account_id = ?",
            (topic_id, acc_id),
        ).fetchone()
        if not target:
            return None
        cnt_row = cur.execute(
            "SELECT COUNT(*) AS cnt FROM gauss_conversations WHERE topic_id = ? AND account_id = ?",
            (topic_id, acc_id),
        ).fetchone()
        conv_cnt = int(cnt_row["cnt"]) if cnt_row else 0
        moved_to_topic_id: Optional[str] = None

        if delete_conversations:
            cur.execute("DELETE FROM gauss_conversations WHERE topic_id = ? AND account_id = ?", (topic_id, acc_id))
        elif conv_cnt > 0:
            t_realm, t_custom = target["realm_id"], target["custom_subject_name"]
            fb_row = cur.execute(
                """
                SELECT id FROM gauss_topics
                WHERE account_id = ?
                  AND LOWER(name) = LOWER(?)
                  AND id != ?
                  AND COALESCE(realm_id, '') = COALESCE(?, '')
                  AND LOWER(COALESCE(custom_subject_name, '')) = LOWER(COALESCE(?, ''))
                LIMIT 1
                """,
                (acc_id, DEFAULT_UNCATEGORIZED_TOPIC, topic_id, t_realm, t_custom),
            ).fetchone()
            if fb_row:
                moved_to_topic_id = fb_row["id"]
                cur.execute(
                    "UPDATE gauss_topics SET updated_at = ? WHERE id = ? AND account_id = ?",
                    (now, moved_to_topic_id, acc_id),
                )
            else:
                moved_to_topic_id = f"top_{uuid.uuid4().hex[:12]}"
                cur.execute(
                    "INSERT INTO gauss_topics "
                    "(id, account_id, realm_id, custom_subject_name, name, accent_color, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, '#D95D39', ?, ?)",
                    (moved_to_topic_id, acc_id, t_realm, t_custom, DEFAULT_UNCATEGORIZED_TOPIC, now, now),
                )
            cur.execute(
                "UPDATE gauss_conversations SET topic_id = ?, updated_at = ? WHERE topic_id = ? AND account_id = ?",
                (moved_to_topic_id, now, topic_id, acc_id),
            )

        cur.execute("DELETE FROM gauss_topics WHERE id = ? AND account_id = ?", (topic_id, acc_id))

    return {
        "deleted_topic_id": topic_id,
        "deleted_topic_name": target["name"],
        "moved_to_topic_id": moved_to_topic_id,
        "moved_count": 0 if delete_conversations else conv_cnt,
        "deleted_conversations": bool(delete_conversations),
    }


def get_gauss_conversation_sql(repo, acc_id: str, conv_id: str) -> Optional[Dict[str, Any]]:
    """Tải đầy đủ `state_json` của 1 bài toán, bắt buộc kiểm tra `account_id` (chống IDOR)."""
    conn = repo.get_conn()
    try:
        row = conn.execute(CONV_JOIN_SELECT, (conv_id, acc_id)).fetchone()
    finally:
        repo._close_conn(conn)
    return conv_row_to_dict(row) if row else None


def create_gauss_conversation_sql(
    repo, acc_id: str, topic_id: str, title: str, state: Dict[str, Any]
) -> Optional[Dict[str, Any]]:
    """Tạo phiên hội thoại 2 cột mới trong `topic_id` (kiểm tra quyền sở hữu `topic_id`)."""
    clean_title = (title or "").strip()[:120] or "Bài toán mới"
    now, conv_id = _utc_now_iso(), f"conv_{uuid.uuid4().hex[:12]}"
    state_str = json.dumps(state or {}, ensure_ascii=False)

    with repo.atomic_transaction() as (_, cur):
        if not cur.execute("SELECT 1 FROM gauss_topics WHERE id = ? AND account_id = ?", (topic_id, acc_id)).fetchone():
            return None
        cur.execute(
            "INSERT INTO gauss_conversations (id, account_id, topic_id, title, state_json, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (conv_id, acc_id, topic_id, clean_title, state_str, now, now),
        )
        cur.execute("UPDATE gauss_topics SET updated_at = ? WHERE id = ? AND account_id = ?", (now, topic_id, acc_id))
        row = cur.execute(CONV_JOIN_SELECT, (conv_id, acc_id)).fetchone()
    return conv_row_to_dict(row) if row else None


def update_gauss_conversation_sql(
    repo,
    acc_id: str,
    conv_id: str,
    *,
    title: Optional[str] = None,
    topic_id: Optional[str] = None,
    state: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Cập nhật tiêu đề, chuyển chủ đề `topic_id`, hoặc lưu `state_json` (chống IDOR 2 chiều)."""
    now = _utc_now_iso()
    with repo.atomic_transaction() as (_, cur):
        existing = cur.execute(
            "SELECT id, topic_id, title, state_json FROM gauss_conversations WHERE id = ? AND account_id = ?",
            (conv_id, acc_id),
        ).fetchone()
        if not existing:
            return None

        new_topic_id = existing["topic_id"]
        if topic_id is not None and topic_id.strip():
            cand_tid = topic_id.strip()
            if not cur.execute("SELECT 1 FROM gauss_topics WHERE id = ? AND account_id = ?", (cand_tid, acc_id)).fetchone():
                return None
            new_topic_id = cand_tid

        new_title = title.strip()[:120] if isinstance(title, str) and title.strip() else existing["title"]
        new_state_json = json.dumps(state, ensure_ascii=False) if state is not None else existing["state_json"]
        cur.execute(
            "UPDATE gauss_conversations SET topic_id = ?, title = ?, state_json = ?, updated_at = ? "
            "WHERE id = ? AND account_id = ?",
            (new_topic_id, new_title, new_state_json, now, conv_id, acc_id),
        )
        cur.execute("UPDATE gauss_topics SET updated_at = ? WHERE id = ? AND account_id = ?", (now, new_topic_id, acc_id))
        row = cur.execute(CONV_JOIN_SELECT, (conv_id, acc_id)).fetchone()
    return conv_row_to_dict(row) if row else None


def delete_gauss_conversation_sql(repo, acc_id: str, conv_id: str) -> bool:
    """Xóa 1 bài toán, bắt buộc kiểm tra `account_id`."""
    with repo.atomic_transaction() as (_, cur):
        cur.execute("DELETE FROM gauss_conversations WHERE id = ? AND account_id = ?", (conv_id, acc_id))
        return cur.rowcount > 0


__all__ = [
    "ALLOWED_TOPIC_COLORS",
    "DEFAULT_UNCATEGORIZED_TOPIC",
    "FREE_SUBJECT_KEY",
    "FREE_SUBJECT_NAME",
    "account_owns_realm_sql",
    "build_gauss_tree_sql",
    "create_gauss_conversation_sql",
    "create_gauss_topic_sql",
    "delete_gauss_conversation_sql",
    "delete_gauss_topic_sql",
    "ensure_gauss_studio_schema",
    "find_or_create_gauss_topic_sql",
    "get_gauss_conversation_sql",
    "get_gauss_topic_sql",
    "list_gauss_topics_sql",
    "update_gauss_conversation_sql",
    "update_gauss_topic_sql",
]
