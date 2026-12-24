"""SQLite & Turso Cloud (libSQL) connection management (WAL mode, RLock + BEGIN IMMEDIATE)."""

import hashlib
import os
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from repositories.sqlite.turso_adapter import TursoConnection, get_turso_credentials

DEFAULT_DB_FILE = Path(__file__).resolve().parent.parent.parent / "studyboss.db"
SCHEMA_VERSION = "3.1_thesis_final"
DEMO_DEFAULT_PASSWORD = os.environ.get("DEMO_SEED_PASSWORD", "studyboss123")


def resolve_db_path() -> str:
    """Ưu tiên STUDYBOSS_DB_PATH (test/local); nếu có TURSO_DATABASE_URL + TOKEN -> dùng Turso Cloud; Vercel không có Turso -> /tmp/studyboss.db."""
    env_path = os.environ.get("STUDYBOSS_DB_PATH", "").strip()
    if env_path:
        return env_path
    turso_url, turso_token = get_turso_credentials()
    if turso_url and turso_token:
        return turso_url
    if os.environ.get("VERCEL"):
        return "/tmp/studyboss.db"
    return str(DEFAULT_DB_FILE)


class SqliteConnectionMixin:
    """Quản lý kết nối SQLite cục bộ hoặc Turso Cloud SQLite (libSQL HTTP) hoàn toàn trong suốt."""

    db_path: str
    _is_memory: bool
    _is_turso: bool
    _turso_token: str
    _lock: threading.RLock
    _mem_conn: Optional[sqlite3.Connection]
    _cached_session_secret: Optional[str]

    def _init_connection_state(self, db_path: Optional[Path | str] = None) -> None:
        self.db_path = str(db_path if db_path is not None else resolve_db_path())
        self._is_memory = self.db_path == ":memory:"
        self._is_turso = self.db_path.startswith(("libsql://", "https://", "http://"))
        _, self._turso_token = get_turso_credentials()
        if not self._is_memory and not self._is_turso:
            parent_dir = Path(self.db_path).resolve().parent
            parent_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._mem_conn = None
        self._cached_session_secret = None
        self._schema_initialized = False

    def get_conn(self) -> sqlite3.Connection:
        if self._is_turso:
            conn = TursoConnection(self.db_path, self._turso_token, init_pragmas=("PRAGMA foreign_keys=ON;",))
            return conn  # type: ignore[return-value]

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
        """Gộp toàn bộ WAL vào file DB chính khi tắt server (bỏ qua nếu dùng :memory: hoặc Turso Cloud)."""
        if self._is_memory or self._is_turso:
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
                if hasattr(conn, "flush_batch"):
                    conn.flush_batch()
                cur.execute("COMMIT")
            except Exception:
                if hasattr(conn, "end_batch"):
                    conn._batch_reqs.clear()
                    conn._batch_mode = False
                if conn.in_transaction:
                    cur.execute("ROLLBACK")
                raise
            finally:
                self._close_conn(conn)

    def get_app_meta_value(self, key: str) -> str:
        conn = self.get_conn()
        try:
            row = conn.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if (row and row["value"]) else ""
        except Exception:
            return ""
        finally:
            self._close_conn(conn)

    def set_app_meta_value(self, key: str, value: str) -> None:
        with self.atomic_transaction() as (_, cur):
            cur.execute("INSERT OR REPLACE INTO app_meta (key, value) VALUES (?, ?)", (key, value))

    def ping_db(self) -> dict:
        t0 = time.monotonic()
        backend = "turso" if self._is_turso else ("memory" if self._is_memory else "sqlite")
        conn = None
        try:
            conn = self.get_conn()
            row = conn.execute("SELECT 1 AS ok").fetchone()
            return {
                "ok": bool(row and row["ok"] == 1),
                "backend": backend,
                "schema_initialized": bool(getattr(self, "_schema_initialized", False)),
                "latency_ms": round((time.monotonic() - t0) * 1000, 1),
            }
        except Exception as exc:
            return {
                "ok": False,
                "backend": backend,
                "schema_initialized": bool(getattr(self, "_schema_initialized", False)),
                "latency_ms": round((time.monotonic() - t0) * 1000, 1),
                "error": str(exc)[:220],
            }
        finally:
            if conn is not None:
                try:
                    self._close_conn(conn)
                except Exception:
                    pass

    def get_session_secret(self) -> str:
        env_sec = os.environ.get("SESSION_SECRET", "").strip()
        if env_sec:
            return env_sec
        if self._cached_session_secret:
            return self._cached_session_secret
        val = self.get_app_meta_value("session_secret")
        if val:
            self._cached_session_secret = val
            return self._cached_session_secret
        if os.environ.get("VERCEL"):
            # Không cache vĩnh viễn fallback nếu DB tạm lỗi; kết hợp các biến môi trường sẵn có
            seed = "|".join([
                os.environ.get("TURSO_AUTH_TOKEN", ""),
                os.environ.get("GEMINI_API_KEY", ""),
                os.environ.get("VERCEL_PROJECT_ID", ""),
                "studyboss-vercel-session-v2",
            ])
            return hashlib.sha256(seed.encode("utf-8")).hexdigest()
        self._cached_session_secret = secrets.token_hex(32)
        return self._cached_session_secret
