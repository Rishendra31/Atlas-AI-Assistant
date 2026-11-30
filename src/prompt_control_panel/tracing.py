"""Metadata-only trace events, redaction, and JSONL persistence.

Default mode records stage names and numeric metadata only. Optional debug
logging (sidebar toggle) includes prompt/response *content* — intended for
local teaching, not production.

Redaction strips API keys and credential-like field names before events are
appended to session state or ``logs/trace.jsonl``.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4

_REDACTED = "[REDACTED]"

# Token count fields are observability data, not secrets — never redact these.
_OBSERVABILITY_TOKEN_FIELDS = frozenset(
    {
        "input_tokens",
        "output_tokens",
        "cached_tokens",
        "max_tokens",
    }
)

_CREDENTIAL_KEY_TERMS = (
    "api_key",
    "authorization",
    "secret",
    "password",
)

_PROVIDER_PATTERNS = (
    re.compile(r"Bearer\s+\S+", re.IGNORECASE),
    re.compile(r"sk-ant-[\w-]+"),
    re.compile(r"sk-[\w-]+"),
    re.compile(r"gsk_[\w-]+"),
)


class TraceSink(Protocol):
    """Minimal interface for append-only trace backends."""

    def emit(self, event: dict[str, Any]) -> None: ...


@dataclass
class JsonlTraceSink:
    """Append one JSON object per line to a local file.

    Concrete ``TraceSink`` implementation for durable trace persistence under
    ``logs/trace.jsonl``.

    Attributes:
        path: Destination JSONL file path.

    Side effects:
        ``emit`` creates parent directories and appends to the file.
    """

    path: Path

    def emit(self, event: dict[str, Any]) -> None:
        """Append one redacted trace event as a JSON line.

        Args:
            event: Serializable trace event dict (typically from
                ``make_event``).

        Side effects:
            Creates ``path.parent`` if missing; appends one UTF-8 JSON line
            to ``path``.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, ensure_ascii=False) + "\n")


def new_run_id() -> str:
    """Generate a unique id correlating all trace stages for one user submit.

    Returns:
        A 32-character lowercase hex string from ``uuid4().hex``.

    Side effects:
        None — pure UUID generation.
    """
    return uuid4().hex


def _is_sensitive_key(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    if normalized in _OBSERVABILITY_TOKEN_FIELDS:
        return False
    if normalized == "token" or normalized.endswith("_token"):
        return True
    return any(term in normalized for term in _CREDENTIAL_KEY_TERMS)


def _redact_string(value: str, secrets: tuple[str, ...]) -> str:
    redacted = value
    for secret in secrets:
        if secret:
            redacted = redacted.replace(secret, _REDACTED)
    for pattern in _PROVIDER_PATTERNS:
        redacted = pattern.sub(_REDACTED, redacted)
    return redacted


def redact(value: Any, *, secrets: tuple[str, ...] = ()) -> Any:
    """Recursively redact sensitive keys, provider key patterns, and secrets.

    Walks dicts, lists, tuples, and strings. Credential-like dict keys and
    known provider API key patterns are replaced with ``"[REDACTED]"``.
    Observability token count fields are never redacted.

    Args:
        value: Arbitrary JSON-serializable structure to sanitize.
        secrets: Optional explicit secret strings to replace in string leaves.

    Returns:
        A deep copy of ``value`` with sensitive material redacted. Scalar
        non-string types are returned unchanged.

    Side effects:
        None — returns a new structure without mutating the input.
    """
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for key, item in value.items():
            if _is_sensitive_key(key):
                redacted[key] = _REDACTED
            else:
                redacted[key] = redact(item, secrets=secrets)
        return redacted
    if isinstance(value, list):
        return [redact(item, secrets=secrets) for item in value]
    if isinstance(value, tuple):
        return tuple(redact(item, secrets=secrets) for item in value)
    if isinstance(value, str):
        return _redact_string(value, secrets)
    return value


def make_event(
    stage: str,
    *,
    run_id: str,
    metadata: dict[str, Any] | None = None,
    content: dict[str, Any] | None = None,
    include_content: bool = False,
    secrets: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Build one trace event dict with UTC timestamp and redacted payloads.

    Args:
        stage: Trace stage name (e.g. ``"model.completed"``).
        run_id: Correlation id from ``new_run_id`` for this user submit.
        metadata: Optional metadata dict merged into the event after redaction.
        content: Optional prompt/response payload included when debug logging
            is enabled.
        include_content: When ``True``, attach a redacted ``content`` key.
        secrets: Explicit secret strings passed through to ``redact``.

    Returns:
        A dict with ``timestamp``, ``stage``, ``run_id``, ``metadata``, and
        optionally ``content`` — all sensitive fields redacted.

    Side effects:
        None — pure dict construction.
    """
    event: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "stage": stage,
        "run_id": run_id,
        "metadata": redact(metadata or {}, secrets=secrets),
    }
    if include_content:
        event["content"] = redact(content or {}, secrets=secrets)
    return event
