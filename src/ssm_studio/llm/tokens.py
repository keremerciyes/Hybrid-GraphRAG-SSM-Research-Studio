"""Token estimation utilities with offline-safe tiktoken support and heuristic fallback."""

from __future__ import annotations

import math
from collections.abc import Sequence

import tiktoken

from ssm_studio.core.contracts.llm import ChatMessage

_CHARS_PER_TOKEN = 3.8
_TOKENS_PER_MESSAGE = 4
_PRIMING_TOKENS = 2


class CalibratedTokenCounter:
    """Estimates token counts using tiktoken when cached, else a calibrated char heuristic."""

    def __init__(self, *, chars_per_token: float = _CHARS_PER_TOKEN) -> None:
        self._chars_per_token = max(1.0, chars_per_token)
        self._encoders: dict[str, tiktoken.Encoding | None] = {}

    def _get_encoder(self, model: str | None) -> tiktoken.Encoding | None:
        key = model or "cl100k_base"
        if key in self._encoders:
            return self._encoders[key]
        enc: tiktoken.Encoding | None = None
        try:
            if model:
                try:
                    enc = tiktoken.encoding_for_model(model)
                except KeyError:
                    enc = tiktoken.get_encoding("cl100k_base")
            else:
                enc = tiktoken.get_encoding("cl100k_base")
        except Exception:
            # Offline sandbox or uncached BPE files: fall back cleanly to deterministic heuristic.
            enc = None
        self._encoders[key] = enc
        return enc

    def count_text(self, text: str, *, model: str | None = None) -> int:
        """Estimate token count for plain text without raising on offline environments."""
        if not text:
            return 0
        enc = self._get_encoder(model)
        if enc is not None:
            return max(1, len(enc.encode(text, disallowed_special=())))
        return max(1, math.ceil(len(text) / self._chars_per_token))

    def count_messages(
        self,
        messages: Sequence[ChatMessage],
        *,
        model: str | None = None,
    ) -> int:
        """Estimate token count across structured chat messages including framing overhead."""
        if not messages:
            return 0
        total = _PRIMING_TOKENS
        for msg in messages:
            total += _TOKENS_PER_MESSAGE + self.count_text(msg.content, model=model)
        return total
