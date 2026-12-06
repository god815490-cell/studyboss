"""Service điều phối lịch học (CRUD + thưởng hoàn thành 1 lần idempotent, 0 raw SQL)."""

from typing import Tuple

from core.interfaces import StudyRepository


class CalendarService:
    """Orchestrator cho lịch học hàng tuần."""

    def __init__(self, repo: StudyRepository):
        self.repo = repo

    def add_event(
        self, acc_id: str, day_index: int, time_str: str, title: str, sub: str, ev_type: str
    ) -> Tuple[int, dict]:
        return self.repo.calendar_add(acc_id, day_index, time_str, title, sub, ev_type)

    def toggle_event(self, acc_id: str, event_id: str) -> Tuple[int, dict]:
        return self.repo.calendar_toggle(acc_id, event_id)

    def delete_event(self, acc_id: str, event_id: str) -> Tuple[int, dict]:
        return self.repo.calendar_delete(acc_id, event_id)
