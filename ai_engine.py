"""
Facade tương thích ngược cho tầng AI & Document Extraction.
Logic thực tế đã được tách sang `core/` và `gateways/` theo chuẩn Interface (ABC).
"""

from typing import Any, Dict

from core.security import (
    neutralize_prompt_tags,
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
)
from gateways.gemini_gateway import (
    GeminiAIGateway,
    GeminiAPIError,
    call_gemini_json,
)
from gateways.local_fallback_gateway import (
    MAX_GAUSS_QUESTION_CHARS,
    RuleBasedAIGateway,
)
from gateways.schemas import (
    AIAnalysisResult,
    BossModelInfo,
    DOCUMENT_ANALYSIS_SCHEMA,
    FlashcardItem,
    GAUSS_TUTOR_SCHEMA,
    QuizQuestion,
    RealmNode,
    validate_ai_analysis,
)

_default_extractor = DefaultDocumentExtractor()
_default_local_gateway = RuleBasedAIGateway()
# Dùng lambda tra cứu call_gemini_json động để giữ tương thích monkeypatch trong test_smoke.py
_default_ai_gateway = GeminiAIGateway(
    fallback_gateway=_default_local_gateway,
    json_caller=lambda **kwargs: call_gemini_json(**kwargs),
)


def extract_text_from_bytes(filename: str, content_bytes: bytes) -> Dict[str, Any]:
    return _default_extractor.extract(filename, content_bytes)


def local_analyze_document(clean_name: str, full_text: str, pages_count: int) -> Dict[str, Any]:
    return _default_local_gateway.analyze_document(clean_name, full_text, pages_count)


def analyze_uploaded_document(clean_name: str, full_text: str, pages_count: int) -> Dict[str, Any]:
    return _default_ai_gateway.analyze_document(clean_name, full_text, pages_count)


def ask_gauss_tutor(question: str, realm_name: str, realm_summary: str, user_name: str) -> Dict[str, Any]:
    return _default_ai_gateway.ask_tutor(question, realm_name, realm_summary, user_name)
