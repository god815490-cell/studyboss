"""
Facade tương thích ngược cho tầng Database.
Logic thực tế đã được tách sang `repositories/sqlite_repo.py` và `core/`.
"""

import os
from typing import Optional

from core.ai_config import resolve_ai_provider

from core.progression import (
    calculate_level_progress,
    current_iso_week_key,
    total_xp_from_level,
)
from core.security import (
    hash_password,
    sign_value,
    verify_password,
    verify_signed_value,
)
from repositories.sqlite_repo import (
    DEFAULT_DB_FILE,
    DEMO_DEFAULT_PASSWORD,
    SCHEMA_VERSION,
    STARTER_BOSSES,
    STARTER_REALMS,
    SqliteDataRepository,
    resolve_db_path,
)

DB_FILE = resolve_db_path()
default_repo = SqliteDataRepository(DB_FILE)


def get_session_secret() -> str:
    return default_repo.get_session_secret()


def sign_cookie_value(acc_id: str) -> str:
    return sign_value(acc_id, get_session_secret())


def verify_cookie_value(signed_val: Optional[str]) -> Optional[str]:
    return verify_signed_value(signed_val, get_session_secret())


def has_gemini_api_key() -> bool:
    return resolve_ai_provider()["online"]


def get_conn():
    return default_repo.get_conn()


def atomic_db_transaction():
    return default_repo.atomic_transaction()


def seed_account_world(cur, acc_id: str, user_name: str, is_starter_hero: bool = False):
    return default_repo.seed_account_world(cur, acc_id, user_name, is_starter_hero=is_starter_hero)


def log_activity(cur, acc_id: str, event_type: str, xp_earned: int = 0, gold_earned: int = 0, is_correct: Optional[int] = None, meta_text: str = ""):
    return default_repo.log_activity(cur, acc_id, event_type, xp_earned, gold_earned, is_correct, meta_text)


def init_db(force_reset: bool = False):
    return default_repo.init_schema(force_reset=force_reset)


def get_user_snapshot(acc_id: str = "guest") -> Optional[dict]:
    return default_repo.get_user_snapshot(acc_id=acc_id)


def get_full_state(acc_id: str = "guest", include_answers: bool = False) -> dict:
    return default_repo.get_full_state(acc_id=acc_id, include_answers=include_answers)
