"""External gateways & document extractors implementing core.interfaces (`LLMGateway(ABC)`)."""

from gateways.document_extractor import DefaultDocumentExtractor
from gateways.errors import GeminiAPIError, LLMGatewayError
from gateways.gemini_gateway import GeminiAIGateway, GeminiGateway
from gateways.llm_gateway import BaseStructuredLLMGateway, LLMGateway, UnifiedLLMGateway
from gateways.local_fallback_gateway import RuleBasedAIGateway
from gateways.ollama_gateway import OllamaAIGateway, OllamaGateway
from gateways.openai_compatible import OpenAICompatibleGateway

__all__ = [
    "LLMGateway",
    "BaseStructuredLLMGateway",
    "UnifiedLLMGateway",
    "GeminiGateway",
    "GeminiAIGateway",
    "OpenAICompatibleGateway",
    "OllamaGateway",
    "OllamaAIGateway",
    "RuleBasedAIGateway",
    "DefaultDocumentExtractor",
    "LLMGatewayError",
    "GeminiAPIError",
]
