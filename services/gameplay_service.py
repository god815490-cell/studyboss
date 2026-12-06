"""Service điều phối toàn bộ nghiệp vụ RPG gameplay (0 raw SQL, chỉ gọi qua StudyRepository)."""

from typing import Optional, Tuple

from core.interfaces import StudyRepository
from repositories.sqlite.combat_repo import SERVER_PHASE2_PAIRS
from repositories.sqlite.economy_repo import SERVER_MINE_PROBLEMS


class GameplayService:
    """Orchestrator RPG gameplay (Quiz, Boss, Arena, Raid, Shop, SRS, Quest, Map, Freeze)."""

    def __init__(self, repo: StudyRepository):
        self.repo = repo

    def earn_gold(self, acc_id: str, problem_id: int, selected_index: int) -> Tuple[int, dict]:
        return self.repo.earn_gold(acc_id, problem_id, selected_index)

    def skip_mine_question(self, acc_id: str) -> Tuple[int, dict]:
        return self.repo.skip_mine_question(acc_id)

    def answer_quiz(self, acc_id: str, question_id: int, selected_index: int, realm_id: str = "") -> Tuple[int, dict]:
        return self.repo.answer_quiz(acc_id, question_id, selected_index, realm_id=realm_id)

    def boss_action(
        self,
        acc_id: str,
        action: str,
        boss_id: str = "dragon",
        realm_id: str = "",
        question_id: Optional[int] = None,
        selected_index: Optional[int] = None,
        pairs: Optional[list] = None,
    ) -> Tuple[int, dict]:
        return self.repo.boss_action(
            acc_id=acc_id,
            action=action,
            boss_id=boss_id,
            realm_id=realm_id,
            question_id=question_id,
            selected_index=selected_index,
            pairs=pairs,
        )

    def arena_duel(self, acc_id: str, opponent_id: str, match_id: str, answers: list) -> Tuple[int, dict]:
        return self.repo.arena_duel(acc_id, opponent_id, match_id, answers)

    def raid_attack(
        self, acc_id: str, question_id: int, selected_index: int, teammate_assist: bool = True
    ) -> Tuple[int, dict]:
        return self.repo.raid_attack(acc_id, question_id, selected_index, teammate_assist=teammate_assist)

    def raid_reset(self, acc_id: str) -> Tuple[int, dict]:
        return self.repo.raid_reset(acc_id)

    def shop_buy(self, acc_id: str, item_id: str) -> Tuple[int, dict]:
        return self.repo.shop_buy(acc_id, item_id)

    def review_flashcard(self, acc_id: str, flashcard_id: int, rating: str) -> Tuple[int, dict]:
        return self.repo.review_flashcard(acc_id, flashcard_id, rating)

    def claim_quest(self, acc_id: str, quest_id: str) -> Tuple[int, dict]:
        return self.repo.claim_quest(acc_id, quest_id)

    def reset_quests(self, acc_id: str) -> Tuple[int, dict]:
        return self.repo.reset_quests(acc_id)

    def claim_weekly_chest(self, acc_id: str) -> Tuple[int, dict]:
        return self.repo.claim_weekly_chest(acc_id)

    def unlock_map_node(self, acc_id: str, realm_id: str, node_num: int) -> Tuple[int, dict]:
        return self.repo.unlock_map_node(acc_id, realm_id, node_num)

    def use_freeze(self, acc_id: str) -> Tuple[int, dict]:
        return self.repo.use_freeze(acc_id)
