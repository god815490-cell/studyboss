"""Offline / Rule-based AIGateway implementation dùng làm fallback & mock test."""

import asyncio
import re
from typing import Any, AsyncIterator, Dict, List, Tuple

from core.interfaces import AIGateway
from gateways.schemas import validate_ai_analysis

MAX_GAUSS_QUESTION_CHARS = 1_000


class RuleBasedAIGateway(AIGateway):
    """AI Nội bộ trích xuất Cloze động và Gia sư Gauss rule-based (không cần Internet/API Key)."""

    def analyze_document(self, clean_name: str, full_text: str, pages_count: int) -> Dict[str, Any]:
        cleaned_text = re.sub(r"\[Trang \d+\]", "\n", full_text or "")
        raw_sents = re.split(r"(?<=[.!?])\s+|\n+", cleaned_text)
        cleaned_sents = [re.sub(r"\s+", " ", s).strip(" -•*\t") for s in raw_sents]
        cleaned_sents = [s for s in cleaned_sents if 18 <= len(s) <= 280]

        def_keywords = [
            "được định nghĩa là", "được gọi là", "được cấu tạo", "chính là",
            "bao gồm", "công thức", "gọi là", "nguyên lý", "đặc điểm",
            "phân loại", "ý nghĩa", "thuộc về", "bằng", "là",
            "is defined as", "refers to", "consists of", "is known as",
            "is called", "includes", "formula", "means", "is an", "is a", "are",
        ]
        kw_pattern = re.compile(r"\b(" + "|".join(re.escape(k) for k in def_keywords) + r")\b", re.IGNORECASE)

        definition_pairs: List[Tuple[str, str, str]] = []
        seen_terms = set()

        for sent in cleaned_sents:
            if not kw_pattern.search(sent):
                continue
            for kw in def_keywords:
                m = re.search(r"\b" + re.escape(kw) + r"\b", sent, re.IGNORECASE)
                if not m:
                    continue
                left = sent[:m.start()].strip(" :,-–—")
                right = sent[m.end():].strip(" .,:;-–—")
                matched_kw = m.group(0)

                if len(left) >= 2 and len(right) >= 8 and len(left.split()) <= 10:
                    norm_term = left.lower()
                    if norm_term not in seen_terms:
                        seen_terms.add(norm_term)
                        definition_pairs.append((left, f"{matched_kw} {right}", sent))
                        break
                elif kw == "công thức" and len(right) >= 8:
                    term_label = f"Công thức ({sent[:42]}...)" if len(sent) > 45 else f"Công thức: {left or clean_name}"
                    if term_label.lower() not in seen_terms:
                        seen_terms.add(term_label.lower())
                        definition_pairs.append((term_label, right, sent))
                        break

        if len(definition_pairs) < 5:
            raise ValueError(
                f"Tài liệu '{clean_name}' có quá ít câu định nghĩa hoặc công thức "
                f"(chỉ tìm thấy {len(definition_pairs)}/5 câu chứa từ khóa định nghĩa tiếng Việt/Anh như 'là', 'bao gồm', 'is defined as', 'consists of'...). "
                "Hệ thống không tự bịa câu hỏi mẫu. Vui lòng tải tài liệu đầy đủ hơn hoặc cấu hình biến môi trường GEMINI_API_KEY."
            )

        selected_pairs = definition_pairs[:10]
        all_defs = [p[1] for p in selected_pairs]

        quiz_bank = []
        flashcards = []

        for idx, (term, definition, original_sent) in enumerate(selected_pairs):
            q_id = idx + 1
            distractors = [d for d in all_defs if d != definition]
            wrong_opts = []
            for offset in range(len(distractors)):
                cand = distractors[(idx + offset) % len(distractors)]
                if cand not in wrong_opts:
                    wrong_opts.append(cand)
                if len(wrong_opts) == 3:
                    break
            while len(wrong_opts) < 3:
                wrong_opts.append(f"Mệnh đề không khớp với định nghĩa của {term}")

            options = [definition, wrong_opts[0], wrong_opts[1], wrong_opts[2]]
            correct_idx = q_id % 4
            options[0], options[correct_idx] = options[correct_idx], options[0]

            if idx % 2 == 0:
                q_text = f"Điền vào chỗ trống theo tài liệu '{clean_name}': « {term} _____ »"
            else:
                q_text = f"Theo tài liệu '{clean_name}', mệnh đề nào mô tả đúng về « {term} »?"

            quiz_bank.append({
                "id": q_id,
                "chapter": f"CH.{(idx // 3) + 1} · {clean_name.upper()[:18]}",
                "question": q_text,
                "options": options,
                "correct": correct_idx,
                "explanation": f"Trích nguyên văn từ tài liệu: « {original_sent} »",
            })

            flashcards.append({
                "id": q_id,
                "tag": f"TRÍCH XUẤT · {clean_name.upper()[:14]}",
                "front": term,
                "prompt": f"Nội dung định nghĩa / công thức của « {term} » là gì?",
                "back": original_sent,
            })

        doc_summary = (
            f"Tài liệu '{clean_name}' ({pages_count} trang) đã trích xuất {len(selected_pairs)} khái niệm trọng tâm: "
            + "; ".join(p[0] for p in selected_pairs[:4]) + "."
        )

        nodes = [
            {"num": 1, "name": f"Nền tảng {clean_name[:14]}", "area": "ẢI 1 · KHÁI NIỆM CỐT LÕI", "boss_id": "slime", "boss_name": f"Slime {clean_name[:10]}", "status": "current", "quiz_count": len(quiz_bank), "fc_count": len(flashcards), "accuracy": 0, "quote": selected_pairs[0][2]},
            {"num": 2, "name": "Định nghĩa & Cấu trúc", "area": "ẢI 2 · SA MẠC LÝ THUYẾT", "boss_id": "dragon", "boss_name": f"Rồng {clean_name[:10]}", "status": "locked", "quiz_count": len(quiz_bank), "fc_count": len(flashcards), "accuracy": 0, "quote": selected_pairs[1][2]},
            {"num": 3, "name": "Cơ chế & Công thức", "area": "ẢI 3 · ĐẦM LẦY VẬN DỤNG", "boss_id": "hydra", "boss_name": f"Hydra {clean_name[:10]}", "status": "locked", "quiz_count": len(quiz_bank), "fc_count": len(flashcards), "accuracy": 0, "quote": selected_pairs[2][2]},
            {"num": 4, "name": "Lâu đài Tổng ôn Cuối kỳ", "area": "ẢI 4 · ĐỈNH CAO ÔN THI", "boss_id": "titan", "boss_name": f"Titan {clean_name[:10]}", "status": "boss_locked", "quiz_count": len(quiz_bank), "fc_count": len(flashcards), "accuracy": 0, "quote": selected_pairs[3][2]},
        ]

        raw_result = {
            "symbol": r"$\Omega$",
            "summary": doc_summary,
            "boss": {
                "name": f"Rồng {clean_name[:16]}",
                "svg_type": "dragon",
                "weakness": f"Nắm vững {len(selected_pairs)} định nghĩa cốt lõi trong {clean_name}",
                "quote": f"Ngươi đã nắm vững toàn bộ kiến thức trong '{clean_name}' chưa?",
                "hp": 900,
                "max_hp": 900,
                "reward_xp": 300,
                "reward_gold": 150,
            },
            "nodes": nodes,
            "quiz_bank": quiz_bank,
            "flashcards": flashcards,
            "ai_source": "AI Nội Bộ (Trích xuất Cloze động 100% từ văn bản)",
            "ai_warning": "",
        }
        return validate_ai_analysis(raw_result)

    async def analyze_document_batch_async(
        self, clean_name: str, chunks: List[str], pages_count: int
    ) -> AsyncIterator[Dict[str, Any]]:
        tasks = [
            asyncio.to_thread(self.analyze_document, f"{clean_name} (Phần {idx + 1})", chunk, pages_count)
            for idx, chunk in enumerate(chunks)
        ]
        for coro in asyncio.as_completed(tasks):
            yield await coro

    def ask_tutor(self, question: str, realm_name: str, realm_summary: str, user_name: str) -> Dict[str, Any]:
        clean_q = (question or "").strip()[:MAX_GAUSS_QUESTION_CHARS]
        q_lower = clean_q.lower()
        if "cos(3x)" in q_lower:
            reply = {
                "role": "assistant",
                "text": f"Chào {user_name}! Để tính đạo hàm của $\\cos(3x)$, ta mở lớp vỏ ngoài là hàm $\\cos(u) \\to -\\sin(u)$, rồi nhân với đạo hàm lớp ruột $(3x)' = 3$:",
                "formula": [
                    r"$$\text{Lớp ngoài: } (\cos u)' = -\sin(u) = -\sin(3x)$$",
                    r"$$\text{Lớp trong: } (3x)' = 3$$",
                    r"$$\Rightarrow \frac{d}{dx}[\cos(3x)] = -3\sin(3x)$$",
                ],
                "rewardable": True,
            }
        elif "sin(x^2 + 1)" in q_lower or "sin(x² + 1)" in q_lower:
            reply = {
                "role": "assistant",
                "text": f"Bài toán $\\sin(x^2 + 1)$ là ví dụ kinh điển của quy tắc búp bê Nga! Hàm ngoài là $\\sin(u)$, còn hàm trong là $u = x^2 + 1$:",
                "formula": [
                    r"$$\text{Lớp ngoài: } (\sin u)' = \cos(x^2 + 1)$$",
                    r"$$\text{Lớp trong: } (x^2 + 1)' = 2x$$",
                    r"$$\Rightarrow \frac{d}{dx}[\sin(x^2 + 1)] = 2x \cdot \cos(x^2 + 1)$$",
                ],
                "rewardable": True,
            }
        elif "e^{3x}" in q_lower or "e^(3x)" in q_lower or "e^3x" in q_lower:
            reply = {
                "role": "assistant",
                "text": r"Với hàm số $y = e^{3x}$, áp dụng quy tắc đạo hàm hàm mũ hợp: $(e^u)' = u'\cdot e^u$ với $u = 3x$ và $u' = 3$.",
                "formula": [
                    r"$$u = 3x \Rightarrow u' = 3$$",
                    r"$$y' = 3\cdot e^{3x}$$",
                ],
                "rewardable": True,
            }
        elif "e^(sin 2x)" in q_lower or "e^{sin 2x}" in q_lower or r"e^{\sin 2x}" in q_lower:
            reply = {
                "role": "assistant",
                "text": r"Với hàm mũ hợp $e^{\sin(2x)}$, bạn có tới 3 lớp búp bê Nga lồng nhau: lớp ngoài cùng là $e^u$, lớp giữa là $\sin(v)$ và lớp trong cùng là $2x$:",
                "formula": [
                    r"$$\text{Bước 1 (Hàm mũ): } \left(e^{\sin 2x}\right)' = e^{\sin 2x} \cdot (\sin 2x)'$$",
                    r"$$\text{Bước 2 (Hàm lượng giác): } (\sin 2x)' = \cos(2x) \cdot (2x)' = 2\cos(2x)$$",
                    r"$$\Rightarrow \text{Kết quả: } 2\cos(2x) \cdot e^{\sin 2x}$$",
                ],
                "rewardable": True,
            }
        elif "từng phần" in q_lower or "tích phân" in q_lower:
            reply = {
                "role": "assistant",
                "text": f"Trong học phần **{realm_name}**, khi gặp tích phân từng phần $\\int u\\,dv = u\\cdot v - \\int v\\,du$, bạn cứ nhớ khẩu quyết chọn $u$: **Nhất Lô ($\\ln x$) – Nhì Đa ($x^n$) – Tam Lượng ($\\sin x, \\cos x$) – Tứ Mũ ($e^x$)**.",
                "formula": [
                    r"$$\text{Bước 1: Đặt } u \text{ theo thứ tự ưu tiên} \Rightarrow du = u'(x)\,dx$$",
                    r"$$\text{Bước 2: Phần còn lại là } dv \Rightarrow \text{nguyên hàm } v = \int dv$$",
                    r"$$\text{Bước 3: Ráp công thức } \int u\,dv = u\cdot v - \int v\,du$$",
                ],
                "rewardable": True,
            }
        elif "giới hạn" in q_lower or "lim" in q_lower:
            reply = {
                "role": "assistant",
                "text": f"Khi gặp giới hạn dạng vô định 0/0 hoặc vô cùng, vũ khí mạnh nhất của {user_name} là **Quy tắc L'Hôpital** hoặc dùng vô cùng bé tương đương:",
                "formula": [
                    r"$$\lim_{x \to 0} \frac{\sin(kx)}{x} = \lim_{x \to 0} k \cdot \frac{\sin(kx)}{kx} = k$$",
                    r"$$\text{Hoặc L'Hôpital: } \lim_{x \to a} \frac{f(x)}{g(x)} = \lim_{x \to a} \frac{f'(x)}{g'(x)}$$",
                ],
                "rewardable": True,
            }
        else:
            reply = {
                "role": "assistant",
                "text": (
                    f"Mình chưa có đủ dữ liệu để trả lời chính xác câu hỏi "
                    f"“{clean_q}”. Bạn hãy cấu hình GEMINI_API_KEY hoặc hỏi về "
                    "một khái niệm/công thức có trong giáo trình."
                ),
                "formula": [],
                "rewardable": False,
            }
        reply["ai_warning"] = "(Chưa cấu hình Gemini; đang dùng Gia sư Nội Bộ)"
        return reply
