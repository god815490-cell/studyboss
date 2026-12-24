"""Pure-Python Turso Cloud SQLite (libSQL Hrana HTTP /v2/pipeline) drop-in adapter.

Tương thích hoàn toàn giao diện sqlite3.Connection / Cursor / Row mà không cần thư viện C mở rộng,
dùng HTTP/1.1 Keep-Alive connection pool + Pipeline Batching cho tốc độ siêu nhanh trên Vercel Serverless.
"""

import base64
import http.client
import json
import logging
import os
import re
import sqlite3
import ssl
import threading
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import urlparse

logger = logging.getLogger("studyboss.turso")

_IGNORED_PRAGMA_RE = re.compile(
    r"^\s*PRAGMA\s+(?:journal_mode|busy_timeout|synchronous|wal_checkpoint)\b",
    re.IGNORECASE,
)

_SSL_CONTEXT = ssl.create_default_context()
_THREAD_HTTP_POOL = threading.local()
_BATCH_CHUNK_SIZE = 120


def _normalize_pipeline_url(raw_url: str) -> str:
    url = (raw_url or "").strip().rstrip("/")
    if url.startswith("libsql://"):
        url = "https://" + url[len("libsql://"):]
    elif url.startswith("wss://"):
        url = "https://" + url[len("wss://"):]
    elif url.startswith("ws://"):
        url = "http://" + url[len("ws://"):]
    if url.endswith("/v2/pipeline"):
        return url
    return url + "/v2/pipeline"


def _get_pooled_http_conn(scheme: str, host: str, port: Optional[int], timeout: float) -> http.client.HTTPConnection:
    cache: Dict[Tuple[str, str, Optional[int]], http.client.HTTPConnection] = getattr(_THREAD_HTTP_POOL, "conns", None)
    if cache is None:
        cache = {}
        _THREAD_HTTP_POOL.conns = cache
    key = (scheme, host, port)
    conn = cache.get(key)
    if conn is not None:
        conn.timeout = timeout
        return conn
    if scheme == "https":
        conn = http.client.HTTPSConnection(host, port=port, timeout=timeout, context=_SSL_CONTEXT)
    else:
        conn = http.client.HTTPConnection(host, port=port, timeout=timeout)
    cache[key] = conn
    return conn


def _drop_pooled_http_conn(scheme: str, host: str, port: Optional[int]) -> None:
    cache = getattr(_THREAD_HTTP_POOL, "conns", None)
    if not cache:
        return
    conn = cache.pop((scheme, host, port), None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


def _encode_arg(val: Any) -> Dict[str, Any]:
    if val is None:
        return {"type": "null"}
    if isinstance(val, bool):
        return {"type": "integer", "value": "1" if val else "0"}
    if isinstance(val, int):
        return {"type": "integer", "value": str(val)}
    if isinstance(val, float):
        return {"type": "float", "value": val}
    if isinstance(val, (bytes, bytearray, memoryview)):
        return {"type": "blob", "base64": base64.b64encode(bytes(val)).decode("ascii")}
    return {"type": "text", "value": str(val)}


def _decode_cell(cell: Dict[str, Any]) -> Any:
    if not isinstance(cell, dict):
        return cell
    ctype = cell.get("type")
    if ctype == "null":
        return None
    if ctype == "integer":
        return int(cell.get("value", 0))
    if ctype == "float":
        return float(cell.get("value", 0.0))
    if ctype == "blob":
        return base64.b64decode(cell.get("base64", ""))
    return cell.get("value", "")


class TursoRow:
    """Drop-in thay thế sqlite3.Row: hỗ trợ row['col'], row[0], dict(row), row.keys(), iter(row)."""

    __slots__ = ("_cols", "_vals", "_index")

    def __init__(self, cols: List[str], vals: List[Any]):
        self._cols = cols
        self._vals = vals
        self._index = {name: i for i, name in enumerate(cols)}

    def keys(self) -> List[str]:
        return list(self._cols)

    def __len__(self) -> int:
        return len(self._vals)

    def __iter__(self):
        return iter(self._vals)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._vals[key]
        if isinstance(key, slice):
            return tuple(self._vals[key])
        if key in self._index:
            return self._vals[self._index[key]]
        raise KeyError(f"No item with that key: {key!r}")

    def __contains__(self, item) -> bool:
        return item in self._vals

    def __repr__(self) -> str:
        return f"TursoRow({dict(zip(self._cols, self._vals))!r})"


class TursoCursor:
    """Drop-in thay thế sqlite3.Cursor gửi truy vấn qua TursoConnection."""

    def __init__(self, conn: "TursoConnection"):
        self._conn = conn
        self._rows: List[TursoRow] = []
        self._pos = 0
        self.lastrowid: Optional[int] = None
        self.rowcount: int = -1
        self.description: Optional[List[Tuple[str, None, None, None, None, None, None]]] = None

    def execute(self, sql: str, parameters: Sequence[Any] = ()) -> "TursoCursor":
        clean_sql = (sql or "").strip()
        if not clean_sql or _IGNORED_PRAGMA_RE.match(clean_sql):
            self._rows = []
            self._pos = 0
            self.rowcount = 0
            return self

        upper = clean_sql.upper()
        is_begin = upper.startswith("BEGIN")
        if upper.startswith("ROLLBACK"):
            self._conn._batch_reqs.clear()
            self._conn.in_transaction = False
        elif upper.startswith("COMMIT"):
            self._conn.flush_batch()
            self._conn.in_transaction = False

        if self._conn._batch_mode and self._is_batchable_write(upper):
            self._conn._enqueue_batch(self._make_stmt_req(clean_sql, parameters))
            self._rows = []
            self._pos = 0
            self.rowcount = 1
            return self

        if self._conn._batch_reqs:
            self._conn.flush_batch()
        res = self._conn._send_pipeline([self._make_stmt_req(clean_sql, parameters)])[0]
        if is_begin:
            self._conn.in_transaction = True
        self._apply_result(res)
        return self

    @staticmethod
    def _is_batchable_write(upper_sql: str) -> bool:
        return upper_sql.startswith(("INSERT ", "UPDATE ", "DELETE ", "CREATE ", "ALTER ", "DROP ")) and "RETURNING " not in upper_sql

    def executemany(self, sql: str, seq_of_parameters: Iterable[Sequence[Any]]) -> "TursoCursor":
        clean_sql = (sql or "").strip()
        if not clean_sql or _IGNORED_PRAGMA_RE.match(clean_sql):
            return self
        reqs = [self._make_stmt_req(clean_sql, params) for params in seq_of_parameters]
        if not reqs:
            return self
        if self._conn._batch_mode and self._is_batchable_write(clean_sql.upper()):
            for r in reqs:
                self._conn._enqueue_batch(r)
            self._rows = []
            self._pos = 0
            self.rowcount = len(reqs)
            return self
        if self._conn._batch_reqs:
            self._conn.flush_batch()
        total_affected = 0
        for i in range(0, len(reqs), _BATCH_CHUNK_SIZE):
            batch_res = self._conn._send_pipeline(reqs[i : i + _BATCH_CHUNK_SIZE])
            for r in batch_res:
                total_affected += int(r.get("affected_row_count") or 0)
                if r.get("last_insert_rowid") is not None:
                    self.lastrowid = int(r["last_insert_rowid"])
        self._rows = []
        self._pos = 0
        self.rowcount = total_affected
        return self

    def executescript(self, sql_script: str) -> "TursoCursor":
        """Tách các câu lệnh DDL/DML theo dấu ';' (bỏ comment/PRAGMA cục bộ) và chạy theo batch pipeline."""
        statements: List[str] = []
        buf: List[str] = []
        for line in (sql_script or "").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("--"):
                continue
            buf.append(line)
            if stripped.endswith(";"):
                stmt = "\n".join(buf).strip()
                buf = []
                if stmt and not _IGNORED_PRAGMA_RE.match(stmt):
                    statements.append(stmt)
        if buf:
            stmt = "\n".join(buf).strip()
            if stmt and not _IGNORED_PRAGMA_RE.match(stmt):
                statements.append(stmt)
        reqs = [{"type": "execute", "stmt": {"sql": s}} for s in statements]
        for i in range(0, len(reqs), _BATCH_CHUNK_SIZE):
            self._conn._send_pipeline(reqs[i : i + _BATCH_CHUNK_SIZE])
        self._rows = []
        self._pos = 0
        return self

    @staticmethod
    def _make_stmt_req(sql: str, parameters: Sequence[Any]) -> Dict[str, Any]:
        stmt: Dict[str, Any] = {"sql": sql}
        if parameters:
            stmt["args"] = [_encode_arg(p) for p in parameters]
        return {"type": "execute", "stmt": stmt}

    def _apply_result(self, result: Dict[str, Any]) -> None:
        cols_meta = result.get("cols") or []
        col_names = [str(c.get("name") or f"col_{i}") for i, c in enumerate(cols_meta)]
        self.description = [(name, None, None, None, None, None, None) for name in col_names] if col_names else None
        raw_rows = result.get("rows") or []
        self._rows = [TursoRow(col_names, [_decode_cell(cell) for cell in r]) for r in raw_rows]
        self._pos = 0
        self.rowcount = int(result.get("affected_row_count") or 0)
        lir = result.get("last_insert_rowid")
        self.lastrowid = int(lir) if lir is not None else None

    def fetchone(self) -> Optional[TursoRow]:
        if self._pos >= len(self._rows):
            return None
        row = self._rows[self._pos]
        self._pos += 1
        return row

    def fetchall(self) -> List[TursoRow]:
        out = self._rows[self._pos :]
        self._pos = len(self._rows)
        return out

    def close(self) -> None:
        self._rows = []


class TursoConnection:
    """Drop-in thay thế sqlite3.Connection giữ phiên Hrana baton + HTTP/1.1 Keep-Alive pool."""

    def __init__(
        self,
        database_url: str,
        auth_token: str,
        timeout: float = 10.0,
        init_pragmas: Optional[Sequence[str]] = None,
    ):
        self._base_pipeline_url = _normalize_pipeline_url(database_url)
        self._active_url = self._base_pipeline_url
        self._auth_token = (auth_token or "").strip()
        self._timeout = float(timeout)
        self._baton: Optional[str] = None
        self.in_transaction: bool = False
        self.row_factory: Any = None
        self._closed = False
        self._batch_mode: bool = False
        self._batch_reqs: List[Dict[str, Any]] = []
        self._pending_init_sql: List[str] = [s.strip() for s in (init_pragmas or ()) if s and s.strip()]

    def begin_batch(self) -> None:
        self._batch_mode = True

    def _enqueue_batch(self, req: Dict[str, Any]) -> None:
        self._batch_reqs.append(req)
        if len(self._batch_reqs) >= _BATCH_CHUNK_SIZE:
            self.flush_batch()

    def flush_batch(self) -> None:
        if not self._batch_reqs:
            return
        pending = self._batch_reqs
        self._batch_reqs = []
        for i in range(0, len(pending), _BATCH_CHUNK_SIZE):
            self._send_pipeline(pending[i : i + _BATCH_CHUNK_SIZE])

    def end_batch(self) -> None:
        try:
            self.flush_batch()
        finally:
            self._batch_mode = False

    def abort_batch(self) -> None:
        self._batch_reqs.clear()
        self._batch_mode = False

    def cursor(self) -> TursoCursor:
        return TursoCursor(self)

    def execute(self, sql: str, parameters: Sequence[Any] = ()) -> TursoCursor:
        cur = self.cursor()
        cur.execute(sql, parameters)
        return cur

    def executemany(self, sql: str, seq_of_parameters: Iterable[Sequence[Any]]) -> TursoCursor:
        cur = self.cursor()
        cur.executemany(sql, seq_of_parameters)
        return cur

    def commit(self) -> None:
        self.flush_batch()
        if self.in_transaction:
            self.execute("COMMIT")

    def rollback(self) -> None:
        self._batch_reqs.clear()
        if self.in_transaction:
            self.execute("ROLLBACK")

    def close(self) -> None:
        if self._closed:
            return
        try:
            self.flush_batch()
        except Exception:
            pass
        self._closed = True
        if self._baton:
            try:
                self._http_post({"baton": self._baton, "requests": [{"type": "close"}]}, timeout=3.0)
            except Exception:
                pass
            self._baton = None

    def _http_post(self, payload: Dict[str, Any], timeout: Optional[float] = None) -> Dict[str, Any]:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        parsed = urlparse(self._active_url)
        scheme = parsed.scheme or "https"
        host = parsed.hostname or ""
        port = parsed.port
        path = parsed.path or "/v2/pipeline"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        headers = {
            "Authorization": f"Bearer {self._auth_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Connection": "keep-alive",
            "User-Agent": "StudyBoss/3.1",
        }
        eff_timeout = float(timeout if timeout is not None else self._timeout)

        last_exc: Optional[Exception] = None
        for attempt in range(2):
            conn = _get_pooled_http_conn(scheme, host, port, eff_timeout)
            try:
                conn.request("POST", path, body=body, headers=headers)
                resp = conn.getresponse()
                raw = resp.read()
                if resp.status >= 400:
                    err_text = raw.decode("utf-8", errors="ignore")[:300]
                    raise sqlite3.OperationalError(f"Turso HTTP {resp.status}: {err_text or resp.reason}")
                return json.loads(raw.decode("utf-8"))
            except sqlite3.OperationalError:
                raise
            except (http.client.HTTPException, BrokenPipeError, ConnectionResetError, OSError) as exc:
                _drop_pooled_http_conn(scheme, host, port)
                last_exc = exc
                if attempt == 0:
                    continue
                raise sqlite3.OperationalError(f"Turso connection error: {exc}") from exc
            except Exception as exc:
                _drop_pooled_http_conn(scheme, host, port)
                raise sqlite3.OperationalError(f"Turso connection error: {exc}") from exc
        raise sqlite3.OperationalError(f"Turso connection error: {last_exc}")

    def _send_pipeline(self, requests: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        prefix_count = 0
        send_reqs = requests
        saved_init: List[str] = []
        if self._pending_init_sql:
            saved_init = list(self._pending_init_sql)
            prefix = [{"type": "execute", "stmt": {"sql": s}} for s in saved_init]
            self._pending_init_sql = []
            prefix_count = len(prefix)
            send_reqs = prefix + list(requests)

        payload: Dict[str, Any] = {"requests": send_reqs}
        if self._baton is not None:
            payload["baton"] = self._baton

        try:
            data = self._http_post(payload)
        except Exception:
            if saved_init:
                self._pending_init_sql = saved_init + self._pending_init_sql
            raise
        if data.get("base_url"):
            self._active_url = _normalize_pipeline_url(str(data["base_url"]))
        self._baton = data.get("baton")

        outputs: List[Dict[str, Any]] = []
        for idx, item in enumerate(data.get("results") or []):
            if item.get("type") == "error":
                err_obj = item.get("error") or {}
                msg = str(err_obj.get("message") or "Turso SQL error")
                low = msg.lower()
                if any(k in low for k in ("unique constraint", "foreign key constraint", "not null constraint", "constraint failed")):
                    raise sqlite3.IntegrityError(msg)
                raise sqlite3.OperationalError(msg)
            if idx < prefix_count:
                continue
            resp = item.get("response") or {}
            outputs.append(resp.get("result") or {})
        return outputs


def get_turso_credentials() -> Tuple[str, str]:
    url = (os.environ.get("TURSO_DATABASE_URL") or "").strip()
    token = (os.environ.get("TURSO_AUTH_TOKEN") or "").strip()
    return url, token
