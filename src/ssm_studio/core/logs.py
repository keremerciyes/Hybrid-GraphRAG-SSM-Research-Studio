"""Structured logging configuration targeting stderr only."""

from __future__ import annotations

import logging
import sys
from typing import cast

import structlog


class _StderrLoggerFactory:
    """Create PrintLogger instances bound to the current sys.stderr at log time."""

    def __call__(self, *args: object) -> structlog.PrintLogger:
        _ = args
        return structlog.PrintLogger(file=sys.stderr)


def configure_logging(level: str = "INFO", *, json_output: bool = False) -> None:
    """Configure structlog to emit all structured logs to stderr."""
    numeric_level = logging.getLevelNamesMapping().get(level.upper(), logging.INFO)
    renderer: structlog.types.Processor = (
        structlog.processors.JSONRenderer()
        if json_output
        else structlog.dev.ConsoleRenderer(colors=False)
    )
    structlog.reset_defaults()
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        logger_factory=_StderrLoggerFactory(),
        cache_logger_on_first_use=False,
    )


def get_logger(name: str) -> structlog.typing.FilteringBoundLogger:
    """Return a bound structlog logger tagged with module name."""
    logger = cast(structlog.typing.FilteringBoundLogger, structlog.get_logger(name))
    return logger.bind(logger=name)
