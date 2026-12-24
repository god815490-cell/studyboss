"""Service điều phối nghiệp vụ học tập: Upload tài liệu, Tái tạo Realm, Xóa Realm (0 raw SQL)."""

from typing import Any, Dict, List, Optional, Tuple

from core.interfaces import DocumentExtractor, LLMProvider, StudyRepository
from gateways.local_fallback_gateway import build_baseline_chapter_summary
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

    def analyze_document(
        self,
        clean_name: str,
        full_text: str,
        pages_count: int,
        chapters: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        try:
            return self.ai_gateway.analyze_document(clean_name, full_text, pages_count, chapters=chapters)
        except TypeError:
            return self.ai_gateway.analyze_document(clean_name, full_text, pages_count)

    def generate_chapter_summary(
        self,
        realm_id: str,
        node_id: int,
        account_id: str,
        force_refresh: bool = False,
    ) -> Optional[Dict[str, Any]]:
        """Sinh hoặc trả từ cache DB bản tóm tắt chi tiết cho 1 chương cụ thể (chống 429 & IDOR)."""
        ctx = self.repo.get_node_and_chunks_for_summary(account_id, realm_id, node_id)
        if not ctx:
            return None

        realm = ctx["realm"]
        node = ctx["node"]
        chunks = ctx["chunks"]

        # Cache hit: đã có bản tóm tắt đã sinh/lưu trong DB và không yêu cầu làm mới
        if (
            not force_refresh
            and node.get("chapter_summary")
            and node.get("summary_updated_at")
        ):
            overview = node.get("chapter_overview") or node["chapter_summary"].split("\n", 1)[0][:260]
            return {
                "node_id": int(node["id"]),
                "num": int(node["num"]),
                "realm_id": realm["id"],
                "title": node.get("name") or f"Chương {node['num']}",
                "page_start": node["page_start"],
                "page_end": node["page_end"],
                "overview": overview,
                "detailed_summary": node["chapter_summary"],
                "chapter_summary": node["chapter_summary"],
                "concepts": node.get("concepts") or [],
                "formulas": node.get("formulas") or [],
                "key_points": node.get("key_points") or [],
                "pitfalls": node.get("pitfalls") or [],
                "citations": node.get("summary_citations") or [],
                "summary_citations": node.get("summary_citations") or [],
                "summary_source": node.get("summary_source") or "AI Cache",
                "summary_updated_at": node.get("summary_updated_at") or "",
                "ai_warning": "",
                "cached": True,
            }

        # Nếu giáo trình mẫu chưa có realm_chunks, tạo chunk tạm từ raw_excerpt/summary/quote
        effective_chunks = list(chunks)
        if not effective_chunks:
            fallback_text = (
                str(node.get("quote") or "").strip()
                or str(realm.get("raw_excerpt") or "").strip()
                or str(realm.get("summary") or "").strip()
            )
            if fallback_text:
                effective_chunks = [{
                    "page_num": node["page_start"],
                    "chunk_index": 0,
                    "content": fallback_text,
                }]

        try:
            gen = self.ai_gateway.summarize_chapter(
                realm_name=str(realm.get("name") or ""),
                chapter_title=str(node.get("name") or f"Chương {node['num']}"),
                page_start=node["page_start"],
                page_end=node["page_end"],
                chunks=effective_chunks,
                chapter_quote=str(node.get("quote") or ""),
            )
        except NotImplementedError:
            gen = build_baseline_chapter_summary(
                chapter_title=str(node.get("name") or f"Chương {node['num']}"),
                page_start=node["page_start"],
                page_end=node["page_end"],
                chunks=effective_chunks,
                chapter_quote=str(node.get("quote") or ""),
                summary_source="Tóm tắt Offline (Trích xuất trọng tâm)",
            )

        # Nếu cloud AI lỗi tạm và rơi xuống Offline fallback (có ai_warning), trả về ngay KHÔNG lưu cache vĩnh viễn
        if str(gen.get("ai_warning") or "").strip():
            return {
                "node_id": int(node["id"]),
                "num": int(node["num"]),
                "realm_id": realm["id"],
                "title": node.get("name") or f"Chương {node['num']}",
                "page_start": node["page_start"],
                "page_end": node["page_end"],
                "overview": gen["overview"],
                "detailed_summary": gen["detailed_summary"],
                "chapter_summary": gen["detailed_summary"],
                "concepts": gen.get("concepts") or [],
                "formulas": gen.get("formulas") or [],
                "key_points": gen["key_points"],
                "pitfalls": gen["pitfalls"],
                "citations": gen["citations"],
                "summary_citations": gen["citations"],
                "summary_source": gen["summary_source"],
                "summary_updated_at": "",
                "ai_warning": gen["ai_warning"],
                "cached": False,
            }

        updated_node = self.repo.update_node_summary(
            account_id,
            realm_id,
            node_id,
            overview=gen["overview"],
            chapter_summary=gen["detailed_summary"],
            concepts=gen.get("concepts") or [],
            formulas=gen.get("formulas") or [],
            key_points=gen["key_points"],
            pitfalls=gen["pitfalls"],
            summary_citations=gen["citations"],
            summary_source=gen["summary_source"],
        )
        if not updated_node:
            return None

        return {
            "node_id": int(updated_node["id"]),
            "num": int(updated_node["num"]),
            "realm_id": realm["id"],
            "title": updated_node.get("name") or f"Chương {updated_node['num']}",
            "page_start": updated_node["page_start"],
            "page_end": updated_node["page_end"],
            "overview": updated_node.get("chapter_overview") or gen["overview"],
            "detailed_summary": updated_node["chapter_summary"],
            "chapter_summary": updated_node["chapter_summary"],
            "concepts": updated_node.get("concepts") or [],
            "formulas": updated_node.get("formulas") or [],
            "key_points": updated_node.get("key_points") or [],
            "pitfalls": updated_node.get("pitfalls") or [],
            "citations": updated_node.get("summary_citations") or [],
            "summary_citations": updated_node.get("summary_citations") or [],
            "summary_source": updated_node.get("summary_source") or gen["summary_source"],
            "summary_updated_at": updated_node.get("summary_updated_at") or "",
            "ai_warning": str(gen.get("ai_warning") or ""),
            "cached": False,
        }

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
