"""External gateways & document extractors implementing core.interfaces."""

from gateways.document_extractor import DefaultDocumentExtractor
from gateways.local_fallback_gateway import RuleBasedAIGateway
from gateways.gemini_gateway import GeminiAIGateway, GeminiAPIError

__all__ = [
    "DefaultDocumentExtractor",
    "RuleBasedAIGateway",
    "GeminiAIGateway",
    "GeminiAPIError",
]
