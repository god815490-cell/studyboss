"""Service điều phối nghiệp vụ học tập: Upload tài liệu, Tái tạo Realm, Xóa Realm (0 raw SQL)."""

from typing import Any, Dict, List, Optional, Tuple

from core.interfaces import DocumentExtractor, LLMProvider, StudyRepository
from gateways.rag_retriever import chunk_document_by_pages
from services.tutor_service import TutorService


class StudyService:
    """Orchestrator cho Upload, Regenerate, Delete Realm (delegates Gauss sang TutorService)."""

    def __init__(
        self,
        repo: StudyRepository,
        extractor: DocumentExtractor,
        ai_gateway: LLMProvider,
        tutor_service: Optional[TutorService] = None,
    ):
        self.repo = repo
        self.extractor = extractor
        self.ai_gateway = ai_gateway
        self.tutor_service = tutor_service or TutorService(repo=repo, ai_gateway=ai_gateway)

    def extract_document(self, filename: str, content_bytes: bytes) -> Dict[str, Any]:
        return self.extractor.extract(filename, content_bytes)

    def analyze_document(self, clean_name: str, full_text: str, pages_count: int) -> Dict[str, Any]:
        return self.ai_gateway.analyze_document(clean_name, full_text, pages_count)

    def save_uploaded_realm(
        self, acc_id: str, clean_name: str, extract_meta: dict, ai_result: dict
    ) -> dict:
        doc_chunks = chunk_document_by_pages(extract_meta.get("full_text") or "")
        return self.repo.create_realm_bundle(
            acc_id=acc_id,
            clean_name=clean_name,
            extract_meta=extract_meta,
            ai_result=ai_result,
            doc_chunks=doc_chunks,
        )

    def regenerate_realm(self, acc_id: str, realm_id: str, custom_topic: str) -> dict:
        realm_prev = self.repo.get_realm_for_regeneration(acc_id, realm_id)
        if not realm_prev or not realm_prev.get("id"):
            raise LookupError("Không tìm thấy giáo trình tương ứng để tái tạo nội dung!")

        source_text = (
            custom_topic
            or realm_prev.get("raw_excerpt")
            or realm_prev.get("summary")
            or " ".join(n.get("quote", "") for n in realm_prev.get("nodes", []))
        )
        ai_result = self.ai_gateway.analyze_document(
            realm_prev["name"], source_text, realm_prev.get("pages", 10)
        )
        return self.repo.replace_realm_content(
            acc_id=acc_id,
            realm_id=realm_prev["id"],
            realm_name=realm_prev["name"],
            ai_result=ai_result,
        )

    def ask_gauss(self, acc_id: str, question: str, realm_id: str = "") -> Tuple[dict, dict]:
        # Đồng bộ động repo & ai_gateway để tương thích monkeypatch trong test
        self.tutor_service.repo = self.repo
        self.tutor_service.ai_gateway = self.ai_gateway
        return self.tutor_service.ask_gauss(acc_id, question, realm_id)

    def solve_new_problem_split(
        self, question: str, realm_id: str = "", account_id: str = "guest"
    ) -> Dict[str, Any]:
        self.tutor_service.repo = self.repo
        self.tutor_service.ai_gateway = self.ai_gateway
        return self.tutor_service.solve_new_problem_split(
            question=question, realm_id=realm_id, account_id=account_id
        )

    def ask_followup_right_pane(
        self,
        followup_question: str,
        current_context: Optional[Dict[str, Any]],
        realm_id: str = "",
        account_id: str = "guest",
    ) -> Dict[str, Any]:
        self.tutor_service.repo = self.repo
        self.tutor_service.ai_gateway = self.ai_gateway
        return self.tutor_service.ask_followup_right_pane(
            followup_question=followup_question,
            current_context=current_context,
            realm_id=realm_id,
            account_id=account_id,
        )

    def verify_solution_independently(
        self,
        question: str = "",
        steps: Optional[List[Dict[str, Any]]] = None,
        final_answer: str = "",
        *,
        conversation_id: Optional[str] = None,
        account_id: str = "guest",
    ) -> Optional[Dict[str, Any]]:
        self.tutor_service.repo = self.repo
        self.tutor_service.ai_gateway = self.ai_gateway
        if conversation_id:
            return self.tutor_service.verify_solution_independently(
                conversation_id=conversation_id, account_id=account_id
            )
        return self.tutor_service.verify_solution_stateless(
            question=question, steps=steps or [], final_answer=final_answer
        )

    def handle_smart_turn(
        self,
        message: str,
        account_id: str,
        conversation_id: Optional[str] = None,
        topic_id: Optional[str] = None,
        realm_id: Optional[str] = None,
        custom_subject_name: Optional[str] = None,
        force_new_problem: bool = False,
    ) -> Dict[str, Any]:
        self.tutor_service.repo = self.repo
        self.tutor_service.ai_gateway = self.ai_gateway
        return self.tutor_service.handle_smart_turn(
            message=message,
            account_id=account_id,
            conversation_id=conversation_id,
            topic_id=topic_id,
            realm_id=realm_id,
            custom_subject_name=custom_subject_name,
            force_new_problem=force_new_problem,
        )

    def get_gauss_tree(self, account_id: str) -> Dict[str, Any]:
        self.tutor_service.repo = self.repo
        return self.tutor_service.get_tree(account_id)

    def list_gauss_topics(self, account_id: str) -> List[Dict[str, Any]]:
        self.tutor_service.repo = self.repo
        return self.tutor_service.list_topics(account_id)

    def create_gauss_topic(
        self,
        account_id: str,
        name: str,
        accent_color: Optional[str] = None,
        realm_id: Optional[str] = None,
        custom_subject_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        self.tutor_service.repo = self.repo
        return self.tutor_service.create_topic(
            account_id,
            name,
            accent_color=accent_color,
            realm_id=realm_id,
            custom_subject_name=custom_subject_name,
        )

    def update_gauss_topic(
        self,
        account_id: str,
        topic_id: str,
        name: Optional[str] = None,
        accent_color: Optional[str] = None,
        *,
        update_subject: bool = False,
        realm_id: Optional[str] = None,
        custom_subject_name: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        self.tutor_service.repo = self.repo
        return self.tutor_service.update_topic(
            account_id,
            topic_id,
            name=name,
            accent_color=accent_color,
            update_subject=update_subject,
            realm_id=realm_id,
            custom_subject_name=custom_subject_name,
        )

    def delete_gauss_topic(
        self, account_id: str, topic_id: str, delete_conversations: bool = False
    ) -> Optional[Dict[str, Any]]:
        self.tutor_service.repo = self.repo
        return self.tutor_service.delete_topic(account_id, topic_id, delete_conversations=delete_conversations)

    def get_gauss_conversation(self, account_id: str, conv_id: str) -> Optional[Dict[str, Any]]:
        self.tutor_service.repo = self.repo
        return self.tutor_service.get_conversation(account_id, conv_id)

    def update_gauss_conversation(
        self, account_id: str, conv_id: str, title: Optional[str] = None, topic_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        self.tutor_service.repo = self.repo
        return self.tutor_service.update_conversation(account_id, conv_id, title=title, topic_id=topic_id)

    def delete_gauss_conversation(self, account_id: str, conv_id: str) -> bool:
        self.tutor_service.repo = self.repo
        return self.tutor_service.delete_conversation(account_id, conv_id)

    def delete_realm(self, acc_id: str, realm_id: str) -> Tuple[int, dict]:
        deleted_name = self.repo.delete_realm(acc_id, realm_id)
        if not deleted_name:
            return 404, {"ok": False, "message": "Không tìm thấy giáo trình này!"}
        return 200, {
            "ok": True,
            "message": f"🗑️ Đã xóa giáo trình '{deleted_name}' cùng toàn bộ Quiz/Flashcard liên quan!",
        }
