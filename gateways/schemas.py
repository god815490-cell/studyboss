"""Pydantic validation models và JSON schemas cho dữ liệu AI sinh ra."""

from typing import Any, Dict, List
from pydantic import BaseModel, Field, field_validator, model_validator, ValidationError

from core.security import sanitize_obj


class QuizQuestion(BaseModel):
    id: int = 1
    chapter: str = "CHƯƠNG ÔN TẬP"
    question: str
    options: List[str]
    correct: int
    explanation: str = "Hãy xem lại định nghĩa và công thức trọng tâm trong tài liệu."

    @field_validator("question", mode="before")
    @classmethod
    def check_question(cls, v: Any) -> str:
        s = str(v or "").strip()
        if not s:
            raise ValueError("Nội dung câu hỏi (question) không được để trống.")
        return s[:600]

    @field_validator("options", mode="before")
    @classmethod
    def normalize_options(cls, v: Any) -> List[str]:
        if not isinstance(v, list):
            raise ValueError("Trường options phải là một danh sách (list).")
        cleaned = []
        seen = set()
        for opt in v:
            candidate = str(opt).strip()[:300]
            normalized = candidate.casefold()
            if candidate and normalized not in seen:
                cleaned.append(candidate)
                seen.add(normalized)
        if len(cleaned) != 4:
            raise ValueError("Câu hỏi phải có đúng 4 đáp án khác nhau.")
        return cleaned

    @field_validator("correct", mode="before")
    @classmethod
    def normalize_correct(cls, v: Any) -> int:
        if isinstance(v, str):
            s = v.strip().upper()
            letter_map = {"A": 0, "B": 1, "C": 2, "D": 3}
            if s in letter_map:
                return letter_map[s]
            for ch, idx in letter_map.items():
                if s.startswith(f"{ch}.") or s.startswith(f"{ch})") or s == f"ĐÁP ÁN {ch}":
                    return idx
            if s.isdigit():
                v = int(s)
            else:
                raise ValueError("Đáp án đúng phải là A-D hoặc chỉ số từ 0 đến 3.")
        if isinstance(v, (int, float)):
            idx = int(v)
            if 0 <= idx <= 3:
                return idx
            raise ValueError("Chỉ số đáp án đúng phải nằm trong khoảng 0 đến 3.")
        raise ValueError("Đáp án đúng không hợp lệ.")

    @field_validator("explanation", mode="before")
    @classmethod
    def normalize_explanation(cls, v: Any) -> str:
        s = str(v or "").strip()
        return s[:800] if s else "Áp dụng định nghĩa và công thức trọng tâm của chương để suy ra đáp án đúng."


class FlashcardItem(BaseModel):
    id: int = 1
    tag: str = "KHÁI NIỆM TRỌNG TÂM"
    front: str
    prompt: str = "Khái niệm hoặc công thức này có ý nghĩa gì?"
    back: str

    @field_validator("front", "back", mode="before")
    @classmethod
    def check_not_empty(cls, v: Any) -> str:
        s = str(v or "").strip()
        if not s:
            raise ValueError("Mặt trước (front) và mặt sau (back) của Flashcard không được rỗng.")
        return s[:600]

    @field_validator("tag", mode="before")
    @classmethod
    def default_tag(cls, v: Any) -> str:
        s = str(v or "").strip()
        return s[:60] if s else "KHÁI NIỆM TRỌNG TÂM"

    @field_validator("prompt", mode="before")
    @classmethod
    def default_prompt(cls, v: Any) -> str:
        s = str(v or "").strip()
        return s[:300] if s else "Khái niệm hoặc công thức này có ý nghĩa gì?"


class RealmNode(BaseModel):
    num: int = 1
    name: str = "Chương học thuật"
    area: str = "ẢI CHIẾN ĐẤU"
    boss_id: str = "dragon"
    boss_name: str = "Rồng Học Thuật"
    status: str = "locked"
    quiz_count: int = 15
    fc_count: int = 12
    accuracy: int = 0
    quote: str = "Nắm vững kiến thức cốt lõi để vượt qua thử thách của chương này."

    @field_validator("status", mode="before")
    @classmethod
    def normalize_status(cls, v: Any) -> str:
        valid = {"current", "locked", "boss_locked", "done", "boss_done"}
        s = str(v or "").strip().lower()
        return s if s in valid else "locked"

    @field_validator("quote", mode="before")
    @classmethod
    def normalize_quote(cls, v: Any) -> str:
        s = str(v or "").strip()
        return s[:400] if s else "Nắm vững kiến thức cốt lõi để vượt qua thử thách của chương này."


class BossModelInfo(BaseModel):
    name: str = "Rồng Học Thuật"
    svg_type: str = "dragon"
    weakness: str = "Định lý và công thức cốt lõi trong giáo trình"
    quote: str = "Ngươi đã nắm vững toàn bộ kiến thức của học phần này chưa?"
    hp: int = 900
    max_hp: int = 900
    reward_xp: int = 280
    reward_gold: int = 150

    @field_validator("svg_type", mode="before")
    @classmethod
    def normalize_svg(cls, v: Any) -> str:
        s = str(v or "").strip().lower()
        return s if s in {"slime", "dragon", "hydra", "golem", "titan"} else "dragon"

    @field_validator("hp", "max_hp", mode="before")
    @classmethod
    def clamp_hp(cls, v: Any) -> int:
        try:
            val = int(v)
        except Exception:
            val = 900
        return max(300, min(3000, val))

    @field_validator("reward_xp", mode="before")
    @classmethod
    def clamp_xp(cls, v: Any) -> int:
        try:
            val = int(v)
        except Exception:
            val = 280
        return max(50, min(1000, val))

    @field_validator("reward_gold", mode="before")
    @classmethod
    def clamp_gold(cls, v: Any) -> int:
        try:
            val = int(v)
        except Exception:
            val = 150
        return max(30, min(500, val))


class AIAnalysisResult(BaseModel):
    symbol: str = r"$\Omega$"
    summary: str = "Tài liệu học tập đã được hệ thống phân tích cấu trúc."
    boss: BossModelInfo = Field(default_factory=BossModelInfo)
    nodes: List[RealmNode]
    quiz_bank: List[QuizQuestion]
    flashcards: List[FlashcardItem]
    ai_source: str = "AI Engine"
    ai_warning: str = ""

    @field_validator("nodes", mode="before")
    @classmethod
    def ensure_four_nodes(cls, v: Any) -> List[Any]:
        if not isinstance(v, list) or len(v) == 0:
            raise ValueError("Danh sách chương (nodes) không được rỗng.")
        nodes_list = list(v)
        default_templates = [
            ("Khởi nguồn Lý thuyết", "ẢI 1 · NỀN TẢNG", "slime", "Slime Khởi Nguyên", "current"),
            ("Định lý & Công thức", "ẢI 2 · SA MẠC LÝ THUYẾT", "dragon", "Rồng Học Thuật", "locked"),
            ("Phân tích & Vận dụng", "ẢI 3 · ĐẦM LẦY THỰC HÀNH", "hydra", "Hydra Biến Đổi", "locked"),
            ("Lâu đài Tổng ôn Cuối kỳ", "ẢI 4 · TỔNG ÔN CUỐI KỲ", "titan", "Titan Tổng Hợp", "boss_locked"),
        ]
        while len(nodes_list) < 4:
            idx = len(nodes_list)
            t_name, t_area, t_bid, t_bname, t_status = default_templates[idx]
            nodes_list.append({
                "num": idx + 1,
                "name": t_name,
                "area": t_area,
                "boss_id": t_bid,
                "boss_name": t_bname,
                "status": t_status,
                "quiz_count": 15 + idx * 5,
                "fc_count": 12 + idx * 2,
                "accuracy": 0,
                "quote": f"Chinh phục {t_name} để mở khóa chặng tiếp theo trên bản đồ.",
            })
        for i, item in enumerate(nodes_list):
            if isinstance(item, dict):
                item["num"] = i + 1
        if all(isinstance(x, dict) and x.get("status") not in ("current", "done", "boss_done") for x in nodes_list):
            if isinstance(nodes_list[0], dict):
                nodes_list[0]["status"] = "current"
        return nodes_list[:10]

    @field_validator("quiz_bank", mode="before")
    @classmethod
    def validate_quiz_list(cls, v: Any) -> List[Any]:
        if not isinstance(v, list) or len(v) == 0:
            raise ValueError("Danh sách câu hỏi (quiz_bank) không được rỗng.")
        trimmed = v[:30]
        for i, item in enumerate(trimmed):
            if isinstance(item, dict):
                item["id"] = i + 1
        return trimmed

    @field_validator("flashcards", mode="before")
    @classmethod
    def validate_fc_list(cls, v: Any) -> List[Any]:
        if not isinstance(v, list) or len(v) == 0:
            raise ValueError("Danh sách thẻ ghi nhớ (flashcards) không được rỗng.")
        trimmed = v[:30]
        for i, item in enumerate(trimmed):
            if isinstance(item, dict):
                item["id"] = i + 1
        return trimmed

    @model_validator(mode="after")
    def reject_duplicate_learning_content(self):
        question_keys = [item.question.strip().casefold() for item in self.quiz_bank]
        if len(question_keys) != len(set(question_keys)):
            raise ValueError("AI tạo ra các câu hỏi trùng nhau.")

        flashcard_keys = [item.front.strip().casefold() for item in self.flashcards]
        if len(flashcard_keys) != len(set(flashcard_keys)):
            raise ValueError("AI tạo ra các flashcard trùng mặt trước.")
        return self


def validate_ai_analysis(raw_data: Any) -> Dict[str, Any]:
    """Xác thực và chuẩn hóa JSON phân tích tài liệu từ AI."""
    if not isinstance(raw_data, dict):
        raise ValueError("Dữ liệu AI trả về không phải là đối tượng JSON hợp lệ.")
    try:
        validated = AIAnalysisResult.model_validate(raw_data)
        res = validated.model_dump()
        res["boss"]["max_hp"] = max(res["boss"]["hp"], res["boss"]["max_hp"])
        return sanitize_obj(res)
    except ValidationError as exc:
        err_details = "; ".join(
            f"{'.'.join(str(loc) for loc in e['loc'])}: {e['msg']}"
            for e in exc.errors()
        )
        raise ValueError(f"Cấu trúc dữ liệu AI không hợp lệ ({err_details})")


DOCUMENT_ANALYSIS_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "symbol": {"type": "STRING"},
        "summary": {"type": "STRING"},
        "boss": {
            "type": "OBJECT",
            "properties": {
                "name": {"type": "STRING"},
                "svg_type": {"type": "STRING", "enum": ["slime", "dragon", "hydra", "golem", "titan"]},
                "weakness": {"type": "STRING"},
                "quote": {"type": "STRING"},
                "hp": {"type": "INTEGER"},
                "max_hp": {"type": "INTEGER"},
                "reward_xp": {"type": "INTEGER"},
                "reward_gold": {"type": "INTEGER"},
            },
            "required": ["name", "svg_type", "weakness", "quote", "hp", "max_hp", "reward_xp", "reward_gold"],
        },
        "nodes": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "num": {"type": "INTEGER"},
                    "name": {"type": "STRING"},
                    "area": {"type": "STRING"},
                    "boss_id": {"type": "STRING"},
                    "boss_name": {"type": "STRING"},
                    "status": {"type": "STRING", "enum": ["current", "locked", "boss_locked", "done", "boss_done"]},
                    "quiz_count": {"type": "INTEGER"},
                    "fc_count": {"type": "INTEGER"},
                    "accuracy": {"type": "INTEGER"},
                    "quote": {"type": "STRING"},
                },
                "required": ["num", "name", "area", "boss_id", "boss_name", "status", "quiz_count", "fc_count", "accuracy", "quote"],
            },
        },
        "quiz_bank": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "INTEGER"},
                    "chapter": {"type": "STRING"},
                    "question": {"type": "STRING"},
                    "options": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "correct": {"type": "INTEGER"},
                    "explanation": {"type": "STRING"},
                },
                "required": ["id", "chapter", "question", "options", "correct", "explanation"],
            },
        },
        "flashcards": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "INTEGER"},
                    "tag": {"type": "STRING"},
                    "front": {"type": "STRING"},
                    "prompt": {"type": "STRING"},
                    "back": {"type": "STRING"},
                },
                "required": ["id", "tag", "front", "prompt", "back"],
            },
        },
    },
    "required": ["symbol", "summary", "boss", "nodes", "quiz_bank", "flashcards"],
}

GAUSS_TUTOR_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "text": {"type": "STRING"},
        "formula": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["text", "formula"],
}
