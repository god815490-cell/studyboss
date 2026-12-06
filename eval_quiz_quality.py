"""
eval_quiz_quality.py — Benchmark A/B chất lượng Quiz StudyBoss 3.1 (Offline NLP v2 / Mock V2 Pipeline / Online).

Cách chạy:
    python eval_quiz_quality.py --mode offline
    python eval_quiz_quality.py --mode mock
    python eval_quiz_quality.py --mode online
"""

import argparse
import os
import re
import statistics
import sys
from typing import Any, Dict, List

from gateways.quiz_quality_gate import BANNED_OPTION_RE, CLOZE_TEMPLATE_RE, check_latex_balanced

SAMPLE_MATH_DOC = r"""
Chương 1: Giới hạn và Liên tục.
Giới hạn cơ bản lượng giác được định nghĩa là $\lim_{x \to 0} \frac{\sin(kx)}{x} = k$.
Quy tắc L'Hôpital áp dụng cho dạng vô định $0/0$ hoặc $\infty/\infty$: $\lim_{x \to a} \frac{f(x)}{g(x)} = \lim_{x \to a} \frac{f'(x)}{g'(x)}$ nếu tồn tại giới hạn vế phải.

Chương 2: Đạo hàm và Quy tắc chuỗi.
Quy tắc chuỗi (Chain Rule) cho hàm hợp $y = f(g(x))$ là $\frac{dy}{dx} = f'(g(x)) \cdot g'(x)$.
Đạo hàm của $y = \sin(x^2)$ bằng $2x\cos(x^2)$, học viên thường quên nhân $2x$.
Đạo hàm hàm mũ hợp: $(e^{u(x)})' = u'(x) \cdot e^{u(x)}$.
Đạo hàm logarit hợp: $(\ln u(x))' = \frac{u'(x)}{u(x)}$.

Chương 3: Tích phân và Đổi biến số.
Phương pháp đổi biến số là kỹ thuật đặt $u = g(x) \Rightarrow du = g'(x)\,dx$ để đưa $\int f(g(x))g'(x)\,dx$ về $\int f(u)\,du$.
Công thức tích phân từng phần: $\int u\,dv = u\cdot v - \int v\,du$ với thứ tự ưu tiên chọn $u$ là Nhất Lô - Nhì Đa - Tam Lượng - Tứ Mũ.

Chương 4: Ứng dụng Tích phân.
Công thức Newton - Leibniz là $\int_a^b f(x)\,dx = F(b) - F(a)$ với $F'(x) = f(x)$.
Thể tích vật thể tròn xoay quanh trục Ox bằng $V = \pi \int_a^b [f(x)]^2\,dx$.
"""

SAMPLE_CS_DOC = r"""
Chương 1: Tổng quan Học máy (Machine Learning).
Học có giám sát (Supervised Learning) sử dụng dữ liệu đã gắn nhãn để học ánh xạ từ đầu vào sang đầu ra, gồm bài toán Phân loại (Classification) và Hồi quy (Regression).
Học không giám sát (Unsupervised Learning) tìm cấu trúc ẩn trong dữ liệu chưa gắn nhãn như phân cụm K-Means hoặc giảm chiều PCA.

Chương 2: Overfitting, Underfitting và Regularization.
Overfitting xảy ra khi mô hình quá phức tạp, học thuộc cả nhiễu trên tập huấn luyện nên sai số train rất thấp nhưng sai số test rất cao (phương sai cao - high variance).
Underfitting xảy ra khi mô hình quá đơn giản không nắm bắt được quy luật dữ liệu (độ chệch cao - high bias).
Regularization L2 (Ridge) thêm thành phần phạt $\lambda \sum w_i^2$ vào hàm mất mát để thu nhỏ trọng số, còn L1 (Lasso) thêm $\lambda \sum |w_i|$ tạo ra trọng số thưa (sparse weights) giúp chọn lọc đặc trưng.

Chương 3: Tối ưu hóa bằng Gradient Descent.
Gradient Descent cập nhật tham số ngược chiều đạo hàm: $\theta_{t+1} = \theta_t - \eta \nabla L(\theta_t)$.
Learning rate $\eta$ là siêu tham số kiểm soát bước nhảy: quá lớn làm phân kỳ không hội tụ, quá nhỏ làm hội tụ rất chậm hoặc kẹt ở cực tiểu địa phương.

Chương 4: Đánh giá Mô hình và Cross-Validation.
K-Fold Cross-Validation chia dữ liệu thành K phần, luân phiên dùng 1 phần làm tập kiểm định và K-1 phần để huấn luyện nhằm ước lượng hiệu năng khách quan hơn.
F1-Score là trung bình điều hòa giữa Precision và Recall: $F_1 = \frac{2 \cdot \text{Precision} \cdot \text{Recall}}{\text{Precision} + \text{Recall}}$ dùng cho dữ liệu mất cân bằng.
"""

RUBRIC_THRESHOLDS = {
    "bloom_score": 80.0,
    "distractor_score": 95.0,
    "balance_score": 85.0,
    "grounding_score": 85.0,
    "latex_score": 100.0,
    "explanation_score": 85.0,
    "total_score": 85.0,
}


def _tokenize(text: str) -> set:
    return {t for t in re.findall(r"[0-9a-zA-ZÀ-ỹ]{3,}", (text or "").lower())}


def evaluate_quiz_bank(quiz_bank: List[Dict[str, Any]], source_doc: str) -> Dict[str, Any]:
    if not quiz_bank:
        return {
            "count": 0,
            "bloom_levels": [],
            "difficulty_levels": [],
            "bloom_score": 0.0,
            "distractor_score": 0.0,
            "balance_score": 0.0,
            "grounding_score": 0.0,
            "latex_score": 0.0,
            "explanation_score": 0.0,
            "total_score": 0.0,
        }

    doc_tokens = _tokenize(source_doc)
    n = len(quiz_bank)

    clean_distractor_hits = 0
    balanced_len_hits = 0
    latex_valid_hits = 0
    grounding_scores: List[float] = []
    explanation_hits = 0
    non_rote_hits = 0
    bloom_levels = set()
    difficulties = set()

    for q in quiz_bank:
        opts = q.get("options") or []
        c_idx = int(q.get("correct", 0))
        q_text = q.get("question", "")
        expl = q.get("explanation", "")
        excerpt = q.get("source_excerpt", "")

        bl = (q.get("bloom_level") or "").strip().lower()
        if bl:
            bloom_levels.add(bl)
        if q.get("difficulty") is not None:
            difficulties.add(int(q["difficulty"]))
        if bl in ("apply", "analyze_trap") or (not CLOZE_TEMPLATE_RE.search(q_text) and bl != "remember"):
            non_rote_hits += 1

        if len(opts) == 4 and len({str(o).strip().casefold() for o in opts}) == 4:
            if not any(BANNED_OPTION_RE.search(str(o)) for o in opts):
                clean_distractor_hits += 1

        if len(opts) == 4 and 0 <= c_idx < 4:
            c_len = max(1, len(str(opts[c_idx]).strip()))
            w_lens = [max(1, len(str(opts[i]).strip())) for i in range(4) if i != c_idx]
            ratio = c_len / statistics.mean(w_lens)
            if 0.65 <= ratio <= 1.45:
                balanced_len_hits += 1

        probe_text = excerpt if excerpt else f"{q_text} {opts[c_idx] if 0 <= c_idx < len(opts) else ''}"
        p_tokens = _tokenize(probe_text)
        overlap = (len(p_tokens & doc_tokens) / len(p_tokens)) if p_tokens else 0.0
        grounding_scores.append(min(1.0, overlap * 1.4))

        if all(check_latex_balanced(t) for t in [q_text, expl, *opts]):
            latex_valid_hits += 1

        if len(expl.strip()) >= 60 and not expl.strip().startswith("Trích nguyên văn từ tài liệu"):
            explanation_hits += 1

    bloom_score = min(1.0, (non_rote_hits / n) * 0.7 + (min(len(bloom_levels), 3) / 3.0) * 0.3) * 100
    distractor_score = (clean_distractor_hits / n) * 100
    balance_score = (balanced_len_hits / n) * 100
    grounding_score = statistics.mean(grounding_scores) * 100
    latex_score = (latex_valid_hits / n) * 100
    expl_score = (explanation_hits / n) * 100

    total = (
        0.25 * bloom_score
        + 0.20 * distractor_score
        + 0.15 * balance_score
        + 0.20 * grounding_score
        + 0.10 * latex_score
        + 0.10 * expl_score
    )
    return {
        "count": n,
        "bloom_levels": sorted(bloom_levels),
        "difficulty_levels": sorted(difficulties),
        "bloom_score": round(bloom_score, 1),
        "distractor_score": round(distractor_score, 1),
        "balance_score": round(balance_score, 1),
        "grounding_score": round(grounding_score, 1),
        "latex_score": round(latex_score, 1),
        "explanation_score": round(expl_score, 1),
        "total_score": round(total, 1),
    }


def _run_mock_dual_model_pipeline(doc_name: str, doc_text: str) -> Dict[str, Any]:
    """Chạy giả lập đầy đủ Gemini Dual-Model 3-Step Pipeline (offline mock, không cần API key)."""
    from gateways.gemini_gateway import GeminiAIGateway
    from gateways.schemas import CONCEPT_EXTRACTION_SCHEMA, QUIZ_GENERATION_V2_SCHEMA, RPG_FLASHCARD_SCHEMA

    is_math = "Giải tích" in doc_name or "Giai_tich" in doc_name

    def mock_caller(**kwargs):
        schema = kwargs.get("response_schema")
        if schema == CONCEPT_EXTRACTION_SCHEMA:
            return {
                "chapters": [
                    {
                        "node_num": 1,
                        "chapter_title": "Giới hạn & Liên tục" if is_math else "Tổng quan Học máy",
                        "concepts": [{
                            "name": "Giới hạn lượng giác" if is_math else "Supervised Learning",
                            "category": "formula" if is_math else "definition",
                            "importance": 5,
                            "common_misconception": "Quên hệ số k" if is_math else "Nhầm với dữ liệu không nhãn",
                            "source_excerpt": (
                                r"Giới hạn cơ bản lượng giác được định nghĩa là $\lim_{x \to 0} \frac{\sin(kx)}{x} = k$."
                                if is_math else
                                "Học có giám sát (Supervised Learning) sử dụng dữ liệu đã gắn nhãn để học ánh xạ từ đầu vào sang đầu ra."
                            ),
                        }],
                    }
                ]
            }
        if schema == RPG_FLASHCARD_SCHEMA:
            return {
                "symbol": r"$\int$" if is_math else r"$\nabla$",
                "summary": f"Tóm tắt học thuật cho {doc_name}.",
                "boss": {
                    "name": "Rồng Học Thuật",
                    "svg_type": "dragon",
                    "weakness": "Công thức trọng tâm",
                    "quote": "Hãy chứng minh năng lực của ngươi!",
                    "hp": 900, "max_hp": 900, "reward_xp": 300, "reward_gold": 150,
                },
                "nodes": [
                    {"num": i, "name": f"Chương {i}", "area": f"ẢI {i}", "boss_id": "dragon", "boss_name": f"Boss {i}",
                     "status": "current" if i == 1 else "locked", "quiz_count": 3, "fc_count": 4, "accuracy": 0, "quote": f"Thử thách chương {i}"}
                    for i in range(1, 5)
                ],
                "flashcards": [
                    {"id": 1, "tag": "TRỌNG TÂM", "front": "Khái niệm 1", "prompt": "Ý nghĩa?", "back": "Nội dung cốt lõi."}
                ],
            }
        if schema == QUIZ_GENERATION_V2_SCHEMA:
            if is_math:
                quiz_bank = [
                    {
                        "id": 1, "node_num": 1, "chapter": "CH.1 · GIỚI HẠN", "difficulty": 2, "bloom_level": "understand",
                        "question": r"Giá trị của giới hạn $\lim_{x \to 0} \frac{\sin(7x)}{x}$ là bao nhiêu?",
                        "options": [r"$L = 7$", r"$L = 1$", r"$L = \frac{1}{7}$", r"$L = 0$"],
                        "correct": 0,
                        "explanation": r"Áp dụng giới hạn cơ bản $\lim_{x \to 0}\frac{\sin(kx)}{x}=k$ với $k=7$ cho kết quả $7$; tránh nhầm $1$ do quên hệ số $7$ hay $1/7$ do đảo ngược.",
                        "source_excerpt": r"Giới hạn cơ bản lượng giác được định nghĩa là $\lim_{x \to 0} \frac{\sin(kx)}{x} = k$.",
                    },
                    {
                        "id": 2, "node_num": 2, "chapter": "CH.2 · ĐẠO HÀM", "difficulty": 3, "bloom_level": "apply",
                        "question": r"Áp dụng quy tắc chuỗi, đạo hàm của hàm hợp $y = \sin(x^2)$ bằng?",
                        "options": [r"$2x\cos(x^2)$", r"$\cos(x^2)$", r"$-2x\cos(x^2)$", r"$2x\sin(x^2)$"],
                        "correct": 0,
                        "explanation": r"Theo quy tắc chuỗi $\frac{dy}{dx}=f'(g(x))\cdot g'(x)$, ta có $(\sin(x^2))' = 2x\cos(x^2)$. Phương án $\cos(x^2)$ sai vì quên nhân đạo hàm hàm trong $2x$.",
                        "source_excerpt": r"Đạo hàm của $y = \sin(x^2)$ bằng $2x\cos(x^2)$, học viên thường quên nhân $2x$.",
                    },
                    {
                        "id": 3, "node_num": 3, "chapter": "CH.3 · TÍCH PHÂN", "difficulty": 5, "bloom_level": "analyze_trap",
                        "question": r"Khi tính tích phân từng phần $\int x\ln(x)\,dx$, lựa chọn $u$ tối ưu theo quy tắc ưu tiên là?",
                        "options": [r"Chọn $u = \ln(x)$ và $dv = x\,dx$", r"Chọn $u = x$ và $dv = \ln(x)\,dx$", r"Chọn $u = x\ln(x)$ và $dv = dx$", r"Chọn $u = \frac{1}{x}$ và $dv = x^2\,dx$"],
                        "correct": 0,
                        "explanation": r"Theo thứ tự Nhất Lô - Nhì Đa - Tam Lượng - Tứ Mũ, phải ưu tiên chọn $u = \ln(x)$ trước đa thức $x$ để $du = \frac{1}{x}dx$ đơn giản hóa tích phân còn lại.",
                        "source_excerpt": r"Công thức tích phân từng phần: $\int u\,dv = u\cdot v - \int v\,du$ với thứ tự ưu tiên chọn $u$ là Nhất Lô - Nhì Đa - Tam Lượng - Tứ Mũ.",
                    },
                    {
                        "id": 4, "node_num": 4, "chapter": "CH.4 · ỨNG DỤNG", "difficulty": 4, "bloom_level": "apply",
                        "question": r"Thể tích vật thể tròn xoay sinh bởi $y = f(x)$ quay quanh trục $Ox$ trên $[a, b]$ là?",
                        "options": [r"$V = \pi \int_a^b [f(x)]^2\,dx$", r"$V = \pi \int_a^b f(x)\,dx$", r"$V = 2\pi \int_a^b [f(x)]^2\,dx$", r"$V = \int_a^b [f(x)]^2\,dx$"],
                        "correct": 0,
                        "explanation": r"Thể tích khối tròn xoay quanh $Ox$ là $V = \pi \int_a^b [f(x)]^2\,dx$. Các phương án nhiễu mắc lỗi thiếu bình phương $[f(x)]^2$, thừa hệ số $2$, hoặc quên hằng số $\pi$.",
                        "source_excerpt": r"Thể tích vật thể tròn xoay quanh trục Ox bằng $V = \pi \int_a^b [f(x)]^2\,dx$.",
                    },
                ]
            else:
                quiz_bank = [
                    {
                        "id": 1, "node_num": 1, "chapter": "CH.1 · HỌC MÁY", "difficulty": 2, "bloom_level": "understand",
                        "question": "Bài toán phân cụm khách hàng khi chưa có nhãn đầu ra thuộc nhóm nào trong Học máy?",
                        "options": [
                            "Học không giám sát với thuật toán như K-Means hoặc PCA",
                            "Học có giám sát với bài toán Phân loại và Hồi quy nhãn",
                            "Học tăng cường tối ưu hóa phần thưởng theo chu kỳ lặp",
                            "Học bán giám sát chỉ dùng cho dữ liệu ảnh có sẵn nhãn",
                        ],
                        "correct": 0,
                        "explanation": "Học không giám sát (Unsupervised Learning) khai thác cấu trúc ẩn trên dữ liệu chưa gắn nhãn như K-Means hay PCA, khác với Supervised Learning cần dữ liệu đã gắn nhãn.",
                        "source_excerpt": "Học không giám sát (Unsupervised Learning) tìm cấu trúc ẩn trong dữ liệu chưa gắn nhãn như phân cụm K-Means hoặc giảm chiều PCA.",
                    },
                    {
                        "id": 2, "node_num": 2, "chapter": "CH.2 · REGULARIZATION", "difficulty": 4, "bloom_level": "apply",
                        "question": "Mô hình đạt sai số train 1% nhưng sai số test 38%. Để ép trọng số thừa về 0 chọn đặc trưng, nên dùng kỹ thuật nào?",
                        "options": [
                            "Regularization L1 (Lasso) thêm phạt $\\lambda \\sum |w_i|$ tạo trọng số thưa",
                            "Regularization L2 (Ridge) thêm phạt $\\lambda \\sum w_i^2$ tăng độ phức tạp",
                            "Giảm lượng dữ liệu huấn luyện để mô hình học nhanh hơn trên tập train",
                            "Tăng bậc đa thức của mô hình để giảm sai số tập huấn luyện xuống 0%",
                        ],
                        "correct": 0,
                        "explanation": "Sai số train thấp nhưng test cao là biểu hiện Overfitting. L1 (Lasso) dùng phạt $\\lambda \\sum |w_i|$ tạo trọng số thưa giúp chọn lọc đặc trưng, còn tăng bậc đa thức làm Overfitting nặng hơn.",
                        "source_excerpt": "Regularization L2 (Ridge) thêm thành phần phạt $\\lambda \\sum w_i^2$ vào hàm mất mát để thu nhỏ trọng số, còn L1 (Lasso) thêm $\\lambda \\sum |w_i|$ tạo ra trọng số thưa (sparse weights) giúp chọn lọc đặc trưng.",
                    },
                    {
                        "id": 3, "node_num": 3, "chapter": "CH.3 · GRADIENT DESCENT", "difficulty": 5, "bloom_level": "analyze_trap",
                        "question": "Khi hàm mất mát dao động mạnh và phân kỳ không hội tụ trong Gradient Descent, nguyên nhân điển hình nhất là?",
                        "options": [
                            "Learning rate $\\eta$ đặt quá lớn khiến bước cập nhật vượt qua điểm cực tiểu",
                            "Learning rate $\\eta$ đặt quá nhỏ khiến tham số không bao giờ vượt cực tiểu",
                            "Cập nhật tham số ngược chiều đạo hàm thay vì đi cùng chiều gradient dương",
                            "Sử dụng K-Fold Cross-Validation làm sai lệch hướng đạo hàm hàm mất mát",
                        ],
                        "correct": 0,
                        "explanation": "Theo công thức $\\theta_{t+1} = \\theta_t - \\eta \\nabla L(\\theta_t)$, khi $\\eta$ quá lớn bước nhảy vượt quá đáy cực tiểu gây phân kỳ; ngược lại $\\eta$ quá nhỏ chỉ làm hội tụ chậm.",
                        "source_excerpt": "Learning rate $\\eta$ là siêu tham số kiểm soát bước nhảy: quá lớn làm phân kỳ không hội tụ, quá nhỏ làm hội tụ rất chậm hoặc kẹt ở cực tiểu địa phương.",
                    },
                    {
                        "id": 4, "node_num": 4, "chapter": "CH.4 · ĐÁNH GIÁ", "difficulty": 3, "bloom_level": "apply",
                        "question": "Với bài toán phát hiện gian lận có 99% giao dịch hợp lệ và 1% gian lận, chỉ số đánh giá phù hợp nhất là?",
                        "options": [
                            "Precision, Recall và F1-Score để đánh giá đúng lớp thiểu số gian lận",
                            "Chỉ dùng Accuracy vì độ chính xác tổng thể 99% phản ánh mô hình rất tốt",
                            "Chỉ dùng sai số tập train vì tập huấn luyện có kích thước lớn hơn nhiều",
                            "Chỉ dùng tốc độ hội tụ của Gradient Descent trên một lần chia cố định",
                        ],
                        "correct": 0,
                        "explanation": "Trên dữ liệu mất cân bằng, Accuracy dễ gây hiểu nhầm (đoán toàn bộ là hợp lệ vẫn đạt 99%). Cần dùng Precision, Recall và F1-Score $= \\frac{2\\cdot\\text{Precision}\\cdot\\text{Recall}}{\\text{Precision}+\\text{Recall}}$.",
                        "source_excerpt": "F1-Score là trung bình điều hòa giữa Precision và Recall: $F_1 = \\frac{2 \\cdot \\text{Precision} \\cdot \\text{Recall}}{\\text{Precision} + \\text{Recall}}$ dùng cho dữ liệu mất cân bằng.",
                    },
                ]
            return {"quiz_bank": quiz_bank}
        return {"revised_questions": []}

    old_key = os.environ.get("GEMINI_API_KEY")
    os.environ["GEMINI_API_KEY"] = "MOCK_EVAL_KEY"
    try:
        gw = GeminiAIGateway(json_caller=mock_caller)
        return gw.analyze_document(doc_name, doc_text, 4)
    finally:
        if old_key is None:
            os.environ.pop("GEMINI_API_KEY", None)
        else:
            os.environ["GEMINI_API_KEY"] = old_key


def _print_report(mode_label: str, doc_name: str, ai_source: str, metrics: Dict[str, Any]) -> None:
    print(f"\n=== [{mode_label}] {doc_name} ({ai_source}) ===")
    for k, v in metrics.items():
        if k in RUBRIC_THRESHOLDS:
            target = RUBRIC_THRESHOLDS[k]
            status = "PASS" if float(v) >= target else "WARN"
            print(f"  {k:20s}: {str(v):>6s}  (ngưỡng >= {target:5.1f}) [{status}]")
        else:
            print(f"  {k:20s}: {v}")


def main() -> int:
    # Đảm bảo console Windows hiển thị UTF-8 sạch sẽ
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="Benchmark chất lượng Quiz StudyBoss 3.1")
    parser.add_argument(
        "--mode",
        choices=["offline", "mock", "online", "all"],
        default="all",
        help="offline: Offline NLP v2 | mock: Dual-Model V2 Mock | online: Live Cascade | all: offline + mock",
    )
    args = parser.parse_args()

    import ai_engine

    docs = [
        ("Giai_tich_1_Mau", SAMPLE_MATH_DOC),
        ("Machine_Learning_Mau", SAMPLE_CS_DOC),
    ]

    modes = ["offline", "mock"] if args.mode == "all" else [args.mode]
    for mode in modes:
        for name, text in docs:
            if mode == "offline":
                res = ai_engine.local_analyze_document(name, text, 4)
            elif mode == "mock":
                res = _run_mock_dual_model_pipeline(name, text)
            else:
                res = ai_engine.analyze_uploaded_document(name, text, 4)

            metrics = evaluate_quiz_bank(res["quiz_bank"], text)
            _print_report(mode.upper(), name, res["ai_source"], metrics)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
