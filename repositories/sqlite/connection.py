"""SQLite connection management (WAL mode, busy_timeout, RLock + BEGIN IMMEDIATE)."""

import hashlib
import os
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

DEFAULT_DB_FILE = Path(__file__).resolve().parent.parent.parent / "studyboss.db"
SCHEMA_VERSION = "3.1_thesis_final"
DEMO_DEFAULT_PASSWORD = os.environ.get("DEMO_SEED_PASSWORD", "studyboss123")


def resolve_db_path() -> str:
    """Đọc đường dẫn DB từ biến môi trường STUDYBOSS_DB_PATH (mặc định: studyboss.db; Vercel: /tmp/studyboss.db)."""
    env_path = os.environ.get("STUDYBOSS_DB_PATH", "").strip()
    if env_path:
        return env_path
    if os.environ.get("VERCEL"):
        return "/tmp/studyboss.db"
    return str(DEFAULT_DB_FILE)


class SqliteConnectionMixin:
    """Quản lý kết nối SQLite (hỗ trợ cả file DB với WAL mode lẫn ':memory:' cho Unit Test)."""

    db_path: str
    _is_memory: bool
    _lock: threading.RLock
    _mem_conn: Optional[sqlite3.Connection]
    _cached_session_secret: Optional[str]

    def _init_connection_state(self, db_path: Optional[Path | str] = None) -> None:
        self.db_path = str(db_path if db_path is not None else resolve_db_path())
        self._is_memory = self.db_path == ":memory:"
        if not self._is_memory:
            parent_dir = Path(self.db_path).resolve().parent
            parent_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._mem_conn = None
        self._cached_session_secret = None

    def get_conn(self) -> sqlite3.Connection:
        if self._is_memory:
            if self._mem_conn is None:
                conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
                conn.row_factory = sqlite3.Row
                conn.execute("PRAGMA foreign_keys=ON;")
                self._mem_conn = conn
            return self._mem_conn

        conn = sqlite3.connect(
            self.db_path,
            timeout=30.0,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=30000;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def wal_checkpoint_truncate(self) -> None:
        """Gộp toàn bộ WAL vào file DB chính khi tắt server (bỏ qua nếu dùng :memory:)."""
        if self._is_memory:
            return
        with self._lock:
            conn = self.get_conn()
            try:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            finally:
                self._close_conn(conn)

    def _close_conn(self, conn: sqlite3.Connection) -> None:
        if not self._is_memory:
            conn.close()

    @contextmanager
    def atomic_transaction(self):
        """Khóa RLock + BEGIN IMMEDIATE đảm bảo không bao giờ Lost Update hoặc race condition."""
        with self._lock:
            conn = self.get_conn()
            cur = conn.cursor()
            try:
                cur.execute("BEGIN IMMEDIATE")
                yield conn, cur
                cur.execute("COMMIT")
            except Exception:
                if conn.in_transaction:
                    cur.execute("ROLLBACK")
                raise
            finally:
                self._close_conn(conn)

    def get_session_secret(self) -> str:
        env_sec = os.environ.get("SESSION_SECRET", "").strip()
        if env_sec:
            return env_sec
        if os.environ.get("VERCEL"):
            seed = (os.environ.get("GEMINI_API_KEY", "") or "studyboss-default") + "|studyboss-vercel-session-v1"
            return hashlib.sha256(seed.encode("utf-8")).hexdigest()
        if self._cached_session_secret:
            return self._cached_session_secret
        conn = self.get_conn()
        try:
            row = conn.execute("SELECT value FROM app_meta WHERE key = 'session_secret'").fetchone()
            if row and row["value"]:
                self._cached_session_secret = row["value"]
                return self._cached_session_secret
        finally:
            self._close_conn(conn)
        self._cached_session_secret = secrets.token_hex(32)
        return self._cached_session_secret
