"""Abstract Base Classes (Program to an Interface) cho các thành phần dễ thay đổi."""

from abc import ABC, abstractmethod
from typing import Any, AsyncIterator, Dict, List, Optional


class DocumentExtractor(ABC):
    """Interface trích xuất văn bản an toàn từ file upload."""

    @abstractmethod
    def extract(self, filename: str, content_bytes: bytes) -> Dict[str, Any]:
        """Trích xuất text và metadata (total_pages, analyzed_pages, was_truncated)."""


class AIGateway(ABC):
    """Interface giao tiếp với LLM / AI Engine để dễ dàng hoán đổi hoặc mock."""

    @abstractmethod
    def analyze_document(self, clean_name: str, full_text: str, pages_count: int) -> Dict[str, Any]:
        """Phân tích tài liệu học tập thành boss, nodes, quiz_bank, flashcards."""

    @abstractmethod
    async def analyze_document_batch_async(
        self, clean_name: str, chunks: List[str], pages_count: int
    ) -> AsyncIterator[Dict[str, Any]]:
        """Xử lý bất đồng bộ nhiều đoạn văn bản và yield kết quả ngay khi từng đoạn xong."""

    @abstractmethod
    def ask_tutor(self, question: str, realm_name: str, realm_summary: str, user_name: str) -> Dict[str, Any]:
        """Trả lời câu hỏi học viên dưới vai trò Gia sư AI."""


class DataRepository(ABC):
    """Interface truy xuất dữ liệu (SQLite, PostgreSQL, In-Memory)."""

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
        """Lấy toàn bộ state phục vụ render trang."""
