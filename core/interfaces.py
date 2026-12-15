"""Abstract Base Classes (Program to an Interface) cho tầng AI, Document Extraction và Repository."""

from abc import ABC, abstractmethod
from typing import Any, AsyncIterator, Dict, List, Optional


class DocumentExtractor(ABC):
    """Interface trích xuất văn bản an toàn từ file upload."""

    @abstractmethod
    def extract(self, filename: str, content_bytes: bytes) -> Dict[str, Any]:
        """Trích xuất text và metadata (total_pages, analyzed_pages, was_truncated)."""


class LLMProvider(ABC):
    """Interface chuẩn cho tầng AI (Gemini, OpenAI-compatible, Ollama, Offline Fallback)."""

    @abstractmethod
    def analyze_document(self, clean_name: str, full_text: str, pages_count: int) -> Dict[str, Any]:
        """Phân tích tài liệu học tập thành boss, nodes, quiz_bank, flashcards kèm metadata AI."""

    @abstractmethod
    async def analyze_document_batch_async(
        self, clean_name: str, chunks: List[str], pages_count: int
    ) -> AsyncIterator[Dict[str, Any]]:
        """Xử lý bất đồng bộ nhiều đoạn văn bản và yield kết quả ngay khi từng đoạn xong."""

    @abstractmethod
    def ask_tutor(
        self,
        question: str,
        realm_name: str,
        realm_summary: str,
        user_name: str,
        realm_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Trả lời câu hỏi học viên dưới vai trò Gia sư AI.

        `realm_context` (tùy chọn): kho kiến thức cục bộ của môn đang học
        (`raw_excerpt`, `summary`, `quiz_bank`, `flashcards`, `nodes`, `chunks`, `chat_history`).
        """

    def get_provider_info(self) -> Dict[str, Any]:
        """Trả về metadata provider (không chứa API key)."""
        return {"provider": self.__class__.__name__}

    def solve_problem_split(
        self,
        question: str,
        realm_name: str,
        realm_summary: str,
        user_name: str,
        realm_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Giải bài toán mới theo cấu trúc Split AI Studio (2 cột 1-1: Lời giải Trái — Giải thích Phải)."""
        raise NotImplementedError(f"{self.__class__.__name__} chưa hỗ trợ solve_problem_split.")

    def ask_followup_split(
        self,
        followup_question: str,
        current_context: Dict[str, Any],
        realm_name: str,
        realm_summary: str,
        user_name: str,
        realm_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Xử lý câu hỏi nối tiếp ở Cột Phải và tự phân loại mode: explain_only | add_example."""
        raise NotImplementedError(f"{self.__class__.__name__} chưa hỗ trợ ask_followup_split.")

    def verify_solution(
        self,
        question: str,
        steps: List[Dict[str, Any]],
        final_answer: str,
    ) -> Dict[str, Any]:
        """Kiểm chứng độc lập lời giải hiện tại để phát hiện lỗi toán học hoặc logic."""
        raise NotImplementedError(f"{self.__class__.__name__} chưa hỗ trợ verify_solution.")

    def smart_turn(
        self,
        message: str,
        *,
        existing_topics: List[str],
        current_state: Optional[Dict[str, Any]],
        realm_name: str,
        realm_summary: str,
        user_name: str,
        realm_context: Optional[Dict[str, Any]] = None,
        force_new_problem: bool = False,
        existing_subjects: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """1 lượt gọi LLM điều hướng thông minh: `new_problem` | `add_example` | `explain_followup`."""
        raise NotImplementedError(f"{self.__class__.__name__} chưa hỗ trợ smart_turn.")

    def summarize_chapter(
        self,
        *,
        realm_name: str,
        chapter_title: str,
        page_start: int,
        page_end: int,
        chunks: List[Dict[str, Any]],
        chapter_quote: str = "",
    ) -> Dict[str, Any]:
        """Tóm tắt chi tiết 1 chương cụ thể từ đúng các chunk thuộc page_start..page_end."""
        raise NotImplementedError(f"{self.__class__.__name__} chưa hỗ trợ summarize_chapter.")


# Aliases tương thích ngược và theo đặc tả kiến trúc
LLMGateway = LLMProvider
AIGateway = LLMProvider
AIAnalyzer = LLMProvider


class StudyRepository(ABC):
    """Interface truy xuất dữ liệu (SQLite, PostgreSQL, In-Memory) — zero raw SQL ngoài repositories/."""

    @abstractmethod
    def init_schema(self, force_reset: bool = False) -> None:
        """Khởi tạo schema và seed dữ liệu mặc định nếu cần."""

    @abstractmethod
    def account_exists(self, acc_id: str) -> bool:
        """Kiểm tra tài khoản có tồn tại không."""

    @abstractmethod
    def get_user_summary(self, acc_id: str) -> Optional[Dict[str, Any]]:
        """Lấy thông tin gọn của user (bao gồm rank) mà không load toàn bộ state."""

    @abstractmethod
    def get_schedule_only(self, acc_id: str) -> Dict[str, Any]:
        """Chỉ lấy lịch học và calendar_meta của user."""

    @abstractmethod
    def get_full_state(self, acc_id: str = "guest", include_answers: bool = False) -> Dict[str, Any]:
        """Lấy toàn bộ state phục vụ render trang (tương thích ngược)."""

    @abstractmethod
    def get_light_shell_state(self, acc_id: str = "guest") -> Dict[str, Any]:
        """Lấy state siêu nhẹ cho trang không cần dữ liệu môn học (/landing, /login)."""

    @abstractmethod
    def get_realm_detail(self, acc_id: str, realm_id: str, include_answers: bool = False) -> Optional[Dict[str, Any]]:
        """Lấy chi tiết 1 môn học duy nhất kèm nodes, quiz_bank, flashcards."""

    @abstractmethod
    def get_realm_tutor_context(self, acc_id: str, realm_id: str = "") -> Dict[str, Any]:
        """Lấy ngữ cảnh môn học + trí nhớ hội thoại tách theo realm_id cho Gia sư Gauss."""

    @abstractmethod
    def get_realm_weaknesses(self, acc_id: str, realm_id: str, limit: int = 3) -> List[Dict[str, Any]]:
        """Lấy các câu hỏi hay sai nhất của môn học."""

    @abstractmethod
    def get_gauss_chat(self, acc_id: str, realm_id: str = "", limit: int = 50) -> List[Dict[str, Any]]:
        """Lấy lịch sử hội thoại Gauss (có thể lọc theo realm_id)."""

    @abstractmethod
    def create_realm_bundle(
        self, acc_id: str, clean_name: str, extract_meta: dict, ai_result: dict, doc_chunks: List[Dict[str, Any]]
    ) -> dict:
        """Lưu trọn gói giáo trình mới (realm, chunks, nodes, bosses, questions, flashcards)."""

    @abstractmethod
    def get_realm_for_regeneration(self, acc_id: str, realm_id: str) -> Optional[dict]:
        """Lấy thông tin tối thiểu của môn học để tái tạo nội dung AI."""

    @abstractmethod
    def replace_realm_content(self, acc_id: str, realm_id: str, realm_name: str, ai_result: dict) -> dict:
        """Thay thế nội dung AI của một môn học hiện có."""

    @abstractmethod
    def delete_realm(self, acc_id: str, realm_id: str) -> Optional[str]:
        """Xóa giáo trình cùng dữ liệu liên quan, trả về tên môn đã xóa hoặc None."""

    @abstractmethod
    def append_chat_turn(
        self, acc_id: str, realm_id: str, question: str, reply: dict, rewardable: bool
    ) -> Optional[dict]:
        """Lưu lượt hội thoại Gauss gắn realm_id + citations và trả về user summary."""

    @abstractmethod
    def earn_gold(self, acc_id: str, problem_id: int, selected_index: int):
        """Giải câu đố Mỏ Vàng server-side."""

    @abstractmethod
    def skip_mine_question(self, acc_id: str):
        """Bỏ qua câu đố Mỏ Vàng hiện tại."""

    @abstractmethod
    def answer_quiz(self, acc_id: str, question_id: int, selected_index: int, realm_id: str = ""):
        """Chấm câu hỏi Quiz server-side, cập nhật Adaptive & Quest."""

    @abstractmethod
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
        """Thực thi lượt đánh/dùng vật phẩm/hồi sinh/reset Boss."""

    @abstractmethod
    def arena_duel(self, acc_id: str, opponent_id: str, match_id: str, answers: list):
        """Chấm trận đấu 1v1 Arena chống replay."""

    @abstractmethod
    def raid_attack(self, acc_id: str, question_id: int, selected_index: int, teammate_assist: bool = True):
        """Thực thi đòn tấn công Raid Boss."""

    @abstractmethod
    def raid_reset(self, acc_id: str):
        """Triệu hồi lại Raid Boss với round_id mới."""

    @abstractmethod
    def shop_buy(self, acc_id: str, item_id: str):
        """Mua hoặc trang bị vật phẩm trong Cửa hàng."""

    @abstractmethod
    def review_flashcard(self, acc_id: str, flashcard_id: int, rating: str):
        """Ôn tập Flashcard SRS chống farm lặp trong ngày."""

    @abstractmethod
    def claim_quest(self, acc_id: str, quest_id: str):
        """Nhận thưởng nhiệm vụ đã hoàn thành."""

    @abstractmethod
    def reset_quests(self, acc_id: str):
        """Làm mới nhiệm vụ ngày (tối đa 1 lần/ngày)."""

    @abstractmethod
    def claim_weekly_chest(self, acc_id: str):
        """Mở Rương Tuần theo ISO week key."""

    @abstractmethod
    def unlock_map_node(self, acc_id: str, realm_id: str, node_num: int):
        """Mở khóa ải tiếp theo trên bản đồ."""

    @abstractmethod
    def use_freeze(self, acc_id: str):
        """Kích hoạt Đóng băng chuỗi ngày học."""

    @abstractmethod
    def get_account_auth_by_email(self, email: str) -> Optional[dict]:
        """Lấy thông tin xác thực tài khoản theo email."""

    @abstractmethod
    def create_account(self, full_name: str, email: str, password_hash: str, rpg_class: str):
        """Tạo tài khoản mới và seed thế giới học tập mặc định."""

    @abstractmethod
    def update_onboarding(self, acc_id: str, goal: str, daily_minutes: int, reminder_time: str, rpg_class: str) -> dict:
        """Cập nhật cài đặt mục tiêu/lối chơi học tập."""

    @abstractmethod
    def update_theme(self, acc_id: str, theme: str) -> None:
        """Cập nhật chủ đề giao diện của tài khoản."""

    @abstractmethod
    def calendar_add(self, acc_id: str, day_index: int, time_str: str, title: str, sub: str, ev_type: str):
        """Thêm sự kiện lịch học mới."""

    @abstractmethod
    def calendar_toggle(self, acc_id: str, event_id: str):
        """Đánh dấu hoàn thành/chưa xong sự kiện lịch học (idempotent reward)."""

    @abstractmethod
    def calendar_delete(self, acc_id: str, event_id: str):
        """Xóa sự kiện lịch học."""


# Aliases tương thích ngược và theo đặc tả kiến trúc
DataRepository = StudyRepository
Repository = StudyRepository
