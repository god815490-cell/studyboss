"""Pydantic Request DTOs (StrictRequest extra='forbid') & hằng số chống gian lận client-side."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

FORBIDDEN_CHEAT_FIELDS = {
    "gold", "xp", "damage", "correct", "player_score",
    "opp_score", "amount", "xp_gain", "gold_gain",
}


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OnboardingRequest(StrictRequest):
    goal: Literal["high_score", "deep_understand", "quick_review"] = "high_score"
    daily_minutes: int = Field(default=15, ge=5, le=240)
    reminder_time: str = Field(default="20:30", pattern=r"^\d{2}:\d{2}$")
    rpg_class: Literal["Chiến binh", "Pháp sư", "Hộ vệ", "Học giả"] = "Chiến binh"


class LoginRequest(StrictRequest):
    email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)


class AccountSwitchRequest(StrictRequest):
    account_id: str = Field(..., min_length=1, max_length=40)


class AccountCreateRequest(StrictRequest):
    full_name: str = Field(..., min_length=1, max_length=80)
    email: Optional[str] = Field(default="", max_length=120)
    password: str = Field(default="studyboss123", min_length=6, max_length=128)
    rpg_class: Literal["Chiến binh", "Pháp sư", "Hộ vệ", "Học giả"] = "Chiến binh"

    @field_validator("full_name")
    @classmethod
    def strip_non_empty_full_name(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ValueError("Họ tên không được để trống hoặc chỉ chứa khoảng trắng.")
        return clean


class RealmDeleteRequest(StrictRequest):
    realm_id: str = Field(..., min_length=1, max_length=80)


class CalendarAddRequest(StrictRequest):
    day_index: int = Field(..., ge=0, le=6)
    time: str = Field(default="20:30", max_length=20)
    title: str = Field(..., min_length=1, max_length=100)
    sub: str = Field(default="15 phút", max_length=60)
    type: Literal["quiz", "boss", "flashcard", "dungeon", "ai", "freeze"] = "quiz"

    @field_validator("title")
    @classmethod
    def strip_non_empty_title(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ValueError("Tiêu đề lịch học không được để trống.")
        return clean


class CalendarEventIdRequest(StrictRequest):
    event_id: str = Field(..., min_length=1, max_length=64)


class RegenerateRealmRequest(StrictRequest):
    realm_id: str = Field(default="giai-tich-1", min_length=1, max_length=80)
    topic: str = Field(default="", max_length=500)


class ChapterSummaryRequest(StrictRequest):
    force_refresh: bool = False


class GaussAskRequest(StrictRequest):
    question: str = Field(..., min_length=1, max_length=1000)
    realm_id: str = Field(default="", max_length=80)

    @field_validator("question")
    @classmethod
    def strip_non_empty_question(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ValueError("Câu hỏi không được để trống.")
        return clean


class GaussSolveSplitRequest(StrictRequest):
    question: str = Field(..., min_length=1, max_length=2000)
    realm_id: str = Field(default="", max_length=80)


class GaussFollowupSplitRequest(StrictRequest):
    followup_question: str = Field(..., min_length=1, max_length=1500)
    current_context: Dict[str, Any] = Field(default_factory=dict)
    realm_id: str = Field(default="", max_length=80)


class GaussVerifySolutionRequest(StrictRequest):
    conversation_id: Optional[str] = Field(default=None, max_length=64)
    question: str = Field(default="", max_length=2000)
    steps: List[Dict[str, Any]] = Field(default_factory=list, max_length=30)
    final_answer: str = Field(default="", max_length=2000)


class GaussTopicCreateRequest(StrictRequest):
    name: str = Field(..., min_length=1, max_length=80)
    accent_color: Optional[Literal["#D95D39", "#2EAE7D", "#3B6EF6"]] = None
    realm_id: Optional[str] = Field(default=None, max_length=80)
    custom_subject_name: Optional[str] = Field(default=None, max_length=80)


class GaussTopicUpdateRequest(StrictRequest):
    name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    accent_color: Optional[Literal["#D95D39", "#2EAE7D", "#3B6EF6"]] = None
    realm_id: Optional[str] = Field(default=None, max_length=80)
    custom_subject_name: Optional[str] = Field(default=None, max_length=80)


class GaussConversationUpdateRequest(StrictRequest):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    topic_id: Optional[str] = Field(default=None, min_length=1, max_length=64)


class GaussSmartTurnRequest(StrictRequest):
    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: Optional[str] = Field(default=None, max_length=64)
    topic_id: Optional[str] = Field(default=None, max_length=64)
    realm_id: Optional[str] = Field(default=None, max_length=80)
    custom_subject_name: Optional[str] = Field(default=None, max_length=80)
    force_new_problem: bool = False


class GoldEarnRequest(StrictRequest):
    problem_id: int = Field(..., ge=0, le=20)
    selected_index: int = Field(..., ge=0, le=3)


class QuizAnswerRequest(StrictRequest):
    question_id: int = Field(..., ge=1, le=10_000_000)
    selected_index: int = Field(..., ge=0, le=3)
    realm_id: str = Field(default="", max_length=80)


class Phase2Pair(StrictRequest):
    left_id: int = Field(..., ge=0, le=3)
    right_id: int = Field(..., ge=0, le=3)


class BossActionRequest(StrictRequest):
    action: Literal["attack", "heal", "fifty", "skip", "reset", "revive"]
    boss_id: str = Field(default="dragon", min_length=1, max_length=64)
    realm_id: str = Field(default="", max_length=80)
    question_id: Optional[int] = Field(default=None, ge=1, le=10_000_000)
    selected_index: Optional[int] = Field(default=None, ge=0, le=3)
    pairs: Optional[List[Phase2Pair]] = None


class DuelAnswerItem(StrictRequest):
    question_id: int = Field(..., ge=1, le=10_000_000)
    selected_index: int = Field(..., ge=0, le=3)


class ArenaDuelRequest(StrictRequest):
    opponent_id: str = Field(..., min_length=1, max_length=40)
    match_id: str = Field(..., min_length=16, max_length=100)
    answers: List[DuelAnswerItem] = Field(..., min_length=1, max_length=3)


class RaidAttackRequest(StrictRequest):
    question_id: int = Field(..., ge=1, le=10_000_000)
    selected_index: int = Field(..., ge=0, le=3)
    teammate_assist: bool = True


class ShopBuyRequest(StrictRequest):
    item: str = Field(..., min_length=1, max_length=64)


class FlashcardReviewRequest(StrictRequest):
    rating: Literal["again", "hard", "good"] = "good"
    flashcard_id: int = Field(..., ge=1, le=10_000_000)


class QuestClaimRequest(StrictRequest):
    id: str = Field(..., min_length=1, max_length=40)


class MapUnlockRequest(StrictRequest):
    realm_id: str = Field(default="giai-tich-1", min_length=1, max_length=80)
    node_num: int = Field(..., ge=1, le=25)


class ThemeRequest(StrictRequest):
    theme: Literal["night", "sunset", "emerald", "void"] = "night"


class BossCatchRequest(StrictRequest):
    boss_id: str = Field(..., min_length=1, max_length=64)
    ball_type: Literal["ball_basic", "ball_great", "ball_master"]
    is_shiny: bool = False


class BossCompanionRequest(StrictRequest):
    boss_id: str = Field(default="", max_length=64)


class BossGenerateRequest(StrictRequest):
    realm_id: str = Field(default="giai-tich-1", min_length=1, max_length=80)
    rarity: Literal["common", "rare", "epic", "legendary"] = "rare"


class PushSubscribeRequest(StrictRequest):
    subscription: Dict[str, Any]
    device_label: Optional[str] = Field(default="", max_length=80)


class PushUnsubscribeRequest(StrictRequest):
    endpoint: str = Field(..., min_length=1, max_length=1000)


class PushTestRequest(StrictRequest):
    kind: Literal["cal", "streak", "boss"] = "cal"
