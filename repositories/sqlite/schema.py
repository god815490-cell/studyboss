"""DDL khởi tạo schema SQLite (WAL mode) và migration tương thích ngược cho DB hiện có."""

import json
import logging
import os
import secrets
import sqlite3
from pathlib import Path
from typing import Callable, Optional

from core.progression import calculate_level_progress, total_xp_from_level
from core.security import hash_password
from repositories.sqlite.connection import DEMO_DEFAULT_PASSWORD, SCHEMA_VERSION
from repositories.sqlite.gauss_studio_repo import ensure_gauss_studio_schema
from repositories.sqlite.seed_data import BLOOM_EXTRA_QUESTIONS, DEFAULT_RAID_LOGS, SHOP_CATALOG_SEED, STARTER_BOSSES, seed_account_world

logger = logging.getLogger("studyboss.sqlite_repo")

DDL_SCRIPT = """
PRAGMA foreign_keys=OFF;
DROP TABLE IF EXISTS activity_logs;
DROP TABLE IF EXISTS chat_messages;
DROP TABLE IF EXISTS account_adaptive;
DROP TABLE IF EXISTS account_quests;
DROP TABLE IF EXISTS schedule_events;
DROP TABLE IF EXISTS boss_progress;
DROP TABLE IF EXISTS flashcards;
DROP TABLE IF EXISTS questions;
DROP TABLE IF EXISTS realm_chunks;
DROP TABLE IF EXISTS realm_nodes;
DROP TABLE IF EXISTS realms;
DROP TABLE IF EXISTS raid_state;
DROP TABLE IF EXISTS shop_catalog;
DROP TABLE IF EXISTS account_states;
DROP TABLE IF EXISTS app_state;
DROP TABLE IF EXISTS boss_models;
DROP TABLE IF EXISTS accounts;
DROP TABLE IF EXISTS app_meta;
PRAGMA foreign_keys=ON;

CREATE TABLE app_meta (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE accounts (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    full_name TEXT NOT NULL,
    title TEXT,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    is_admin INTEGER DEFAULT 0,
    avatar_icon TEXT,
    theme_id TEXT DEFAULT 'night',
    frame_id TEXT DEFAULT 'frame_gold',
    level INTEGER DEFAULT 1,
    xp INTEGER DEFAULT 0,
    xp_next INTEGER DEFAULT 250,
    total_xp INTEGER DEFAULT 0,
    streak INTEGER DEFAULT 1,
    gold INTEGER DEFAULT 1000,
    freeze_count INTEGER DEFAULT 1,
    hearts INTEGER DEFAULT 5,
    max_hearts INTEGER DEFAULT 5,
    goal TEXT DEFAULT 'high_score',
    daily_minutes INTEGER DEFAULT 15,
    reminder_time TEXT DEFAULT '20:30',
    rpg_class TEXT DEFAULT 'Chiến binh',
    last_claimed_week TEXT DEFAULT '',
    raid_damage INTEGER DEFAULT 0,
    last_quest_reset_date TEXT DEFAULT '',
    active_mine_id INTEGER DEFAULT 0,
    inventory_json TEXT,
    last_active_date TEXT DEFAULT '',
    last_freeze_date TEXT DEFAULT ''
);

CREATE TABLE shop_catalog (
    id TEXT PRIMARY KEY,
    category TEXT,
    name TEXT,
    description TEXT,
    icon TEXT,
    price INTEGER,
    max_stack INTEGER,
    meta_value TEXT
);

CREATE TABLE realms (
    account_id TEXT NOT NULL,
    id TEXT NOT NULL,
    name TEXT NOT NULL,
    symbol TEXT,
    pages INTEGER DEFAULT 1,
    analyzed_pages INTEGER DEFAULT 1,
    was_truncated INTEGER DEFAULT 0,
    summary TEXT,
    ai_source TEXT,
    ai_warning TEXT DEFAULT '',
    confidence_band TEXT DEFAULT 'high',
    source_excerpt TEXT DEFAULT '',
    raw_excerpt TEXT DEFAULT '',
    created_at TEXT,
    PRIMARY KEY (account_id, id),
    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
);

CREATE TABLE realm_nodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    realm_id TEXT NOT NULL,
    num INTEGER NOT NULL,
    name TEXT,
    area TEXT,
    boss_id TEXT,
    boss_name TEXT,
    status TEXT DEFAULT 'locked',
    quiz_count INTEGER DEFAULT 10,
    fc_count INTEGER DEFAULT 8,
    accuracy INTEGER DEFAULT 0,
    quote TEXT,
    page_start INTEGER DEFAULT 1,
    page_end INTEGER DEFAULT 1,
    chapter_overview TEXT DEFAULT '',
    chapter_summary TEXT DEFAULT '',
    concepts_json TEXT DEFAULT '[]',
    formulas_json TEXT DEFAULT '[]',
    key_points_json TEXT DEFAULT '[]',
    pitfalls_json TEXT DEFAULT '[]',
    summary_citations_json TEXT DEFAULT '[]',
    summary_source TEXT DEFAULT '',
    summary_updated_at TEXT DEFAULT '',
    UNIQUE (account_id, realm_id, num),
    FOREIGN KEY (account_id, realm_id) REFERENCES realms(account_id, id) ON DELETE CASCADE
);

CREATE TABLE realm_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    realm_id TEXT NOT NULL,
    page_num INTEGER NOT NULL DEFAULT 1,
    chunk_index INTEGER NOT NULL DEFAULT 0,
    content TEXT NOT NULL,
    FOREIGN KEY (account_id, realm_id) REFERENCES realms(account_id, id) ON DELETE CASCADE
);

CREATE TABLE questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    realm_id TEXT NOT NULL,
    q_num INTEGER NOT NULL,
    node_num INTEGER DEFAULT 1,
    chapter TEXT,
    difficulty INTEGER DEFAULT 3,
    bloom_level TEXT DEFAULT 'understand',
    question TEXT NOT NULL,
    options_json TEXT NOT NULL,
    correct INTEGER NOT NULL,
    explanation TEXT,
    source_excerpt TEXT DEFAULT '',
    source_page INTEGER DEFAULT 0,
    confidence_score REAL DEFAULT 0.85,
    confidence_level TEXT DEFAULT 'high',
    ai_source TEXT DEFAULT '',
    solved INTEGER DEFAULT 0,
    wrong_attempts INTEGER DEFAULT 0,
    UNIQUE (account_id, realm_id, q_num),
    FOREIGN KEY (account_id, realm_id) REFERENCES realms(account_id, id) ON DELETE CASCADE
);

CREATE TABLE flashcards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    realm_id TEXT NOT NULL,
    fc_num INTEGER NOT NULL,
    tag TEXT,
    front TEXT NOT NULL,
    prompt TEXT,
    back TEXT NOT NULL,
    ai_source TEXT DEFAULT '',
    confidence_band TEXT DEFAULT 'high',
    source_excerpt TEXT DEFAULT '',
    next_review_date TEXT DEFAULT '',
    UNIQUE (account_id, realm_id, fc_num),
    FOREIGN KEY (account_id, realm_id) REFERENCES realms(account_id, id) ON DELETE CASCADE
);

CREATE TABLE boss_progress (
    account_id TEXT NOT NULL,
    boss_id TEXT NOT NULL,
    name TEXT,
    chapter_label TEXT,
    realm_id TEXT,
    hp INTEGER,
    max_hp INTEGER,
    weakness TEXT,
    quote TEXT,
    svg_type TEXT,
    accent_color TEXT,
    reward_xp INTEGER,
    reward_gold INTEGER,
    defeated INTEGER DEFAULT 0,
    phase2_matched_json TEXT DEFAULT '[]',
    PRIMARY KEY (account_id, boss_id),
    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
);

CREATE TABLE schedule_events (
    account_id TEXT NOT NULL,
    id TEXT NOT NULL,
    day_index INTEGER NOT NULL,
    time_str TEXT,
    title TEXT NOT NULL,
    sub TEXT,
    ev_type TEXT DEFAULT 'quiz',
    done INTEGER DEFAULT 0,
    rewarded INTEGER DEFAULT 0,
    PRIMARY KEY (account_id, id),
    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
);

CREATE TABLE account_quests (
    account_id TEXT NOT NULL,
    quest_id TEXT NOT NULL,
    title TEXT,
    sub TEXT DEFAULT '',
    reward INTEGER,
    reward_type TEXT,
    progress INTEGER DEFAULT 0,
    target INTEGER DEFAULT 1,
    done INTEGER DEFAULT 0,
    claimed INTEGER DEFAULT 0,
    PRIMARY KEY (account_id, quest_id),
    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
);

CREATE TABLE account_adaptive (
    account_id TEXT PRIMARY KEY,
    difficulty INTEGER DEFAULT 3,
    streak_correct INTEGER DEFAULT 0,
    streak_wrong INTEGER DEFAULT 0,
    history_json TEXT DEFAULT '[]',
    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
);

CREATE TABLE chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    realm_id TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL,
    text TEXT NOT NULL,
    formula_json TEXT DEFAULT '[]',
    citations_json TEXT NOT NULL DEFAULT '[]',
    ai_source TEXT DEFAULT '',
    confidence_band TEXT DEFAULT 'medium',
    source_excerpt TEXT DEFAULT '',
    created_at TEXT,
    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
);

CREATE TABLE activity_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    log_date TEXT NOT NULL,
    event_type TEXT NOT NULL,
    xp_earned INTEGER DEFAULT 0,
    gold_earned INTEGER DEFAULT 0,
    is_correct INTEGER,
    meta_text TEXT DEFAULT '',
    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
);

CREATE TABLE raid_state (
    id TEXT PRIMARY KEY,
    hp INTEGER,
    max_hp INTEGER,
    round_id TEXT NOT NULL DEFAULT 'round-1',
    logs_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_accounts_total_xp ON accounts(total_xp DESC);
CREATE INDEX IF NOT EXISTS idx_activity_acc_date ON activity_logs(account_id, log_date);
CREATE INDEX IF NOT EXISTS idx_questions_acc_realm_wrong ON questions(account_id, realm_id, wrong_attempts);
CREATE INDEX IF NOT EXISTS idx_flashcards_acc_realm_due ON flashcards(account_id, realm_id, next_review_date);
CREATE INDEX IF NOT EXISTS idx_chat_acc_id ON chat_messages(account_id, id);
CREATE INDEX IF NOT EXISTS idx_chat_acc_realm_id ON chat_messages(account_id, realm_id, id);
CREATE INDEX IF NOT EXISTS idx_schedule_acc_day ON schedule_events(account_id, day_index);
CREATE INDEX IF NOT EXISTS idx_realm_chunks_acc_realm ON realm_chunks(account_id, realm_id, page_num, chunk_index);
"""


def _ensure_column(cur: sqlite3.Cursor, table: str, col: str, ddl_type: str) -> None:
    existing = {r["name"] for r in cur.execute(f"PRAGMA table_info({table})").fetchall()}
    if col not in existing:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl_type}")


def run_safe_migrations(cur: sqlite3.Cursor) -> None:
    """Bổ sung cột & index an toàn trên DB đã tồn tại mà không xóa dữ liệu cũ."""
    migrations = (
        ("accounts", "last_active_date", "TEXT DEFAULT ''"), ("accounts", "last_freeze_date", "TEXT DEFAULT ''"),
        ("realms", "confidence_band", "TEXT DEFAULT 'high'"), ("realms", "source_excerpt", "TEXT DEFAULT ''"),
        ("realm_nodes", "page_start", "INTEGER DEFAULT 1"), ("realm_nodes", "page_end", "INTEGER DEFAULT 1"),
        ("realm_nodes", "chapter_overview", "TEXT DEFAULT ''"), ("realm_nodes", "chapter_summary", "TEXT DEFAULT ''"),
        ("realm_nodes", "concepts_json", "TEXT DEFAULT '[]'"), ("realm_nodes", "formulas_json", "TEXT DEFAULT '[]'"),
        ("realm_nodes", "key_points_json", "TEXT DEFAULT '[]'"), ("realm_nodes", "pitfalls_json", "TEXT DEFAULT '[]'"),
        ("realm_nodes", "summary_citations_json", "TEXT DEFAULT '[]'"), ("realm_nodes", "summary_source", "TEXT DEFAULT ''"),
        ("realm_nodes", "summary_updated_at", "TEXT DEFAULT ''"), ("questions", "node_num", "INTEGER DEFAULT 1"),
        ("questions", "difficulty", "INTEGER DEFAULT 3"), ("questions", "bloom_level", "TEXT DEFAULT 'understand'"),
        ("questions", "source_excerpt", "TEXT DEFAULT ''"), ("questions", "source_page", "INTEGER DEFAULT 0"),
        ("questions", "confidence_score", "REAL DEFAULT 0.85"), ("questions", "confidence_level", "TEXT DEFAULT 'high'"),
        ("questions", "ai_source", "TEXT DEFAULT ''"), ("flashcards", "ai_source", "TEXT DEFAULT ''"),
        ("flashcards", "confidence_band", "TEXT DEFAULT 'high'"), ("flashcards", "source_excerpt", "TEXT DEFAULT ''"),
        ("chat_messages", "realm_id", "TEXT NOT NULL DEFAULT ''"), ("chat_messages", "citations_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("chat_messages", "ai_source", "TEXT DEFAULT ''"), ("chat_messages", "confidence_band", "TEXT DEFAULT 'medium'"),
        ("chat_messages", "source_excerpt", "TEXT DEFAULT ''"),
    )
    for tbl, col, ddl in migrations:
        _ensure_column(cur, tbl, col, ddl)

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS realm_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT NOT NULL,
            realm_id TEXT NOT NULL,
            page_num INTEGER NOT NULL DEFAULT 1,
            chunk_index INTEGER NOT NULL DEFAULT 0,
            content TEXT NOT NULL,
            FOREIGN KEY (account_id, realm_id) REFERENCES realms(account_id, id) ON DELETE CASCADE
        )
        """
    )
    for idx_sql in (
        "CREATE INDEX IF NOT EXISTS idx_accounts_total_xp ON accounts(total_xp DESC)",
        "CREATE INDEX IF NOT EXISTS idx_activity_acc_date ON activity_logs(account_id, log_date)",
        "CREATE INDEX IF NOT EXISTS idx_questions_acc_realm_wrong ON questions(account_id, realm_id, wrong_attempts)",
        "CREATE INDEX IF NOT EXISTS idx_flashcards_acc_realm_due ON flashcards(account_id, realm_id, next_review_date)",
        "CREATE INDEX IF NOT EXISTS idx_chat_acc_id ON chat_messages(account_id, id)",
        "CREATE INDEX IF NOT EXISTS idx_chat_acc_realm_id ON chat_messages(account_id, realm_id, id)",
        "CREATE INDEX IF NOT EXISTS idx_schedule_acc_day ON schedule_events(account_id, day_index)",
        "CREATE INDEX IF NOT EXISTS idx_realm_chunks_acc_realm ON realm_chunks(account_id, realm_id, page_num, chunk_index)",
        "CREATE INDEX IF NOT EXISTS idx_accounts_email_lower ON accounts(LOWER(email))",
        "CREATE INDEX IF NOT EXISTS idx_activity_acc_type_meta ON activity_logs(account_id, event_type, meta_text)",
    ):
        cur.execute(idx_sql)
    ensure_gauss_studio_schema(cur)


def init_sqlite_schema(repo, force_reset: bool = False) -> None:
    """Khởi tạo hoặc nâng cấp schema SQLite cho SqliteDataRepository."""
    with repo._lock:
        if force_reset:
            if repo._is_memory and repo._mem_conn is not None:
                repo._mem_conn.close()
                repo._mem_conn = None
            elif not repo._is_memory:
                db_p = Path(repo.db_path)
                if db_p.exists():
                    db_p.unlink()
                for suffix in ("-wal", "-shm"):
                    aux = Path(repo.db_path + suffix)
                    if aux.exists():
                        aux.unlink()
            repo._cached_session_secret = None

        conn = repo.get_conn()
        if not repo._is_memory:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
        cur = conn.cursor()

        needs_rebuild = False
        try:
            row = cur.execute("SELECT value FROM app_meta WHERE key = 'schema_version'").fetchone()
            if not row or row["value"] != SCHEMA_VERSION:
                needs_rebuild = True
        except Exception as exc:
            logger.warning("Không đọc được app_meta.schema_version (%s); tiến hành khởi tạo mới schema.", exc)
            needs_rebuild = True

        if needs_rebuild:
            logger.info("Khởi tạo cơ sở dữ liệu StudyBoss chuẩn hóa phiên bản %s...", SCHEMA_VERSION)
            cur.executescript(DDL_SCRIPT)
            cur.execute("CREATE INDEX IF NOT EXISTS idx_accounts_email_lower ON accounts(LOWER(email))")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_activity_acc_type_meta ON activity_logs(account_id, event_type, meta_text)")

            session_sec = os.environ.get("SESSION_SECRET", "").strip() or secrets.token_hex(32)
            repo._cached_session_secret = session_sec
            cur.execute("INSERT INTO app_meta VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
            cur.execute("INSERT INTO app_meta VALUES ('session_secret', ?)", (session_sec,))

            demo_hash = hash_password(DEMO_DEFAULT_PASSWORD)
            inv_guest = json.dumps({"owned": {"heal": 3, "fifty": 4, "skip": 2, "freeze": 1, "av_knight": 1, "th_night": 1, "th_sunset": 1, "fr_gold": 1}, "equipped": {"avatar": "av_knight", "theme": "th_night", "frame": "fr_gold"}})
            inv_peter = json.dumps({"owned": {"heal": 3, "fifty": 5, "skip": 2, "freeze": 2, "av_knight": 1, "th_night": 1, "fr_gold": 1}, "equipped": {"avatar": "av_knight", "theme": "th_night", "frame": "fr_gold"}})
            inv_linh = json.dumps({"owned": {"heal": 4, "fifty": 4, "skip": 1, "freeze": 1, "av_knight": 1, "av_mage": 1, "th_night": 1, "fr_gold": 1, "fr_ice": 1}, "equipped": {"avatar": "av_mage", "theme": "th_night", "frame": "fr_ice"}})
            inv_minh = json.dumps({"owned": {"heal": 5, "fifty": 6, "skip": 3, "freeze": 2, "av_knight": 1, "av_dragon": 1, "th_night": 1, "fr_gold": 1, "fr_fire": 1}, "equipped": {"avatar": "av_dragon", "theme": "th_night", "frame": "fr_fire"}})
            inv_an = json.dumps({"owned": {"heal": 2, "fifty": 3, "skip": 1, "freeze": 1, "av_knight": 1, "th_night": 1, "fr_gold": 1}, "equipped": {"avatar": "av_knight", "theme": "th_night", "frame": "fr_gold"}})

            seed_accounts = [
                ("guest", "Học viên", "Học viên Trải nghiệm", "Tân Binh Học Thuật", "guest@studyboss.vn", demo_hash, 0, "🎓", "night", "frame_gold", 5, 450, 3, 950, 1, 5, 5, "high_score", 15, "20:30", "Chiến binh", "", 3200, inv_guest),
                ("peter", "Peter", "Peter Mai", "Quản trị · Hiệp sĩ Giải tích", "peter@studyboss.vn", demo_hash, 1, "P", "night", "frame_gold", 12, 2840, 12, 1850, 2, 4, 5, "high_score", 15, "20:30", "Chiến binh", "", 12400, inv_peter),
                ("linh", "Linh", "Linh Nguyễn", "Đại Pháp Sư Đạo Hàm", "linh@studyboss.vn", demo_hash, 0, "🔮", "night", "frame_ice", 11, 2610, 8, 1520, 1, 5, 5, "deep_understand", 30, "20:00", "Pháp sư", "", 10800, inv_linh),
                ("minh", "Minh", "Hoàng Mai Minh", "Kỵ Sĩ Rồng Đạo Hàm", "minh@studyboss.vn", demo_hash, 0, "🐉", "night", "frame_fire", 10, 2205, 5, 2100, 2, 5, 5, "high_score", 30, "21:00", "Chiến binh", "", 8300, inv_minh),
                ("an", "An", "An Trần", "Hộ Vệ Chuỗi Số", "an@studyboss.vn", demo_hash, 0, "A", "night", "frame_gold", 9, 1980, 3, 1150, 1, 4, 5, "quick_review", 15, "19:30", "Hộ vệ", "", 6500, inv_an),
            ]
            for row in seed_accounts:
                (aid, name, fname, title, email, pwh, is_adm, av, th, fr,
                 lvl, cur_xp, streak, gold, freeze, hearts, max_h,
                 goal, mins, rem, cls, claimed_wk, raid_dmg, inv_j) = row
                prog = calculate_level_progress(total_xp_from_level(lvl, cur_xp))
                cur.execute(
                    """
                    INSERT INTO accounts (
                        id, name, full_name, title, email, password_hash, is_admin, avatar_icon,
                        theme_id, frame_id, level, xp, xp_next, total_xp, streak, gold, freeze_count,
                        hearts, max_hearts, goal, daily_minutes, reminder_time, rpg_class,
                        last_claimed_week, raid_damage, last_quest_reset_date, active_mine_id,
                        inventory_json, last_active_date, last_freeze_date
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'',0,?,'','')
                    """,
                    (
                        aid, name, fname, title, email, pwh, is_adm, av, th, fr,
                        prog["level"], prog["current_level_xp"], prog["xp_next"], prog["total_xp"],
                        streak, gold, freeze, hearts, max_h, goal, mins, rem, cls, claimed_wk, raid_dmg, inv_j,
                    ),
                )

            cur.executemany("INSERT INTO shop_catalog VALUES (?,?,?,?,?,?,?,?)", SHOP_CATALOG_SEED)
            cur.execute(
                "INSERT INTO raid_state VALUES ('main', 34000, 100000, 'round-1', ?)",
                (json.dumps(DEFAULT_RAID_LOGS, ensure_ascii=False),),
            )

            seed_account_world(cur, "guest", "Học viên", is_starter_hero=True)
            seed_account_world(cur, "peter", "Peter", is_starter_hero=True)
            seed_account_world(cur, "linh", "Linh", is_starter_hero=False)
            seed_account_world(cur, "minh", "Minh", is_starter_hero=False)
            seed_account_world(cur, "an", "An", is_starter_hero=False)
            ensure_gauss_studio_schema(cur)
            conn.commit()
        else:
            run_safe_migrations(cur)
            cur.executemany("INSERT OR REPLACE INTO shop_catalog VALUES (?,?,?,?,?,?,?,?)", SHOP_CATALOG_SEED)
            cur.execute("UPDATE boss_progress SET realm_id = 'vat-ly' WHERE realm_id = 'vat-ly-dai-cuong'")
            acc_rows = cur.execute("SELECT id FROM accounts").fetchall()
            for row in acc_rows:
                acc_id = row["id"]
                for b in STARTER_BOSSES:
                    cur.execute(
                        """
                        INSERT OR IGNORE INTO boss_progress
                        (account_id, boss_id, name, chapter_label, realm_id, hp, max_hp, weakness, quote,
                         svg_type, accent_color, reward_xp, reward_gold, defeated, phase2_matched_json)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]')
                        """,
                        (acc_id, *b),
                    )
                for q in BLOOM_EXTRA_QUESTIONS:
                    rid, qnum, nnum, chap, diff, bloom, qtxt, opts, corr, expl = q
                    cur.execute(
                        """
                        INSERT OR IGNORE INTO questions
                        (account_id, realm_id, q_num, node_num, chapter, difficulty, bloom_level, question,
                         options_json, correct, explanation, source_excerpt, source_page,
                         confidence_score, confidence_level, ai_source, solved, wrong_attempts)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', 0, 0.95, 'high', 'Bộ Đề Chuẩn Bloom', 0, 0)
                        """,
                        (acc_id, rid, qnum, nnum, chap, diff, bloom, qtxt, json.dumps(opts, ensure_ascii=False), corr, expl),
                    )
            conn.commit()

        repo._close_conn(conn)
