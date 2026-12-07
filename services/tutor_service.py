"""Service chuyên trách Gia sư AI Gauss: Page-RAG, trí nhớ hội thoại tách theo môn (realm_id), điểm yếu & Split AI Studio."""

import logging
from typing import Any, Dict, List, Optional, Tuple

from core.interfaces import LLMProvider, StudyRepository
from core.security import normalize_math_text, sanitize_obj
from gateways.local_fallback_gateway import RuleBasedAIGateway, classify_smart_turn_intent, is_example_request
from gateways.schemas import (
    normalize_smart_turn_result,
    normalize_split_followup_result,
    normalize_split_solve_result,
    normalize_verify_solution_result,
)

logger = logging.getLogger("studyboss.tutor_service")
MAX_CONVERSATION_EXAMPLES = 20
MAX_CONVERSATION_FOLLOWUPS = 40


class TutorService:
    """Orchestrator cho Gia sư AI Gauss — chỉ giao tiếp qua StudyRepository và LLMProvider (0 raw SQL)."""

    def __init__(self, repo: StudyRepository, ai_gateway: LLMProvider):
        self.repo = repo
        self.ai_gateway = ai_gateway
        self._offline_fallback = RuleBasedAIGateway()

    def get_weaknesses(self, acc_id: str, realm_id: str, limit: int = 3) -> List[Dict[str, Any]]:
        return self.repo.get_realm_weaknesses(acc_id, realm_id, limit=limit)

    def get_chat_history(self, acc_id: str, realm_id: str = "", limit: int = 50) -> List[Dict[str, Any]]:
        return self.repo.get_gauss_chat(acc_id, realm_id=realm_id, limit=limit)

    def ask_gauss(self, acc_id: str, question: str, realm_id: str = "") -> Tuple[dict, dict]:
        ctx = self.repo.get_realm_tutor_context(acc_id, realm_id)
        effective_realm_id = ctx.get("realm_id") or realm_id or ""
        realm_summary = ctx["summary"] or " ".join(n.get("quote", "") for n in ctx["nodes"])

        reply = self.ai_gateway.ask_tutor(
            question,
            ctx["realm_name"],
            realm_summary,
            ctx["user_name"],
            realm_context=ctx,
        )
        reply["text"] = normalize_math_text(reply.get("text", ""))
        reply["formula"] = [normalize_math_text(f) for f in (reply.get("formula") or [])]
        reply.setdefault("citations", [])
        for cite in reply["citations"]:
            if isinstance(cite, dict) and cite.get("excerpt"):
                cite["excerpt"] = normalize_math_text(cite["excerpt"])
        reply.setdefault("ai_source", "AI Engine")
        reply.setdefault("confidence_band", "medium" if reply.get("rewardable", True) else "low")
        reply["source_excerpt"] = normalize_math_text(reply.get("source_excerpt", ""))
        reply["realm_id"] = effective_realm_id

        rewardable = bool(reply.get("rewardable", True))
        reply["rewardable"] = rewardable
        user_summary = self.repo.append_chat_turn(
            acc_id=acc_id,
            realm_id=effective_realm_id,
            question=question,
            reply=reply,
            rewardable=rewardable,
        )
        return reply, user_summary

    def _load_realm_context_safe(self, account_id: str, realm_id: str) -> Tuple[Dict[str, Any], str, str, str, str]:
        """Lấy ngữ cảnh `realm_chunks` khi có chọn giáo trình (`realm_id`); trả ngữ cảnh trống nếu không chọn."""
        clean_rid = (realm_id or "").strip()
        if not clean_rid:
            try:
                user = self.repo.get_user_summary(account_id) or {}
            except Exception as exc:
                logger.warning("Không đọc được user summary cho '%s': %s", account_id, exc)
                user = {}
            return {}, "", "Kiến thức nền tảng", "", str(user.get("name") or "Học viên")
        try:
            ctx = self.repo.get_realm_tutor_context(account_id, clean_rid)
        except Exception as exc:
            logger.warning("Không đọc được ngữ cảnh realm '%s' cho '%s': %s", clean_rid, account_id, exc)
            ctx = {}
        if not isinstance(ctx, dict):
            ctx = {}
        effective_rid = str(ctx.get("realm_id") or clean_rid)
        realm_name = str(ctx.get("realm_name") or "Kiến thức nền tảng")
        nodes = ctx.get("nodes") or []
        realm_summary = str(ctx.get("summary") or " ".join(str(n.get("quote") or "") for n in nodes if isinstance(n, dict)))
        user_name = str(ctx.get("user_name") or "Học viên")
        return ctx, effective_rid, realm_name, realm_summary or "", user_name

    def solve_new_problem_split(
        self,
        question: str,
        realm_id: str = "",
        account_id: str = "guest",
    ) -> Dict[str, Any]:
        """Ô nhập BÊN TRÁI (Bài toán mới): truy xuất RAG từ `realm_chunks` và trả về JSON khớp 1-1 hai cột."""
        clean_q = (question or "").strip()
        ctx, effective_rid, realm_name, realm_summary, user_name = self._load_realm_context_safe(account_id, realm_id)

        try:
            raw_result = self.ai_gateway.solve_problem_split(
                clean_q,
                realm_name,
                realm_summary,
                user_name,
                realm_context=ctx,
            )
        except Exception as exc:
            logger.warning("Fallback solve_problem_split sang Offline RAG: %s", exc)
            raw_result = self._offline_fallback.solve_problem_split(
                clean_q,
                realm_name,
                realm_summary,
                user_name,
                realm_context=ctx,
            )

        normalized = normalize_split_solve_result(
            raw_result,
            question=clean_q,
            ai_source=str((raw_result or {}).get("ai_source") or "Gia sư Nội Bộ (Offline RAG)"),
            ai_warning=str((raw_result or {}).get("ai_warning") or ""),
            citations=(raw_result or {}).get("citations"),
            realm_id=effective_rid,
        )
        return sanitize_obj(normalized)

    def ask_followup_right_pane(
        self,
        followup_question: str,
        current_context: Optional[Dict[str, Any]],
        realm_id: str = "",
        account_id: str = "guest",
    ) -> Dict[str, Any]:
        """Ô nhập BÊN PHẢI (Hỏi thêm về bài hiện tại): tự nhận diện `explain_only` vs `add_example`."""
        clean_q = (followup_question or "").strip()
        curr = current_context if isinstance(current_context, dict) else {}
        steps = curr.get("steps") if isinstance(curr.get("steps"), list) else []
        ctx, _, realm_name, realm_summary, user_name = self._load_realm_context_safe(account_id, realm_id)

        try:
            raw_result = self.ai_gateway.ask_followup_split(
                clean_q,
                curr,
                realm_name,
                realm_summary,
                user_name,
                realm_context=ctx,
            )
        except Exception as exc:
            logger.warning("Fallback ask_followup_split sang Offline RAG: %s", exc)
            raw_result = self._offline_fallback.ask_followup_split(
                clean_q,
                curr,
                realm_name,
                realm_summary,
                user_name,
                realm_context=ctx,
            )

        normalized = normalize_split_followup_result(
            raw_result,
            followup_question=clean_q,
            ai_source=str((raw_result or {}).get("ai_source") or "Gia sư Nội Bộ (Offline RAG)"),
            ai_warning=str((raw_result or {}).get("ai_warning") or ""),
            max_step_no=len(steps),
            fallback_mode="add_example" if is_example_request(clean_q) else "explain_only",
        )
        return sanitize_obj(normalized)

    def verify_solution_stateless(
        self,
        question: str,
        steps: List[Dict[str, Any]],
        final_answer: str,
    ) -> Dict[str, Any]:
        """Kiểm chứng độc lập không cần lưu DB (tương thích ngược payload {question, steps, final_answer})."""
        clean_q = (question or "").strip()
        step_list = steps if isinstance(steps, list) else []
        clean_ans = (final_answer or "").strip()

        try:
            raw_result = self.ai_gateway.verify_solution(clean_q, step_list, clean_ans)
        except Exception as exc:
            logger.warning("Fallback verify_solution sang Offline: %s", exc)
            raw_result = self._offline_fallback.verify_solution(clean_q, step_list, clean_ans)

        normalized = normalize_verify_solution_result(
            raw_result,
            ai_source=str((raw_result or {}).get("ai_source") or "Bộ Kiểm Chứng Nội Bộ (Offline)"),
            ai_warning=str((raw_result or {}).get("ai_warning") or ""),
        )
        return sanitize_obj(normalized)

    def verify_solution_independently(
        self,
        conversation_id: str,
        account_id: str,
    ) -> Optional[Dict[str, Any]]:
        """Kiểm chứng độc lập bài chính trong `conversation_id` (chống IDOR) và lưu kết quả vào `state_json`."""
        conv = self.repo.get_gauss_conversation(account_id, conversation_id)
        if not conv:
            return None

        state = dict(conv.get("state") or {})
        question = str(state.get("question") or state.get("problem_title") or conv.get("title") or "")
        steps = state.get("steps") if isinstance(state.get("steps"), list) else []
        final_answer = str(state.get("final_answer") or "")

        verified = self.verify_solution_stateless(question, steps, final_answer)
        state["independent_verification"] = verified
        updated_conv = self.repo.update_gauss_conversation(account_id, conversation_id, state=state)
        return {
            **verified,
            "conversation_id": conversation_id,
            "conversation": updated_conv or conv,
        }

    # ==================== 3-TIER TREE (SUBJECTS -> TOPICS -> CONVERSATIONS) CRUD (IDOR-SAFE) ====================

    def get_tree(self, account_id: str) -> Dict[str, Any]:
        return self.repo.get_gauss_tree(account_id)

    def list_topics(self, account_id: str) -> List[Dict[str, Any]]:
        return self.repo.list_gauss_topics(account_id)

    def create_topic(
        self,
        account_id: str,
        name: str,
        accent_color: Optional[str] = None,
        realm_id: Optional[str] = None,
        custom_subject_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self.repo.create_gauss_topic(
            account_id,
            name,
            accent_color=accent_color,
            realm_id=realm_id,
            custom_subject_name=custom_subject_name,
        )

    def update_topic(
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
        return self.repo.update_gauss_topic(
            account_id,
            topic_id,
            name=name,
            accent_color=accent_color,
            update_subject=update_subject,
            realm_id=realm_id,
            custom_subject_name=custom_subject_name,
        )

    def delete_topic(
        self,
        account_id: str,
        topic_id: str,
        delete_conversations: bool = False,
    ) -> Optional[Dict[str, Any]]:
        return self.repo.delete_gauss_topic(account_id, topic_id, delete_conversations=delete_conversations)

    def get_conversation(self, account_id: str, conv_id: str) -> Optional[Dict[str, Any]]:
        return self.repo.get_gauss_conversation(account_id, conv_id)

    def update_conversation(
        self,
        account_id: str,
        conv_id: str,
        title: Optional[str] = None,
        topic_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        return self.repo.update_gauss_conversation(account_id, conv_id, title=title, topic_id=topic_id)

    def delete_conversation(self, account_id: str, conv_id: str) -> bool:
        return self.repo.delete_gauss_conversation(account_id, conv_id)

    # ==================== 1-CALL SMART INTENT ROUTING + AUTO 3-TIER GROUPING ====================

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
        """1 lượt gọi LLM điều hướng thông minh + tự động gom Môn học/Chủ đề & lưu `state_json` vào SQLite."""
        clean_msg = (message or "").strip()
        clean_conv_id = (conversation_id or "").strip() or None
        clean_topic_id = (topic_id or "").strip() or None
        clean_realm_id = (realm_id or "").strip()
        clean_custom_subject = (custom_subject_name or "").strip()[:80] or None

        # Kiểm tra quyền sở hữu `conversation_id`, `topic_id`, và `realm_id` (chống IDOR)
        active_conv: Optional[Dict[str, Any]] = None
        if clean_conv_id and not force_new_problem:
            active_conv = self.repo.get_gauss_conversation(account_id, clean_conv_id)
            if not active_conv:
                raise LookupError("Không tìm thấy phiên bài toán hoặc bạn không có quyền truy cập.")

        selected_topic: Optional[Dict[str, Any]] = None
        if clean_topic_id:
            selected_topic = self.repo.get_gauss_topic(account_id, clean_topic_id)
            if not selected_topic:
                raise LookupError("Không tìm thấy thư mục chủ đề hoặc bạn không có quyền truy cập.")

        if clean_realm_id and not self.repo.account_owns_realm(account_id, clean_realm_id):
            raise LookupError("Không tìm thấy môn học/giáo trình hoặc bạn không có quyền truy cập.")

        # Xác định phạm vi RAG: ưu tiên `realm_id` gắn với `topic` đang chọn (hoặc bài đang mở), rồi tới `realm_id` truyền vào
        rag_realm_id = ""
        if selected_topic:
            if selected_topic.get("realm_id"):
                rag_realm_id = str(selected_topic["realm_id"])
            elif not selected_topic.get("custom_subject_name") and clean_realm_id:
                rag_realm_id = clean_realm_id
        elif active_conv and not force_new_problem:
            rag_realm_id = str(active_conv.get("realm_id") or clean_realm_id or "")
        elif clean_realm_id:
            rag_realm_id = clean_realm_id

        tree_before = self.repo.get_gauss_tree(account_id)
        existing_topics_rows = tree_before.get("topics") or []
        existing_topic_names = [t["name"] for t in existing_topics_rows]
        existing_subjects_summary = [
            {
                "name": s["name"],
                "type": s["type"],
                "realm_id": s.get("realm_id"),
                "custom_subject_name": s.get("custom_subject_name"),
                "topics": [t["name"] for t in (s.get("topics") or [])],
            }
            for s in (tree_before.get("subjects") or [])
        ]

        current_state = (active_conv.get("state") or {}) if active_conv else None
        has_conv = bool(active_conv and current_state)

        ctx, effective_rid, realm_name, realm_summary, user_name = self._load_realm_context_safe(account_id, rag_realm_id)
        display_subject_hint = (
            realm_name
            if effective_rid
            else (
                selected_topic["subject_name"]
                if (selected_topic and selected_topic.get("subject_type") != "free")
                else (clean_custom_subject or "Kiến thức nền tảng")
            )
        )
        default_subject_label = (
            display_subject_hint
            if display_subject_hint not in ("", "Kiến thức nền tảng", "Tự do / Ngoài giáo trình")
            else "Tự do"
        )

        try:
            raw_turn = self.ai_gateway.smart_turn(
                clean_msg,
                existing_topics=existing_topic_names,
                existing_subjects=existing_subjects_summary,
                current_state=current_state,
                realm_name=display_subject_hint,
                realm_summary=realm_summary,
                user_name=user_name,
                realm_context=ctx,
                force_new_problem=bool(force_new_problem),
            )
        except Exception as exc:
            logger.warning("Fallback smart_turn sang Offline RAG: %s", exc)
            raw_turn = self._offline_fallback.smart_turn(
                clean_msg,
                existing_topics=existing_topic_names,
                existing_subjects=existing_subjects_summary,
                current_state=current_state,
                realm_name=display_subject_hint,
                realm_summary=realm_summary,
                user_name=user_name,
                realm_context=ctx,
                force_new_problem=bool(force_new_problem),
            )

        steps_existing = (current_state.get("steps") or []) if isinstance(current_state, dict) else []
        fallback_intent = classify_smart_turn_intent(
            clean_msg,
            has_active_conversation=has_conv,
            force_new_problem=bool(force_new_problem),
        )
        turn = sanitize_obj(
            normalize_smart_turn_result(
                raw_turn,
                message=clean_msg,
                force_new_problem=bool(force_new_problem),
                has_active_conversation=has_conv,
                ai_source=str((raw_turn or {}).get("ai_source") or "Gia sư Nội Bộ (Offline RAG)"),
                ai_warning=str((raw_turn or {}).get("ai_warning") or ""),
                citations=(raw_turn or {}).get("citations"),
                existing_topics=existing_topic_names,
                existing_subjects=existing_subjects_summary,
                default_subject=default_subject_label,
                max_step_no=len(steps_existing),
                realm_id=effective_rid,
                fallback_intent=fallback_intent,
            )
        )
        intent = turn["intent"]

        if intent == "new_problem" or not active_conv:
            if selected_topic:
                target_topic = selected_topic
            else:
                target_realm_id: Optional[str] = None
                target_custom_subject: Optional[str] = None
                if clean_realm_id:
                    target_realm_id = clean_realm_id
                elif clean_custom_subject:
                    target_custom_subject = clean_custom_subject
                else:
                    sug_subj = str(turn.get("suggested_subject") or "").strip()
                    sug_low = sug_subj.casefold()
                    if sug_subj and sug_low not in ("tự do", "tu do", "tự do / ngoài giáo trình", "kiến thức nền tảng"):
                        matched_realm = next(
                            (
                                s
                                for s in existing_subjects_summary
                                if s["type"] == "realm" and str(s["name"]).casefold() == sug_low
                            ),
                            None,
                        )
                        if matched_realm:
                            target_realm_id = str(matched_realm["realm_id"])
                        else:
                            matched_custom = next(
                                (
                                    s
                                    for s in existing_subjects_summary
                                    if s["type"] == "custom" and str(s["name"]).casefold() == sug_low
                                ),
                                None,
                            )
                            target_custom_subject = str(matched_custom["name"]) if matched_custom else sug_subj

                target_topic = self.repo.find_or_create_gauss_topic(
                    account_id,
                    turn.get("suggested_topic") or "Chưa phân loại",
                    realm_id=target_realm_id,
                    custom_subject_name=target_custom_subject,
                )

            final_rid = effective_rid or (target_topic.get("realm_id") or "")
            new_state = {
                "question": normalize_math_text(clean_msg),
                "title": turn["title"],
                "problem_title": turn["problem_title"],
                "problem_summary": turn["problem_summary"],
                "steps": turn["steps"],
                "final_answer": turn["final_answer"],
                "verification": turn["verification"],
                "common_mistakes": turn["common_mistakes"],
                "confidence_band": turn["confidence_band"],
                "ai_source": turn["ai_source"],
                "ai_warning": turn.get("ai_warning", ""),
                "citations": turn.get("citations", []),
                "realm_id": final_rid,
                "custom_subject_name": target_topic.get("custom_subject_name"),
                "subject_name": target_topic.get("subject_name") or "Tự do / Ngoài giáo trình",
                "subject_type": target_topic.get("subject_type") or "free",
                "has_rag": bool(target_topic.get("has_rag") or effective_rid),
                "examples": [],
                "followups": [],
                "independent_verification": None,
                "last_intent": "new_problem",
            }
            saved_conv = self.repo.create_gauss_conversation(
                account_id,
                target_topic["id"],
                turn["title"],
                new_state,
            )
            fresh_tree = self.repo.get_gauss_tree(account_id)
            return {
                "intent": "new_problem",
                "turn": turn,
                "topic": target_topic,
                "conversation": saved_conv,
                "topics": fresh_tree["topics"],
                "tree": fresh_tree,
            }

        state_copy = dict(current_state or {})
        state_copy.setdefault("examples", [])
        state_copy.setdefault("followups", [])

        if intent == "add_example":
            ex_idx = len(state_copy["examples"]) + 1
            ex_item = {
                "example_index": ex_idx,
                "example_title": turn["example_title"],
                "example_problem": turn["example_problem"],
                "steps": turn["steps"],
                "final_answer": turn["final_answer"],
                "takeaway": turn["takeaway"],
                "ai_source": turn["ai_source"],
                "ai_warning": turn.get("ai_warning", ""),
            }
            state_copy["examples"] = [*state_copy["examples"], ex_item][-MAX_CONVERSATION_EXAMPLES:]
            state_copy["last_intent"] = "add_example"
            saved_conv = self.repo.update_gauss_conversation(account_id, active_conv["id"], state=state_copy)
            fresh_tree = self.repo.get_gauss_tree(account_id)
            return {
                "intent": "add_example",
                "turn": {**turn, "example_index": ex_idx},
                "conversation": saved_conv,
                "topics": fresh_tree["topics"],
                "tree": fresh_tree,
            }

        fu_item = {
            "question": normalize_math_text(clean_msg),
            "related_step_no": turn.get("related_step_no"),
            "answer_title": turn["answer_title"],
            "explanation_text": turn["explanation_text"],
            "quick_tip": turn["quick_tip"],
            "citation": turn["citation"],
            "ai_source": turn["ai_source"],
            "ai_warning": turn.get("ai_warning", ""),
        }
        state_copy["followups"] = [*state_copy["followups"], fu_item][-MAX_CONVERSATION_FOLLOWUPS:]
        state_copy["last_intent"] = "explain_followup"
        saved_conv = self.repo.update_gauss_conversation(account_id, active_conv["id"], state=state_copy)
        fresh_tree = self.repo.get_gauss_tree(account_id)
        return {
            "intent": "explain_followup",
            "turn": turn,
            "conversation": saved_conv,
            "topics": fresh_tree["topics"],
            "tree": fresh_tree,
        }
