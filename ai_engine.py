"""
Facade tương thích ngược cho tầng AI & Document Extraction.
Toàn bộ kết nối AI đi qua đúng 1 interface `LLMGateway(ABC)` (`UnifiedLLMGateway`) điều phối
3 lớp độc lập: `GeminiGateway`, `OpenAICompatibleGateway` và `OllamaGateway`.
"""

from typing import Any, Dict, Optional

from core.ai_config import PROVIDER_OPENAI, resolve_ai_provider
from core.security import (
    neutralize_prompt_tags,
    normalize_math_text,
    pseudonymize_name,
    sanitize_latex,
    sanitize_obj,
)
from gateways.document_extractor import (
    ALLOWED_EXTENSIONS,
    MAX_AI_TEXT_CHARS,
    MAX_DOCX_XML_BYTES,
    MAX_PDF_PAGES_ANALYZED,
    DefaultDocumentExtractor,
    sample_document_text,
)
from gateways.errors import (
    DEFAULT_GEMINI_TIMEOUT_SEC,
    GeminiAPIError,
    LLMGatewayError,
    get_gemini_timeout,
)
from gateways.gemini_gateway import (
    GeminiAIGateway,
    GeminiGateway,
    call_gemini_json,
)
from gateways.llm_gateway import LLMGateway, UnifiedLLMGateway
from gateways.local_fallback_gateway import (
    MAX_GAUSS_QUESTION_CHARS,
    RuleBasedAIGateway,
)
from gateways.ollama_gateway import (
    OllamaAIGateway,
    OllamaGateway,
    call_ollama_chat_json,
    get_ollama_config,
)
from gateways.openai_compatible import (
    OpenAICompatibleGateway,
    call_openai_compatible_json,
)
from gateways.quiz_quality_gate import (
    audit_quiz_bank,
    check_latex_balanced,
    rebalance_answer_positions,
)
from gateways.schemas import (
    AIAnalysisResult,
    BossModelInfo,
    CONCEPT_EXTRACTION_SCHEMA,
    DOCUMENT_ANALYSIS_SCHEMA,
    FlashcardItem,
    GAUSS_TUTOR_SCHEMA,
    QUIZ_GENERATION_V2_SCHEMA,
    QuizQuestion,
    RealmNode,
    validate_ai_analysis,
)

_default_extractor = DefaultDocumentExtractor()
_default_local_gateway = RuleBasedAIGateway()
_default_ollama_gateway = OllamaGateway(fallback_gateway=_default_local_gateway)

# Dùng lambda tra cứu động để giữ tương thích 100% với monkeypatch trong test_smoke.py / pytest
_default_gemini_gateway = GeminiGateway(
    fallback_gateway=_default_ollama_gateway,
    json_caller=lambda **kwargs: call_gemini_json(**kwargs),
)
_default_openai_gateway = OpenAICompatibleGateway(
    fallback_gateway=_default_ollama_gateway,
    json_caller=lambda **kwargs: call_openai_compatible_json(**kwargs),
)

# 1 điểm vào LLMGateway(ABC) DUY NHẤT cho cả Tạo Quiz/Phân tích PDF, Gia sư Gauss và check_ai_connection.py
_default_ai_gateway: LLMGateway = UnifiedLLMGateway(
    gemini=_default_gemini_gateway,
    openai=_default_openai_gateway,
    ollama=_default_ollama_gateway,
    local=_default_local_gateway,
)


def call_llm_json(**kwargs) -> Dict[str, Any]:
    """Helper gọi JSON tương thích ngược (chọn Gemini hoặc OpenAI-compatible theo `AI_PROVIDER`)."""
    if resolve_ai_provider()["provider"] == PROVIDER_OPENAI:
        return call_openai_compatible_json(**kwargs)
    return call_gemini_json(**kwargs)


def extract_text_from_bytes(filename: str, content_bytes: bytes) -> Dict[str, Any]:
    return _default_extractor.extract(filename, content_bytes)


def local_analyze_document(clean_name: str, full_text: str, pages_count: int) -> Dict[str, Any]:
    return _default_local_gateway.analyze_document(clean_name, full_text, pages_count)


def analyze_uploaded_document(clean_name: str, full_text: str, pages_count: int) -> Dict[str, Any]:
    return _default_ai_gateway.analyze_document(clean_name, full_text, pages_count)


def ask_gauss_tutor(
    question: str,
    realm_name: str,
    realm_summary: str,
    user_name: str,
    realm_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    return _default_ai_gateway.ask_tutor(
        question,
        realm_name,
        realm_summary,
        user_name,
        realm_context=realm_context,
    )
