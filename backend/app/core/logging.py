from __future__ import annotations

import logging
import re
from typing import Any

# Patterns that must never appear in logs
_SECRET_PATTERNS = [
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(r"(ya29\.[A-Za-z0-9\-_]+)"),
    re.compile(r"(gh[pousr]_[A-Za-z0-9]{16,})"),
    re.compile(r"(sk-[A-Za-z0-9\-_]{16,})"),
    re.compile(r"((?:access_token|refresh_token|client_secret|password|api_key|authorization)[\"']?\s*[:=]\s*[\"']?)([^\"'\s&,]+)", re.IGNORECASE),
]


def redact_secrets(text: str) -> str:
    if not text:
        return text
    redacted = text
    redacted = _SECRET_PATTERNS[0].sub(r"\1[REDACTED]", redacted)
    redacted = _SECRET_PATTERNS[1].sub("[REDACTED_GOOGLE_TOKEN]", redacted)
    redacted = _SECRET_PATTERNS[2].sub("[REDACTED_GITHUB_TOKEN]", redacted)
    redacted = _SECRET_PATTERNS[3].sub("[REDACTED_API_KEY]", redacted)
    redacted = _SECRET_PATTERNS[4].sub(r"\1[REDACTED]", redacted)
    return redacted


class SecretRedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            new_args: list[Any] = []
            for arg in record.args if isinstance(record.args, tuple) else (record.args,):
                new_args.append(redact_secrets(arg) if isinstance(arg, str) else arg)
            record.args = tuple(new_args)
        return True


def configure_logging(level: int = logging.INFO) -> None:
    root = logging.getLogger()
    root.setLevel(level)
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
        )
        root.addHandler(handler)
    redactor = SecretRedactingFilter()
    for handler in root.handlers:
        if not any(isinstance(f, SecretRedactingFilter) for f in handler.filters):
            handler.addFilter(redactor)
