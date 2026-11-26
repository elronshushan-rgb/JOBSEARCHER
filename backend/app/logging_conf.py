"""Logging setup.

Privacy rule: resume text and profile content must never be logged. Code should only log
identifiers and sizes. As a defensive second layer, RedactingFilter truncates any very long
log message (a likely sign that document content slipped into a log call).
"""

from __future__ import annotations

import logging

MAX_LOG_MESSAGE_CHARS = 500

# Third-party loggers that emit document content at DEBUG level (pdfminer logs every
# decoded glyph). Pinned to WARNING regardless of LOG_LEVEL.
CONTENT_LEAKING_LOGGERS = ("pdfminer", "pdfplumber", "docx", "PIL")


def silence_content_loggers() -> None:
    for name in CONTENT_LEAKING_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        if len(msg) > MAX_LOG_MESSAGE_CHARS:
            record.msg = msg[:200] + f"... [truncated {len(msg) - 200} chars]"
            record.args = None
        return True


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(RedactingFilter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
    silence_content_loggers()
