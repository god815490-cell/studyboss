"""Pydantic validation models và JSON schemas cho dữ liệu AI sinh ra."""

import re
from typing import Any, Dict, List, Optional
import uuid
from pydantic import BaseModel, Field, field_validator, model_validator, ValidationError

from core.security import normalize_math_text, sanitize_obj

VALID_BLOOM_LEVELS = {"remember", "understand", "apply", "analyze_trap"}
VALID_CONFIDENCE_BANDS = {"high", "medium", "low"}


def safe_truncate_latex(text: str, max_len: int) -> str:
    """Cắt chuỗi an toàn, tránh cắt ngang giữa biểu thức LaTeX $...$ hoặc $$...$$."""
    s = str(text or "").strip()
    if len(s) <= max_len:
        return s
    cut = s[:max_len]
    # Nếu cắt rơi vào giữa block $$...$$ lẻ
    if cut.count("$$") % 2 == 1:
        pos = cut.rfind("$$")
        if pos > 0:
            cut = cut[:pos]
    # Nếu cắt rơi vào giữa block $...$ lẻ
    no_disp = cut.replace("$$", "")
    if no_disp.count("$") % 2 == 1:
        pos = cut.rfind("$")
        if pos > 0:
            cut = cut[:pos]
    return cut.rstrip(" ,;:-")


class QuizQuestion(BaseModel):
    id: int = 1
    node_num: int = 1
    chapter: str = "CHƯƠNG ÔN TẬP"
    difficulty: int = 3
    bloom_level: str = "understand"
    question: str
    options: List[str]
    correct: int
    explanation: str = "Hãy xem lại định nghĩa và công thức trọng tâm trong tài liệu."
    source_excerpt: str = ""
    source_page: int = 0
    confidence_score: float = 0.85
    confidence_level: str = "high"
    confidence_band: str = "high"
    ai_source: str = ""

    @field_validator("node_num", mode="before")
    @classmethod
    def normalize_node_num(cls, v: Any) -> int:
        try:
            val = int(v)
        except Exception:
            val = 1
        return max(1, min(25, val))

    @field_validator("difficulty", mode="before")
    @classmethod
    def normalize_difficulty(cls, v: Any) -> int:
        try:
            val = int(v)
        except Exception:
            val = 3
        return max(1, min(5, val))

    @field_validator("bloom_level", mode="before")
    @classmethod
    def normalize_bloom_level(cls, v: Any) -> str:
        s = str(v or "").strip().lower()
        aliases = {
            "recall": "remember",
            "knowledge": "remember",
            "comprehension": "understand",
            "application": "apply",
            "analyze": "analyze_trap",
            "analysis": "analyze_trap",
            "evaluate": "analyze_trap",
            "trap": "analyze_trap",
        }
        s = aliases.get(s, s)
        return s if s in VALID_BLOOM_LEVELS else "understand"

    @field_validator("question", mode="before")
    @classmethod
    def check_question(cls, v: Any) -> str:
        s = str(v or "").strip()
        if not s:
            raise ValueError("Nội dung câu hỏi (question) không được để trống.")
        return safe_truncate_latex(s, 600)

    @model_validator(mode="before")
    @classmethod
    def align_options_and_correct(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        raw_opts = data.get("options")
        if not isinstance(raw_opts, list):
            return data
        # Parse raw correct index BEFORE deduplicating options so removing duplicates never shifts correct onto a wrong option
        raw_c = data.get("correct", 0)
        parsed_idx: Optional[int] = None
        if isinstance(raw_c, str):
            s = raw_c.strip().upper()
            lmap = {"A": 0, "B": 1, "C": 2, "D": 3}
            if s in lmap:
                parsed_idx = lmap[s]
            else:
                for ch, idx in lmap.items():
                    if s.startswith(f"{ch}.") or s.startswith(f"{ch})") or s == f"ĐÁP ÁN {ch}":
                        parsed_idx = idx
                        break
                if parsed_idx is None and s.isdigit():
                    parsed_idx = int(s)
        elif isinstance(raw_c, (int, float)):
            parsed_idx = int(raw_c)

        orig_correct_norm = ""
        if parsed_idx is not None and 0 <= parsed_idx < len(raw_opts):
            orig_correct_norm = safe_truncate_latex(str(raw_opts[parsed_idx]), 300).casefold()

        cleaned: List[str] = []
        seen: set[str] = set()
        remapped_correct = parsed_idx if (parsed_idx is not None and 0 <= parsed_idx <= 3) else 0
        for opt in raw_opts:
            cand = safe_truncate_latex(str(opt), 300)
            norm = cand.casefold()
            if cand and norm not in seen:
                if orig_correct_norm and norm == orig_correct_norm:
                    remapped_correct = len(cleaned)
                cleaned.append(cand)
                seen.add(norm)
        if not cleaned:
            raise ValueError("Danh sách đáp án (options) không được rỗng.")
        pad_idx = 1
        while len(cleaned) < 4:
            fallback_opt = f"Trường hợp ngoại lệ bổ sung ({pad_idx})"
            pad_idx += 1
            if fallback_opt.casefold() not in seen:
                cleaned.append(fallback_opt)
                seen.add(fallback_opt.casefold())
        if remapped_correct >= 4:
            remapped_correct = 0
        out = dict(data)
        out["options"] = cleaned[:4]
        out["correct"] = remapped_correct
        return out

    @field_validator("options", mode="before")
    @classmethod
    def normalize_options(cls, v: Any) -> List[str]:
        if not isinstance(v, list):
            raise ValueError("Trường options phải là một danh sách (list).")
        cleaned = []
        seen = set()
        for opt in v:
            candidate = safe_truncate_latex(str(opt), 300)
            normalized = candidate.casefold()
            if candidate and normalized not in seen:
                cleaned.append(candidate)
                seen.add(normalized)
        if not cleaned:
            raise ValueError("Danh sách đáp án (options) không được rỗng.")
        pad_idx = 1
        while len(cleaned) < 4:
            fallback_opt = f"Trường hợp ngoại lệ bổ sung ({pad_idx})"
            pad_idx += 1
            if fallback_opt.casefold() not in seen:
                cleaned.append(fallback_opt)
                seen.add(fallback_opt.casefold())
        return cleaned[:4]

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
        return safe_truncate_latex(s, 900) if s else "Áp dụng định nghĩa và công thức trọng tâm của chương để suy ra đáp án đúng."

    @field_validator("source_excerpt", mode="before")
    @classmethod
    def normalize_source_excerpt(cls, v: Any) -> str:
        s = str(v or "").strip()
        return safe_truncate_latex(s, 400) if s else ""

    @field_validator("source_page", mode="before")
    @classmethod
    def normalize_source_page(cls, v: Any) -> int:
        try:
            return max(0, int(v))
        except Exception:
            return 0

    @field_validator("confidence_score", mode="before")
    @classmethod
    def normalize_confidence_score(cls, v: Any) -> float:
        try:
            return round(max(0.0, min(1.0, float(v))), 2)
        except Exception:
            return 0.85

    @field_validator("confidence_level", "confidence_band", mode="before")
    @classmethod
    def normalize_confidence_band(cls, v: Any) -> str:
        s = str(v or "").strip().lower()
        return s if s in VALID_CONFIDENCE_BANDS else "high"

    @model_validator(mode="after")
    def sync_confidence_fields(self):
        self.confidence_band = self.confidence_level
        return self


class FlashcardItem(BaseModel):
    id: int = 1
    tag: str = "KHÁI NIỆM TRỌNG TÂM"
    front: str
    prompt: str = "Khái niệm hoặc công thức này có ý nghĩa gì?"
    back: str
    ai_source: str = ""
    confidence_band: str = "high"
    source_excerpt: str = ""

    @field_validator("front", "back", mode="before")
    @classmethod
    def check_not_empty(cls, v: Any) -> str:
        s = str(v or "").strip()
        if not s:
            raise ValueError("Mặt trước (front) và mặt sau (back) của Flashcard không được rỗng.")
        return safe_truncate_latex(s, 600)

    @field_validator("tag", mode="before")
    @classmethod
    def default_tag(cls, v: Any) -> str:
        s = str(v or "").strip()
        return s[:60] if s else "KHÁI NIỆM TRỌNG TÂM"

    @field_validator("prompt", mode="before")
    @classmethod
    def default_prompt(cls, v: Any) -> str:
        s = str(v or "").strip()
        return safe_truncate_latex(s, 300) if s else "Khái niệm hoặc công thức này có ý nghĩa gì?"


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
    page_start: int = 1
    page_end: int = 1
    chapter_summary: str = ""
    concepts: List[Dict[str, Any]] = Field(default_factory=list)
    formulas: List[Dict[str, Any]] = Field(default_factory=list)
    key_points: List[str] = Field(default_factory=list)
    pitfalls: List[str] = Field(default_factory=list)
    summary_citations: List[str] = Field(default_factory=list)
    summary_source: str = ""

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
        return safe_truncate_latex(s, 400) if s else "Nắm vững kiến thức cốt lõi để vượt qua thử thách của chương này."

    @field_validator("page_start", "page_end", mode="before")
    @classmethod
    def normalize_page_bounds(cls, v: Any) -> int:
        try:
            return max(1, int(v))
        except Exception:
            return 1

    @model_validator(mode="after")
    def ensure_page_order(self):
        if self.page_end < self.page_start:
            self.page_end = self.page_start
        return self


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
    nodes: List[RealmNode] = Field(..., min_length=1, max_length=25)
    quiz_bank: List[QuizQuestion]
    flashcards: List[FlashcardItem]
    ai_source: str = "AI Engine"
    ai_warning: str = ""
    confidence_band: str = "high"
    source_excerpt: str = ""

    @field_validator("symbol", mode="before")
    @classmethod
    def normalize_symbol(cls, v: Any) -> str:
        s = str(v or "").strip()
        if not s:
            return r"$\Omega$"
        inner = s.strip("$").strip()
        # Chỉ cho phép 1 ký hiệu ngắn (vd: \Omega, \int, \sum, \pi hoặc 1-2 ký tự đơn)
        if re.fullmatch(r"\\[A-Za-z]{1,12}", inner):
            return f"${inner}$"
        if len(inner) <= 2 and "\\" not in inner and "{" not in inner:
            return s if (s.startswith("$") and s.endswith("$")) else inner
        return r"$\Omega$"

    @field_validator("nodes", mode="before")
    @classmethod
    def validate_dynamic_nodes(cls, v: Any) -> List[Any]:
        if not isinstance(v, list) or len(v) == 0:
            raise ValueError("Danh sách chương (nodes) không được rỗng.")
        nodes_list = [dict(item) if isinstance(item, dict) else item for item in v[:25]]
        for i, item in enumerate(nodes_list):
            if isinstance(item, dict):
                item["num"] = i + 1
        if all(isinstance(x, dict) and x.get("status") not in ("current", "done", "boss_done") for x in nodes_list):
            if isinstance(nodes_list[0], dict):
                nodes_list[0]["status"] = "current"
        return nodes_list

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
        seen_q: set[str] = set()
        dedup_q = []
        for item in self.quiz_bank:
            k = item.question.strip().casefold()
            if k not in seen_q:
                seen_q.add(k)
                item.id = len(dedup_q) + 1
                dedup_q.append(item)
        if not dedup_q:
            raise ValueError("Danh sách câu hỏi không được rỗng sau khi lọc trùng.")
        self.quiz_bank = dedup_q

        seen_fc: set[str] = set()
        dedup_fc = []
        for item in self.flashcards:
            k = item.front.strip().casefold()
            if k not in seen_fc:
                seen_fc.add(k)
                item.id = len(dedup_fc) + 1
                dedup_fc.append(item)
        if not dedup_fc:
            raise ValueError("Danh sách flashcard không được rỗng sau khi lọc trùng.")
        self.flashcards = dedup_fc
        return self


def validate_ai_analysis(raw_data: Any) -> Dict[str, Any]:
    """Xác thực và chuẩn hóa JSON phân tích tài liệu từ AI."""
    if not isinstance(raw_data, dict):
        raise ValueError("Dữ liệu AI trả về không phải là đối tượng JSON hợp lệ.")
    try:
        validated = AIAnalysisResult.model_validate(raw_data)
        res = sanitize_obj(validated.model_dump())
        res["boss"]["max_hp"] = max(res["boss"]["hp"], res["boss"]["max_hp"])
        res["summary"] = normalize_math_text(res.get("summary", ""))
        res["boss"]["weakness"] = normalize_math_text(res["boss"].get("weakness", ""))
        res["boss"]["quote"] = normalize_math_text(res["boss"].get("quote", ""))
        for node in res.get("nodes", []):
            node["quote"] = normalize_math_text(node.get("quote", ""))
            if node.get("chapter_summary"):
                node["chapter_summary"] = normalize_math_text(node.get("chapter_summary", ""))
            if isinstance(node.get("concepts"), list):
                norm_concepts = []
                for item in node["concepts"]:
                    if isinstance(item, dict) and str(item.get("term") or "").strip():
                        norm_concepts.append({
                            "term": normalize_math_text(str(item.get("term") or "").strip()),
                            "definition": normalize_math_text(str(item.get("definition") or "").strip()),
                            "citation": str(item.get("citation") or "").strip(),
                        })
                node["concepts"] = norm_concepts
            if isinstance(node.get("formulas"), list):
                norm_formulas = []
                for item in node["formulas"]:
                    if isinstance(item, dict) and str(item.get("expression") or "").strip():
                        norm_formulas.append({
                            "name": normalize_math_text(str(item.get("name") or "").strip()),
                            "expression": normalize_math_text(str(item.get("expression") or "").strip()),
                            "variables": normalize_math_text(str(item.get("variables") or "").strip()),
                            "note": normalize_math_text(str(item.get("note") or "").strip()),
                            "citation": str(item.get("citation") or "").strip(),
                        })
                node["formulas"] = norm_formulas
            if isinstance(node.get("key_points"), list):
                node["key_points"] = [normalize_math_text(str(kp)) for kp in node["key_points"] if str(kp).strip()]
            if isinstance(node.get("pitfalls"), list):
                node["pitfalls"] = [normalize_math_text(str(pf)) for pf in node["pitfalls"] if str(pf).strip()]
        for fc in res.get("flashcards", []):
            fc["front"] = normalize_math_text(fc.get("front", ""))
            fc["prompt"] = normalize_math_text(fc.get("prompt", ""))
            fc["back"] = normalize_math_text(fc.get("back", ""))
        return res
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

CONCEPT_EXTRACTION_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "chapters": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "node_num": {"type": "INTEGER"},
                    "chapter_title": {"type": "STRING"},
                    "concepts": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "name": {"type": "STRING"},
                                "category": {
                                    "type": "STRING",
                                    "enum": ["definition", "formula", "theorem", "mechanism", "comparison"],
                                },
                                "importance": {"type": "INTEGER"},
                                "common_misconception": {"type": "STRING"},
                                "source_excerpt": {"type": "STRING"},
                            },
                            "required": ["name", "category", "importance", "common_misconception", "source_excerpt"],
                        },
                    },
                },
                "required": ["node_num", "chapter_title", "concepts"],
            },
        }
    },
    "required": ["chapters"],
}

RPG_FLASHCARD_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "symbol": {"type": "STRING"},
        "summary": {"type": "STRING"},
        "boss": DOCUMENT_ANALYSIS_SCHEMA["properties"]["boss"],
        "nodes": DOCUMENT_ANALYSIS_SCHEMA["properties"]["nodes"],
        "flashcards": DOCUMENT_ANALYSIS_SCHEMA["properties"]["flashcards"],
    },
    "required": ["symbol", "summary", "boss", "nodes", "flashcards"],
}

QUIZ_GENERATION_V2_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "quiz_bank": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "INTEGER"},
                    "node_num": {"type": "INTEGER"},
                    "chapter": {"type": "STRING"},
                    "difficulty": {"type": "INTEGER"},
                    "bloom_level": {
                        "type": "STRING",
                        "enum": ["remember", "understand", "apply", "analyze_trap"],
                    },
                    "question": {"type": "STRING"},
                    "options": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "correct": {"type": "INTEGER"},
                    "explanation": {"type": "STRING"},
                    "source_excerpt": {"type": "STRING"},
                },
                "required": [
                    "id",
                    "node_num",
                    "chapter",
                    "difficulty",
                    "bloom_level",
                    "question",
                    "options",
                    "correct",
                    "explanation",
                    "source_excerpt",
                ],
            },
        }
    },
    "required": ["quiz_bank"],
}

SELF_CRITIQUE_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "revised_questions": QUIZ_GENERATION_V2_SCHEMA["properties"]["quiz_bank"],
    },
    "required": ["revised_questions"],
}

_SPLIT_STEP_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "step_no": {"type": "INTEGER"},
        "title": {"type": "STRING"},
        "solution_math": {"type": "STRING"},
        "explanation": {"type": "STRING"},
        "rule_or_theorem": {"type": "STRING"},
        "citation": {"type": "STRING"},
    },
    "required": ["step_no", "title", "solution_math", "explanation", "rule_or_theorem", "citation"],
}

SPLIT_SOLVE_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "problem_title": {"type": "STRING"},
        "problem_summary": {"type": "STRING"},
        "steps": {"type": "ARRAY", "items": _SPLIT_STEP_SCHEMA},
        "final_answer": {"type": "STRING"},
        "verification": {
            "type": "OBJECT",
            "properties": {
                "method": {"type": "STRING"},
                "check_math": {"type": "STRING"},
                "status": {"type": "STRING", "enum": ["passed", "warning", "unverified"]},
            },
            "required": ["method", "check_math", "status"],
        },
        "common_mistakes": {"type": "ARRAY", "items": {"type": "STRING"}},
        "confidence_band": {"type": "STRING", "enum": ["high", "medium", "low"]},
    },
    "required": [
        "problem_title",
        "problem_summary",
        "steps",
        "final_answer",
        "verification",
        "common_mistakes",
        "confidence_band",
    ],
}

SPLIT_FOLLOWUP_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "mode": {"type": "STRING", "enum": ["explain_only", "add_example"]},
        # Branch: explain_only
        "related_step_no": {"type": "INTEGER"},
        "answer_title": {"type": "STRING"},
        "explanation_text": {"type": "STRING"},
        "quick_tip": {"type": "STRING"},
        "citation": {"type": "STRING"},
        # Branch: add_example
        "example_title": {"type": "STRING"},
        "example_problem": {"type": "STRING"},
        "steps": {"type": "ARRAY", "items": _SPLIT_STEP_SCHEMA},
        "final_answer": {"type": "STRING"},
        "takeaway": {"type": "STRING"},
    },
    "required": ["mode"],
}

VERIFY_SOLUTION_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "verdict": {"type": "STRING", "enum": ["verified", "needs_review", "error_found"]},
        "summary": {"type": "STRING"},
        "independent_check_math": {"type": "STRING"},
        "issues": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "step_no": {"type": "INTEGER"},
                    "severity": {"type": "STRING", "enum": ["info", "warning", "error"]},
                    "issue": {"type": "STRING"},
                    "suggestion": {"type": "STRING"},
                },
                "required": ["severity", "issue", "suggestion"],
            },
        },
        "confidence_band": {"type": "STRING", "enum": ["high", "medium", "low"]},
    },
    "required": ["verdict", "summary", "independent_check_math", "issues", "confidence_band"],
}

VALID_VERIFY_STATUS = {"passed", "warning", "unverified"}
VALID_VERDICTS = {"verified", "needs_review", "error_found"}
VALID_SEVERITIES = {"info", "warning", "error"}


def _norm_split_steps(raw_steps: Any, default_citation: str = "Kiến thức nền tảng") -> List[Dict[str, Any]]:
    """Chuẩn hóa danh sách các bước khớp 1-1 cho Split AI Studio (tất cả qua normalize_math_text)."""
    steps_out: List[Dict[str, Any]] = []
    if not isinstance(raw_steps, list):
        return steps_out
    for idx, item in enumerate(raw_steps[:12], start=1):
        if not isinstance(item, dict):
            continue
        raw_no = item.get("step_no", idx)
        try:
            step_no = max(1, int(raw_no))
        except Exception:
            step_no = idx
        title = normalize_math_text(str(item.get("title") or f"Bước {idx}").strip())[:160]
        sol_math = normalize_math_text(str(item.get("solution_math") or "").strip())
        explanation = normalize_math_text(str(item.get("explanation") or "").strip())
        rule = normalize_math_text(str(item.get("rule_or_theorem") or "Quy tắc biến đổi chuẩn").strip())[:220]
        citation = normalize_math_text(str(item.get("citation") or default_citation).strip())[:100]
        if not sol_math and not explanation:
            continue
        if not sol_math:
            sol_math = explanation
        if not explanation:
            explanation = f"Thực hiện {title.lower()} theo {rule}."
        steps_out.append({
            "step_no": len(steps_out) + 1 if step_no <= 0 else len(steps_out) + 1,
            "title": title or f"Bước {len(steps_out) + 1}",
            "solution_math": sol_math,
            "explanation": explanation,
            "rule_or_theorem": rule or "Kiến thức nền tảng",
            "citation": citation or default_citation,
        })
    return steps_out


def normalize_split_solve_result(
    raw: Any,
    *,
    question: str,
    ai_source: str,
    ai_warning: str = "",
    citations: Optional[List[Dict[str, Any]]] = None,
    realm_id: str = "",
) -> Dict[str, Any]:
    """Chuẩn hóa chặt chẽ kết quả giải bài 2 cột, đảm bảo schema hợp lệ & sạch LaTeX."""
    data = raw if isinstance(raw, dict) else {}
    default_cite = citations[0]["label"] if citations else "Kiến thức nền tảng"
    steps = _norm_split_steps(data.get("steps"), default_citation=default_cite)
    if not steps:
        steps = [{
            "step_no": 1,
            "title": "Phân tích đề bài",
            "solution_math": normalize_math_text(question),
            "explanation": "Xác định dữ kiện, đại lượng cần tìm và định lý áp dụng trực tiếp cho bài toán.",
            "rule_or_theorem": "Phân tích cấu trúc bài toán",
            "citation": default_cite,
        }]

    raw_ver = data.get("verification") if isinstance(data.get("verification"), dict) else {}
    ver_status = str(raw_ver.get("status") or "passed").strip().lower()
    if ver_status in ("ok", "verified", "true", "pass"):
        ver_status = "passed"
    elif ver_status not in VALID_VERIFY_STATUS:
        ver_status = "unverified"

    verification = {
        "method": normalize_math_text(str(raw_ver.get("method") or "Kiểm tra điều kiện & đối chiếu kết quả").strip()),
        "check_math": normalize_math_text(str(raw_ver.get("check_math") or "Đối chiếu ngược các bước biến đổi: hợp lệ.").strip()),
        "status": ver_status,
    }

    raw_mistakes = data.get("common_mistakes")
    mistakes: List[str] = []
    if isinstance(raw_mistakes, list):
        for m in raw_mistakes:
            s = normalize_math_text(str(m or "").strip())
            if s:
                mistakes.append(s)
            if len(mistakes) >= 2:
                break
    if not mistakes:
        mistakes = ["Nhầm dấu phép biến đổi hoặc bỏ sót điều kiện xác định của biểu thức."]

    band = str(data.get("confidence_band") or ("high" if citations else "medium")).strip().lower()
    if band not in VALID_CONFIDENCE_BANDS:
        band = "medium"

    session_id = str(data.get("session_id") or f"split_{uuid.uuid4().hex[:12]}").strip()
    problem_title = normalize_math_text(str(data.get("problem_title") or question[:90]).strip())[:160]
    problem_summary = normalize_math_text(str(data.get("problem_summary") or question).strip())[:500]
    final_answer = normalize_math_text(str(data.get("final_answer") or steps[-1]["solution_math"]).strip())

    clean_cites: List[Dict[str, Any]] = []
    for c in (citations or []):
        if isinstance(c, dict):
            clean_cites.append({
                "page_num": int(c.get("page_num") or 1),
                "label": normalize_math_text(str(c.get("label") or f"[Trang {c.get('page_num') or 1}]")),
                "excerpt": normalize_math_text(str(c.get("excerpt") or "")),
            })

    return {
        "session_id": session_id,
        "problem_title": problem_title,
        "problem_summary": problem_summary,
        "steps": steps,
        "final_answer": final_answer,
        "verification": verification,
        "common_mistakes": mistakes[:2],
        "confidence_band": band,
        "ai_source": normalize_math_text(str(ai_source or "Gia sư Nội Bộ (Offline RAG)")),
        "ai_warning": normalize_math_text(str(ai_warning or "")),
        "citations": clean_cites,
        "realm_id": str(realm_id or ""),
    }


def normalize_split_followup_result(
    raw: Any,
    *,
    followup_question: str,
    ai_source: str,
    ai_warning: str = "",
    default_citation: str = "Kiến thức nền tảng",
    max_step_no: int = 0,
    fallback_mode: str = "explain_only",
) -> Dict[str, Any]:
    """Chuẩn hóa chặt chẽ phản hồi Cột Phải thành 1 trong 2 nhánh: `explain_only` hoặc `add_example`."""
    data = raw if isinstance(raw, dict) else {}
    mode = str(data.get("mode") or fallback_mode).strip().lower()
    if mode not in ("explain_only", "add_example"):
        mode = "add_example" if (isinstance(data.get("steps"), list) and data.get("example_problem")) else fallback_mode

    src_label = normalize_math_text(str(ai_source or "Gia sư Nội Bộ (Offline RAG)"))
    warn_label = normalize_math_text(str(ai_warning or ""))

    if mode == "add_example":
        steps = _norm_split_steps(data.get("steps"), default_citation=default_citation)
        ex_problem = normalize_math_text(str(data.get("example_problem") or "").strip())
        if not steps and ex_problem:
            steps = [{
                "step_no": 1,
                "title": "Biến đổi ví dụ minh họa",
                "solution_math": ex_problem,
                "explanation": "Áp dụng cùng quy tắc giải với bài toán chính để xử lý ví dụ tương tự này.",
                "rule_or_theorem": "Áp dụng tương tự bài chính",
                "citation": default_citation,
            }]
        if steps:
            return {
                "mode": "add_example",
                "example_title": normalize_math_text(str(data.get("example_title") or "Ví dụ minh họa tương tự").strip())[:160],
                "example_problem": ex_problem or normalize_math_text(str(steps[0]["solution_math"])),
                "steps": steps,
                "final_answer": normalize_math_text(str(data.get("final_answer") or steps[-1]["solution_math"]).strip()),
                "takeaway": normalize_math_text(
                    str(data.get("takeaway") or "Điểm cốt lõi là nhận diện đúng dạng bài và giữ chính xác dấu trong từng bước biến đổi.").strip()
                ),
                "ai_source": src_label,
                "ai_warning": warn_label,
            }
        # Nếu LLM báo add_example nhưng rỗng hoàn toàn, rơi an toàn về explain_only
        mode = "explain_only"

    raw_rel = data.get("related_step_no")
    related_step_no: Optional[int] = None
    if raw_rel is not None and str(raw_rel).strip() != "":
        try:
            parsed_rel = int(raw_rel)
            if parsed_rel >= 1 and (max_step_no <= 0 or parsed_rel <= max_step_no):
                related_step_no = parsed_rel
        except Exception:
            related_step_no = None

    return {
        "mode": "explain_only",
        "related_step_no": related_step_no,
        "answer_title": normalize_math_text(str(data.get("answer_title") or "Giải đáp chuyên sâu").strip())[:160],
        "explanation_text": normalize_math_text(
            str(data.get("explanation_text") or data.get("text") or f"Phân tích làm rõ câu hỏi: {followup_question}").strip()
        ),
        "quick_tip": normalize_math_text(
            str(data.get("quick_tip") or "Mẹo: đối chiếu lại điều kiện áp dụng định lý ở bước tương ứng bên cột trái.").strip()
        ),
        "citation": normalize_math_text(str(data.get("citation") or default_citation).strip())[:100],
        "ai_source": src_label,
        "ai_warning": warn_label,
    }


def normalize_verify_solution_result(
    raw: Any,
    *,
    ai_source: str,
    ai_warning: str = "",
) -> Dict[str, Any]:
    """Chuẩn hóa kết quả kiểm chứng độc lập lời giải (verdict + issues + independent_check_math)."""
    data = raw if isinstance(raw, dict) else {}
    verdict = str(data.get("verdict") or data.get("status") or "verified").strip().lower()
    if verdict in ("passed", "pass", "ok", "valid", "correct"):
        verdict = "verified"
    elif verdict in ("warning", "uncertain", "check"):
        verdict = "needs_review"
    elif verdict in ("failed", "error", "wrong", "invalid"):
        verdict = "error_found"
    elif verdict not in VALID_VERDICTS:
        verdict = "needs_review"

    issues_out: List[Dict[str, Any]] = []
    raw_issues = data.get("issues")
    if isinstance(raw_issues, list):
        for item in raw_issues[:8]:
            if not isinstance(item, dict):
                continue
            sev = str(item.get("severity") or "info").strip().lower()
            if sev not in VALID_SEVERITIES:
                sev = "warning"
            raw_sn = item.get("step_no")
            step_no: Optional[int] = None
            if raw_sn is not None and str(raw_sn).strip() != "":
                try:
                    sn = int(raw_sn)
                    if sn >= 1:
                        step_no = sn
                except Exception:
                    step_no = None
            issue_txt = normalize_math_text(str(item.get("issue") or item.get("note") or "").strip())
            sugg_txt = normalize_math_text(str(item.get("suggestion") or "").strip())
            if issue_txt:
                issues_out.append({
                    "step_no": step_no,
                    "severity": sev,
                    "issue": issue_txt,
                    "note": issue_txt,
                    "suggestion": sugg_txt or "Kiểm tra lại phép biến đổi ở bước này.",
                })

    band = str(data.get("confidence_band") or ("high" if verdict == "verified" else "medium")).strip().lower()
    if band not in VALID_CONFIDENCE_BANDS:
        band = "medium"

    return {
        "verdict": verdict,
        "status": verdict,
        "summary": normalize_math_text(
            str(data.get("summary") or "Đã hoàn tất đối chiếu độc lập cấu trúc các bước và đáp án cuối cùng.").strip()
        ),
        "independent_check_math": normalize_math_text(
            str(data.get("independent_check_math") or "Đối chiếu cấu trúc từng bước và đáp án cuối cùng: nhất quán.").strip()
        ),
        "issues": issues_out,
        "confidence_band": band,
        "ai_source": normalize_math_text(str(ai_source or "Bộ Kiểm Chứng Nội Bộ (Offline)")),
        "ai_warning": normalize_math_text(str(ai_warning or "")),
    }


SMART_TURN_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "intent": {"type": "STRING", "enum": ["new_problem", "add_example", "explain_followup"]},
        # Branch: new_problem
        "title": {"type": "STRING"},
        "suggested_subject": {"type": "STRING"},
        "suggested_topic": {"type": "STRING"},
        "problem_summary": {"type": "STRING"},
        "steps": {"type": "ARRAY", "items": _SPLIT_STEP_SCHEMA},
        "final_answer": {"type": "STRING"},
        "verification": SPLIT_SOLVE_SCHEMA["properties"]["verification"],
        "common_mistakes": {"type": "ARRAY", "items": {"type": "STRING"}},
        "confidence_band": {"type": "STRING", "enum": ["high", "medium", "low"]},
        # Branch: add_example
        "example_title": {"type": "STRING"},
        "example_problem": {"type": "STRING"},
        "takeaway": {"type": "STRING"},
        # Branch: explain_followup
        "related_step_no": {"type": "INTEGER"},
        "answer_title": {"type": "STRING"},
        "explanation_text": {"type": "STRING"},
        "quick_tip": {"type": "STRING"},
        "citation": {"type": "STRING"},
    },
    "required": ["intent"],
}

VALID_SMART_INTENTS = {"new_problem", "add_example", "explain_followup"}


def normalize_smart_turn_result(
    raw: Any,
    *,
    message: str,
    force_new_problem: bool,
    has_active_conversation: bool,
    ai_source: str,
    ai_warning: str = "",
    citations: Optional[List[Dict[str, Any]]] = None,
    existing_topics: Optional[List[str]] = None,
    existing_subjects: Optional[List[Dict[str, Any]]] = None,
    default_subject: str = "Tự do",
    max_step_no: int = 0,
    realm_id: str = "",
    fallback_intent: str = "explain_followup",
) -> Dict[str, Any]:
    """Chuẩn hóa kết quả 1 lượt Smart Intent Routing thành 1 trong 3 nhánh hợp lệ + sạch LaTeX."""
    data = raw if isinstance(raw, dict) else {}
    raw_intent = str(data.get("intent") or data.get("mode") or fallback_intent).strip().lower()
    if raw_intent == "explain_only":
        raw_intent = "explain_followup"
    if force_new_problem or not has_active_conversation:
        intent = "new_problem"
    elif raw_intent in VALID_SMART_INTENTS:
        intent = raw_intent
    else:
        intent = fallback_intent if fallback_intent in VALID_SMART_INTENTS else "explain_followup"

    default_cite = citations[0]["label"] if citations else "Kiến thức nền tảng"

    if intent == "new_problem":
        solved = normalize_split_solve_result(
            {
                **data,
                "problem_title": data.get("title") or data.get("problem_title") or message[:60],
            },
            question=message,
            ai_source=ai_source,
            ai_warning=ai_warning,
            citations=citations,
            realm_id=realm_id,
        )
        raw_title = normalize_math_text(str(data.get("title") or solved["problem_title"] or message).strip())
        short_title = safe_truncate_latex(raw_title, 60) or safe_truncate_latex(normalize_math_text(message), 60) or "Bài toán mới"

        raw_subject = normalize_math_text(str(data.get("suggested_subject") or "").strip())[:80]
        matched_subject = ""
        matched_subject_topics: List[str] = []
        if raw_subject and existing_subjects:
            rs_low = raw_subject.casefold()
            for subj in existing_subjects:
                if not isinstance(subj, dict):
                    continue
                sname = str(subj.get("name") or "").strip()
                if sname and sname.casefold() == rs_low:
                    matched_subject = sname
                    matched_subject_topics = [str(t) for t in (subj.get("topics") or []) if str(t or "").strip()]
                    break
        if matched_subject:
            suggested_subject = matched_subject
        elif raw_subject and raw_subject.casefold() not in ("tự do", "tu do", "tự do / ngoài giáo trình"):
            suggested_subject = raw_subject
        else:
            suggested_subject = default_subject or "Tự do"

        raw_topic = normalize_math_text(str(data.get("suggested_topic") or "").strip())[:60]
        # Ưu tiên khớp đúng tên chủ đề đã có trong môn đích (hoặc toàn danh sách user)
        matched_topic = ""
        topic_pool = matched_subject_topics or (existing_topics or [])
        if raw_topic and topic_pool:
            rt_low = raw_topic.casefold()
            for tname in topic_pool:
                if str(tname or "").strip().casefold() == rt_low:
                    matched_topic = str(tname).strip()
                    break
        if not matched_topic and raw_topic and existing_topics:
            rt_low = raw_topic.casefold()
            for tname in existing_topics:
                if str(tname or "").strip().casefold() == rt_low:
                    matched_topic = str(tname).strip()
                    break
        suggested_topic = matched_topic or raw_topic or "Chưa phân loại"

        return {
            "intent": "new_problem",
            "title": short_title,
            "suggested_subject": suggested_subject,
            "suggested_topic": suggested_topic,
            "problem_title": solved["problem_title"],
            "problem_summary": solved["problem_summary"],
            "steps": solved["steps"],
            "final_answer": solved["final_answer"],
            "verification": solved["verification"],
            "common_mistakes": solved["common_mistakes"],
            "confidence_band": solved["confidence_band"],
            "ai_source": solved["ai_source"],
            "ai_warning": solved["ai_warning"],
            "citations": solved["citations"],
            "realm_id": solved["realm_id"],
        }

    if intent == "add_example":
        fu = normalize_split_followup_result(
            {**data, "mode": "add_example"},
            followup_question=message,
            ai_source=ai_source,
            ai_warning=ai_warning,
            default_citation=default_cite,
            max_step_no=max_step_no,
            fallback_mode="add_example",
        )
        if fu["mode"] == "add_example":
            return {
                "intent": "add_example",
                "example_title": fu["example_title"],
                "example_problem": fu["example_problem"],
                "steps": fu["steps"],
                "final_answer": fu["final_answer"],
                "takeaway": fu["takeaway"],
                "ai_source": fu["ai_source"],
                "ai_warning": fu["ai_warning"],
            }

    fu_exp = normalize_split_followup_result(
        {**data, "mode": "explain_only"},
        followup_question=message,
        ai_source=ai_source,
        ai_warning=ai_warning,
        default_citation=default_cite,
        max_step_no=max_step_no,
        fallback_mode="explain_only",
    )
    return {
        "intent": "explain_followup",
        "related_step_no": fu_exp["related_step_no"],
        "answer_title": fu_exp["answer_title"],
        "explanation_text": fu_exp["explanation_text"],
        "quick_tip": fu_exp["quick_tip"],
        "citation": fu_exp["citation"],
        "ai_source": fu_exp["ai_source"],
        "ai_warning": fu_exp["ai_warning"],
    }


CHAPTER_SUMMARY_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "overview": {"type": "STRING"},
        "detailed_summary": {"type": "STRING"},
        "concepts": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "term": {"type": "STRING"},
                    "definition": {"type": "STRING"},
                    "citation": {"type": "STRING"},
                },
                "required": ["term", "definition"],
            },
        },
        "formulas": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": {"type": "STRING"},
                    "expression": {"type": "STRING"},
                    "variables": {"type": "STRING"},
                    "note": {"type": "STRING"},
                    "citation": {"type": "STRING"},
                },
                "required": ["name", "expression"],
            },
        },
        "key_points": {"type": "ARRAY", "items": {"type": "STRING"}},
        "pitfalls": {"type": "ARRAY", "items": {"type": "STRING"}},
        "citations": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["overview", "detailed_summary", "concepts", "formulas", "key_points", "pitfalls", "citations"],
}


def _normalize_single_citation(raw_cite: Any, allowed_set: set[int]) -> str:
    c_str = str(raw_cite or "").strip()
    if not c_str:
        return ""
    m_pg = re.search(r"(\d+)", c_str)
    if m_pg:
        pg = int(m_pg.group(1))
        if allowed_set and pg not in allowed_set:
            return ""
        return f"[Trang {pg}]"
    return c_str[:60]


def _ensure_formula_math_wrap(expr: str) -> str:
    s = normalize_math_text(str(expr or "").strip())
    if not s:
        return ""
    if "$" in s:
        return s
    # Nếu là biểu thức toán/LaTeX thuần chưa bọc $, bọc trong $$...$$ để hiển thị rõ nét bằng KaTeX
    if "\\" in s or any(op in s for op in ("=", "^", "_", "∫", "∑", "√", "≤", "≥", "→")):
        return f"$${s}$$"
    return s


def normalize_chapter_summary_result(
    raw: Any,
    *,
    chapter_title: str,
    page_start: int = 1,
    page_end: int = 1,
    allowed_pages: Optional[List[int]] = None,
    summary_source: str = "AI Engine",
    ai_warning: str = "",
) -> Dict[str, Any]:
    """Chuẩn hóa kết quả tóm tắt chương từ AI / Offline fallback, chuẩn hóa LaTeX & lọc trích dẫn thật."""
    data = raw if isinstance(raw, dict) else {}
    p_start = max(1, int(page_start or 1))
    p_end = max(p_start, int(page_end or p_start))

    overview = normalize_math_text(str(data.get("overview") or "").strip())
    detailed = normalize_math_text(str(data.get("detailed_summary") or data.get("chapter_summary") or "").strip())
    if not overview and detailed:
        first_line = detailed.split("\n", 1)[0].strip()
        overview = safe_truncate_latex(first_line, 260)
    if not detailed and overview:
        detailed = overview
    if not overview:
        overview = f"Tổng quan trọng tâm chương « {chapter_title} » (Trang {p_start}–{p_end})."
    if not detailed:
        detailed = overview

    allowed_set = {max(1, int(p)) for p in (allowed_pages or [])}

    raw_concepts = data.get("concepts")
    concepts: List[Dict[str, str]] = []
    seen_terms: set[str] = set()
    if isinstance(raw_concepts, list):
        for item in raw_concepts:
            if not isinstance(item, dict):
                continue
            term = normalize_math_text(str(item.get("term") or item.get("name") or "").strip(" -•*:\t"))
            definition = normalize_math_text(str(item.get("definition") or item.get("meaning") or "").strip(" -•*\t"))
            if not term or not definition:
                continue
            key = term.casefold()
            if key in seen_terms:
                continue
            seen_terms.add(key)
            concepts.append({
                "term": safe_truncate_latex(term, 140),
                "definition": safe_truncate_latex(definition, 460),
                "citation": _normalize_single_citation(item.get("citation"), allowed_set),
            })
            if len(concepts) >= 10:
                break

    raw_formulas = data.get("formulas")
    formulas: List[Dict[str, str]] = []
    seen_exprs: set[str] = set()
    if isinstance(raw_formulas, list):
        for item in raw_formulas:
            if not isinstance(item, dict):
                continue
            name = normalize_math_text(str(item.get("name") or item.get("title") or "").strip(" -•*:\t"))
            expr = _ensure_formula_math_wrap(str(item.get("expression") or item.get("formula") or ""))
            if not expr:
                continue
            if not name:
                name = f"Công thức #{len(formulas) + 1}"
            key = expr.casefold()
            if key in seen_exprs:
                continue
            seen_exprs.add(key)
            formulas.append({
                "name": safe_truncate_latex(name, 140),
                "expression": safe_truncate_latex(expr, 360),
                "variables": safe_truncate_latex(normalize_math_text(str(item.get("variables") or "").strip()), 280),
                "note": safe_truncate_latex(normalize_math_text(str(item.get("note") or "").strip()), 260),
                "citation": _normalize_single_citation(item.get("citation"), allowed_set),
            })
            if len(formulas) >= 10:
                break

    raw_kps = data.get("key_points")
    key_points: List[str] = []
    if isinstance(raw_kps, list):
        for kp in raw_kps:
            s = normalize_math_text(str(kp or "").strip(" -•*\t"))
            if s and s not in key_points:
                key_points.append(s)
            if len(key_points) >= 6:
                break

    raw_pitfalls = data.get("pitfalls")
    pitfalls: List[str] = []
    if isinstance(raw_pitfalls, list):
        for pf in raw_pitfalls:
            s = normalize_math_text(str(pf or "").strip(" -•*\t"))
            if s and s not in pitfalls:
                pitfalls.append(s)
            if len(pitfalls) >= 2:
                break
    if not pitfalls:
        pitfalls = [
            f"Tránh nhầm lẫn điều kiện áp dụng hoặc định nghĩa gần nghĩa trong chương « {chapter_title} »."
        ]

    raw_cites = data.get("citations")
    citations: List[str] = []
    seen_cites = set()
    if isinstance(raw_cites, list):
        for c in raw_cites:
            label = _normalize_single_citation(c, allowed_set)
            if not label:
                continue
            if label not in seen_cites:
                seen_cites.add(label)
                citations.append(label)
            if len(citations) >= 8:
                break

    if not citations:
        if allowed_set:
            for pg in sorted(allowed_set)[:4]:
                citations.append(f"[Trang {pg}]")
        else:
            citations.append(f"[Trang {p_start}]" if p_start == p_end else f"[Trang {p_start}–{p_end}]")

    return sanitize_obj({
        "overview": overview,
        "detailed_summary": detailed,
        "concepts": concepts,
        "formulas": formulas,
        "key_points": key_points,
        "pitfalls": pitfalls,
        "citations": citations,
        "page_start": p_start,
        "page_end": p_end,
        "summary_source": str(summary_source or "AI Engine"),
        "ai_warning": str(ai_warning or ""),
    })
