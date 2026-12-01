"""Transient retry policy for LLM and embedding requests (429/5xx/network only)."""

from __future__ import annotations

from dataclasses import dataclass

import httpx
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential_jitter

from ssm_studio.core.errors import ProviderUnavailableError


@dataclass(frozen=True)
class RetryPolicy:
    """Transient HTTP/network retry settings for ModelGateway."""

    max_attempts: int = 3
    min_wait_s: float = 0.05
    max_wait_s: float = 1.0


def is_retryable_error(exc: BaseException) -> bool:
    """Return True only for transient rate-limit, 5xx, or transport failures."""
    if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError, httpx.RemoteProtocolError)):
        return True
    if isinstance(exc, ProviderUnavailableError):
        return bool(exc.details.get("retryable", False))
    return False


def build_retrying(
    *,
    max_attempts: int = 3,
    min_wait_s: float = 0.05,
    max_wait_s: float = 1.0,
) -> AsyncRetrying:
    """Construct a tenacity AsyncRetrying controller with exponential backoff and jitter."""
    attempts = max(1, max_attempts)
    return AsyncRetrying(
        stop=stop_after_attempt(attempts),
        wait=wait_exponential_jitter(multiplier=min_wait_s, max=max_wait_s),
        retry=retry_if_exception(is_retryable_error),
        reraise=True,
    )
