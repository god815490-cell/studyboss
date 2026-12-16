"""SQLite implementation của StudyRepository (facade hợp nhất các module trong repositories/sqlite/)."""

import datetime
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.interfaces import StudyRepository
from repositories.sqlite.account_repo import (
    calendar_add_tx,
    calendar_delete_tx,
    calendar_toggle_tx,
    cleanup_ephemeral_guests_tx,
    create_account_tx,
    create_ephemeral_guest_tx,
    get_account_auth_by_email_sql,
    update_onboarding_tx,
    update_theme_tx,
)
from repositories.sqlite.analytics import (
    build_schedule_payload,
    build_user_dto,
    compute_dynamic_calendar_and_stats,
    log_activity as _log_activity,
    public_leaderboard_dto,
    reward_account_sql as _reward_account_sql,
    update_streak_on_activity as _update_streak_on_activity,
    verify_question_sql as _verify_question_sql,
)
from repositories.sqlite.connection import (
    DEFAULT_DB_FILE,
    DEMO_DEFAULT_PASSWORD,
    SCHEMA_VERSION,
    SqliteConnectionMixin,
    resolve_db_path,
)
from repositories.sqlite.combat_repo import (
    answer_quiz_tx,
    arena_duel_tx,
    boss_action_tx,
)
from repositories.sqlite.raid_repo import raid_attack_tx, raid_reset_tx
from repositories.sqlite.economy_repo import (
    claim_quest_tx,
    claim_weekly_chest_tx,
    earn_gold_tx,
    reset_quests_tx,
    review_flashcard_tx,
    shop_buy_tx,
    skip_mine_question_tx,
    unlock_map_node_tx,
    use_freeze_tx,
)
from repositories.sqlite.gauss_studio_repo import (
    account_owns_realm_sql,
    build_gauss_tree_sql,
    create_gauss_conversation_sql,
    create_gauss_topic_sql,
    delete_gauss_conversation_sql,
    delete_gauss_topic_sql,
    find_or_create_gauss_topic_sql,
    get_gauss_conversation_sql,
    get_gauss_topic_sql,
    list_gauss_topics_sql,
    update_gauss_conversation_sql,
    update_gauss_topic_sql,
)
from repositories.sqlite.queries import (
    query_bosses_state,
    query_full_state,
    query_gauss_chat,
    query_light_shell_state,
    query_public_leaderboard,
    query_quests_state,
    query_raid_state,
    query_realm_detail,
    query_realm_tutor_context,
    query_realm_weaknesses,
    query_user_summary,
)
from repositories.sqlite.schema import init_sqlite_schema
from repositories.sqlite.town_repo import TownRepoMixin
from repositories.sqlite.seed_data import (
    STARTER_BOSSES,
    STARTER_REALMS,
    seed_account_world as _seed_account_world,
)
from repositories.sqlite.study_repo import (
    append_chat_turn_sql,
    create_realm_bundle_sql,
    delete_realm_sql,
    get_node_and_chunks_for_summary_sql,
    get_realm_for_regeneration_sql,
    replace_realm_content_sql,
    update_node_summary_sql,
)


class SqliteDataRepository(TownRepoMixin, SqliteConnectionMixin, StudyRepository):
    """Triển khai StudyRepository trên SQLite (hỗ trợ cả file DB với WAL mode lẫn ':memory:')."""

    def __init__(self, db_path: Optional[Path | str] = None):
        self._init_connection_state(db_path)

    def seed_account_world(self, cur: sqlite3.Cursor, acc_id: str, user_name: str, is_starter_hero: bool = False) -> None:
        _seed_account_world(cur, acc_id, user_name, is_starter_hero=is_starter_hero)

    def init_schema(self, force_reset: bool = False) -> None:
        init_sqlite_schema(self, force_reset=force_reset)

    def account_exists(self, acc_id: str) -> bool:
        conn = self.get_conn()
        try:
            return bool(conn.execute("SELECT 1 FROM accounts WHERE id = ?", (acc_id,)).fetchone())
        finally:
            self._close_conn(conn)

    @staticmethod
    def _build_user_dto(raw_row: dict, rank: int) -> dict:
        return build_user_dto(raw_row, rank)

    @staticmethod
    def _public_leaderboard_dto(acc: dict, rank: int) -> dict:
        return public_leaderboard_dto(acc, rank)

    def get_user_summary(self, acc_id: str) -> Optional[Dict[str, Any]]:
        conn = self.get_conn()
        try:
            return query_user_summary(conn, acc_id)
        finally:
            self._close_conn(conn)

    def get_user_snapshot(self, acc_id: str) -> Optional[Dict[str, Any]]:
        return self.get_user_summary(acc_id)

    def get_light_shell_state(self, acc_id: str = "guest") -> Dict[str, Any]:
        conn = self.get_conn()
        try:
            return query_light_shell_state(conn, acc_id)
        finally:
            self._close_conn(conn)

    def get_realm_detail(self, acc_id: str, realm_id: str, include_answers: bool = False) -> Optional[Dict[str, Any]]:
        conn = self.get_conn()
        try:
            return query_realm_detail(conn, acc_id, realm_id, include_answers=include_answers)
        finally:
            self._close_conn(conn)

    def get_bosses_state(self, acc_id: str) -> Dict[str, Any]:
        conn = self.get_conn()
        try:
            return query_bosses_state(conn, acc_id)
        finally:
            self._close_conn(conn)

    def get_quests_state(self, acc_id: str) -> List[Dict[str, Any]]:
        conn = self.get_conn()
        try:
            return query_quests_state(conn, acc_id)
        finally:
            self._close_conn(conn)

    def get_raid_state(self) -> Dict[str, Any]:
        conn = self.get_conn()
        try:
            return query_raid_state(conn)
        finally:
            self._close_conn(conn)

    def get_public_leaderboard(self) -> List[Dict[str, Any]]:
        conn = self.get_conn()
        try:
            return query_public_leaderboard(conn)
        finally:
            self._close_conn(conn)

    def get_gauss_chat(self, acc_id: str, realm_id: str = "", limit: int = 50) -> List[Dict[str, Any]]:
        conn = self.get_conn()
        try:
            return query_gauss_chat(conn, acc_id, realm_id=realm_id, limit=limit)
        finally:
            self._close_conn(conn)

    def get_realm_tutor_context(self, acc_id: str, realm_id: str = "") -> Dict[str, Any]:
        conn = self.get_conn()
        try:
            return query_realm_tutor_context(conn, acc_id, realm_id=realm_id)
        finally:
            self._close_conn(conn)

    def get_realm_weaknesses(self, acc_id: str, realm_id: str, limit: int = 3) -> List[Dict[str, Any]]:
        conn = self.get_conn()
        try:
            return query_realm_weaknesses(conn, acc_id, realm_id, limit=limit)
        finally:
            self._close_conn(conn)

    # ==================== STUDY & TUTOR DOMAIN MUTATIONS ====================

    def create_realm_bundle(
        self, acc_id: str, clean_name: str, extract_meta: dict, ai_result: dict, doc_chunks: List[Dict[str, Any]]
    ) -> dict:
        return create_realm_bundle_sql(self, acc_id, clean_name, extract_meta, ai_result, doc_chunks)

    def get_realm_for_regeneration(self, acc_id: str, realm_id: str) -> Optional[dict]:
        return get_realm_for_regeneration_sql(self, acc_id, realm_id)

    def replace_realm_content(self, acc_id: str, realm_id: str, realm_name: str, ai_result: dict) -> dict:
        return replace_realm_content_sql(self, acc_id, realm_id, realm_name, ai_result)

    def delete_realm(self, acc_id: str, realm_id: str) -> Optional[str]:
        return delete_realm_sql(self, acc_id, realm_id)

    def append_chat_turn(
        self, acc_id: str, realm_id: str, question: str, reply: dict, rewardable: bool
    ) -> Optional[dict]:
        return append_chat_turn_sql(self, acc_id, realm_id, question, reply, rewardable)

    def get_node_and_chunks_for_summary(self, acc_id: str, realm_id: str, node_id: int) -> Optional[Dict[str, Any]]:
        return get_node_and_chunks_for_summary_sql(self, acc_id, realm_id, node_id)

    def update_node_summary(
        self, acc_id: str, realm_id: str, node_id: int, **kwargs: Any
    ) -> Optional[Dict[str, Any]]:
        return update_node_summary_sql(self, acc_id, realm_id, node_id, **kwargs)

    # ==================== GAUSS STUDIO 3-TIER TREE (SUBJECTS -> TOPICS -> CONVERSATIONS) ====================

    def account_owns_realm(self, acc_id: str, realm_id: str) -> bool:
        return account_owns_realm_sql(self, acc_id, realm_id)

    def get_gauss_tree(self, acc_id: str) -> Dict[str, Any]:
        return build_gauss_tree_sql(self, acc_id)

    def list_gauss_topics(self, acc_id: str) -> List[Dict[str, Any]]:
        return list_gauss_topics_sql(self, acc_id)

    def create_gauss_topic(
        self, acc_id: str, name: str, accent_color: Optional[str] = None,
        realm_id: Optional[str] = None, custom_subject_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        return create_gauss_topic_sql(
            self, acc_id, name, accent_color=accent_color,
            realm_id=realm_id, custom_subject_name=custom_subject_name,
        )

    def find_or_create_gauss_topic(
        self, acc_id: str, suggested_name: str, realm_id: Optional[str] = None,
        custom_subject_name: Optional[str] = None, accent_color: Optional[str] = None,
    ) -> Dict[str, Any]:
        return find_or_create_gauss_topic_sql(
            self, acc_id, suggested_name, realm_id=realm_id,
            custom_subject_name=custom_subject_name, accent_color=accent_color,
        )

    def get_gauss_topic(self, acc_id: str, topic_id: str) -> Optional[Dict[str, Any]]:
        return get_gauss_topic_sql(self, acc_id, topic_id)

    def update_gauss_topic(
        self,
        acc_id: str,
        topic_id: str,
        name: Optional[str] = None,
        accent_color: Optional[str] = None,
        *,
        update_subject: bool = False,
        realm_id: Optional[str] = None,
        custom_subject_name: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        return update_gauss_topic_sql(
            self,
            acc_id,
            topic_id,
            name=name,
            accent_color=accent_color,
            update_subject=update_subject,
            realm_id=realm_id,
            custom_subject_name=custom_subject_name,
        )

    def delete_gauss_topic(
        self, acc_id: str, topic_id: str, delete_conversations: bool = False
    ) -> Optional[Dict[str, Any]]:
        return delete_gauss_topic_sql(self, acc_id, topic_id, delete_conversations=delete_conversations)

    def get_gauss_conversation(self, acc_id: str, conv_id: str) -> Optional[Dict[str, Any]]:
        return get_gauss_conversation_sql(self, acc_id, conv_id)

    def create_gauss_conversation(
        self, acc_id: str, topic_id: str, title: str, state: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        return create_gauss_conversation_sql(self, acc_id, topic_id, title, state)

    def update_gauss_conversation(
        self,
        acc_id: str,
        conv_id: str,
        *,
        title: Optional[str] = None,
        topic_id: Optional[str] = None,
        state: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        return update_gauss_conversation_sql(self, acc_id, conv_id, title=title, topic_id=topic_id, state=state)

    def delete_gauss_conversation(self, acc_id: str, conv_id: str) -> bool:
        return delete_gauss_conversation_sql(self, acc_id, conv_id)

    # ==================== GAMEPLAY DOMAIN MUTATIONS ====================

    def earn_gold(self, acc_id: str, problem_id: int, selected_index: int):
        return earn_gold_tx(self, acc_id, problem_id, selected_index)

    def skip_mine_question(self, acc_id: str):
        return skip_mine_question_tx(self, acc_id)

    def answer_quiz(self, acc_id: str, question_id: int, selected_index: int, realm_id: str = ""):
        return answer_quiz_tx(self, acc_id, question_id, selected_index, realm_id=realm_id)

    def boss_action(
        self,
        acc_id: str,
        action: str,
        boss_id: str = "dragon",
        realm_id: str = "",
        question_id: Optional[int] = None,
        selected_index: Optional[int] = None,
        pairs: Optional[list] = None,
    ):
        return boss_action_tx(
            self,
            acc_id,
            action,
            boss_id=boss_id,
            realm_id=realm_id,
            question_id=question_id,
            selected_index=selected_index,
            pairs=pairs,
        )

    def arena_duel(self, acc_id: str, opponent_id: str, match_id: str, answers: list):
        return arena_duel_tx(self, acc_id, opponent_id, match_id, answers)

    def raid_attack(self, acc_id: str, question_id: int, selected_index: int, teammate_assist: bool = True):
        return raid_attack_tx(self, acc_id, question_id, selected_index, teammate_assist=teammate_assist)

    def raid_reset(self, acc_id: str):
        return raid_reset_tx(self, acc_id)

    def shop_buy(self, acc_id: str, item_id: str):
        return shop_buy_tx(self, acc_id, item_id)

    def review_flashcard(self, acc_id: str, flashcard_id: int, rating: str):
        return review_flashcard_tx(self, acc_id, flashcard_id, rating)

    def claim_quest(self, acc_id: str, quest_id: str):
        return claim_quest_tx(self, acc_id, quest_id)

    def reset_quests(self, acc_id: str):
        return reset_quests_tx(self, acc_id)

    def claim_weekly_chest(self, acc_id: str):
        return claim_weekly_chest_tx(self, acc_id)

    def unlock_map_node(self, acc_id: str, realm_id: str, node_num: int):
        return unlock_map_node_tx(self, acc_id, realm_id, node_num)

    def use_freeze(self, acc_id: str):
        return use_freeze_tx(self, acc_id)

    # ==================== AUTH & CALENDAR DOMAIN MUTATIONS ====================

    def get_account_auth_by_email(self, email: str) -> Optional[dict]:
        return get_account_auth_by_email_sql(self, email)

    def create_account(self, full_name: str, email: str, password_hash: str, rpg_class: str):
        return create_account_tx(self, full_name, email, password_hash, rpg_class)

    def create_ephemeral_guest(self) -> str:
        return create_ephemeral_guest_tx(self)

    def cleanup_ephemeral_guests(self, guest_id: Optional[str] = None) -> int:
        return cleanup_ephemeral_guests_tx(self, guest_id=guest_id)

    def update_onboarding(self, acc_id: str, goal: str, daily_minutes: int, reminder_time: str, rpg_class: str) -> dict:
        return update_onboarding_tx(self, acc_id, goal, daily_minutes, reminder_time, rpg_class)

    def update_theme(self, acc_id: str, theme: str) -> None:
        return update_theme_tx(self, acc_id, theme)

    def calendar_add(self, acc_id: str, day_index: int, time_str: str, title: str, sub: str, ev_type: str):
        return calendar_add_tx(self, acc_id, day_index, time_str, title, sub, ev_type)

    def calendar_toggle(self, acc_id: str, event_id: str):
        return calendar_toggle_tx(self, acc_id, event_id)

    def calendar_delete(self, acc_id: str, event_id: str):
        return calendar_delete_tx(self, acc_id, event_id)

    def get_schedule_only(self, acc_id: str) -> Dict[str, Any]:
        conn = self.get_conn()
        try:
            return build_schedule_payload(conn.cursor(), acc_id)
        finally:
            self._close_conn(conn)

    @staticmethod
    def _compute_dynamic_calendar_and_stats(cur: sqlite3.Cursor, acc_id: str, bosses: list) -> dict:
        return compute_dynamic_calendar_and_stats(cur, acc_id, bosses)

    def get_full_state(self, acc_id: str = "guest", include_answers: bool = False) -> dict:
        conn = self.get_conn()
        try:
            return query_full_state(conn, acc_id=acc_id, include_answers=include_answers)
        finally:
            self._close_conn(conn)

    @staticmethod
    def reward_account_sql(cur: sqlite3.Cursor, acc_id: str, xp_add: int = 0, gold_add: int = 0, raid_dmg_add: int = 0) -> None:
        _reward_account_sql(cur, acc_id, xp_add=xp_add, gold_add=gold_add, raid_dmg_add=raid_dmg_add)

    @staticmethod
    def update_streak_on_activity(cur: sqlite3.Cursor, acc_id: str, today: Optional[datetime.date] = None) -> None:
        _update_streak_on_activity(cur, acc_id, today=today)

    @staticmethod
    def log_activity(
        cur: sqlite3.Cursor,
        acc_id: str,
        event_type: str,
        xp_earned: int = 0,
        gold_earned: int = 0,
        is_correct: Optional[int] = None,
        meta_text: str = "",
    ) -> None:
        _log_activity(cur, acc_id, event_type, xp_earned, gold_earned, is_correct, meta_text)

    @staticmethod
    def verify_question_sql(
        cur: sqlite3.Cursor, acc_id: str, question_id: int, selected_index: int, realm_id: str = ""
    ) -> Optional[dict]:
        return _verify_question_sql(cur, acc_id, question_id, selected_index, realm_id=realm_id)
