"""Typed exception hierarchy rooted at StudioError."""

from __future__ import annotations

from typing import ClassVar


class StudioError(Exception):
    """Base exception for all domain and infrastructure errors in SSM Studio."""

    default_code: ClassVar[str] = "STUDIO_ERROR"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        details: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code or self.default_code
        self.message = message
        self.details: dict[str, object] = dict(details) if details is not None else {}


class ConfigurationError(StudioError):
    """Raised when configuration or environment settings are invalid."""

    default_code = "CONFIGURATION_ERROR"


class LLMError(StudioError):
    """Base exception for model gateway and inference errors."""

    default_code = "LLM_ERROR"


class ContextOverflowError(LLMError):
    """Raised before sending a prompt that exceeds the target profile context budget."""

    default_code = "CONTEXT_OVERFLOW"


class StructuredOutputError(LLMError):
    """Raised when model output fails schema validation after allowed retries."""

    default_code = "STRUCTURED_OUTPUT_ERROR"


class ProviderUnavailableError(LLMError):
    """Raised when an LLM or embedding endpoint is unreachable or rejects requests."""

    default_code = "PROVIDER_UNAVAILABLE"


class BudgetExceededError(LLMError):
    """Raised when an operation would exceed configured token or USD budgets."""

    default_code = "BUDGET_EXCEEDED"


class EmbeddingFingerprintMismatchError(LLMError):
    """Raised when the configured embedder does not match the active corpus fingerprint."""

    default_code = "EMBEDDING_FINGERPRINT_MISMATCH"


class DatabaseError(StudioError):
    """Raised when Postgres or Supabase operations fail."""

    default_code = "DATABASE_ERROR"


class IngestionError(StudioError):
    """Base exception for document ingestion pipeline failures."""

    default_code = "INGESTION_ERROR"


class ParseError(IngestionError):
    """Raised when PDF parsing yields invalid or empty output."""

    default_code = "PARSE_ERROR"


class VerificationError(StudioError):
    """Raised when agent output verification fails fatally."""

    default_code = "VERIFICATION_ERROR"
