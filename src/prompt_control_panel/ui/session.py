"""Streamlit session bootstrap, trace emission, and receipt aggregation."""

from __future__ import annotations

import os
from typing import Any

import streamlit as st

from prompt_control_panel import config, llm, memory, tracing
from prompt_control_panel.orchestration import format_cost_totals, user_id_from_name
from prompt_control_panel.paths import TRACE_PATH


def clear_pending_attachment() -> None:
    """Clear a staged image upload and reset the file-uploader widget.

    Side effects:
        Sets ``st.session_state.capstone_pending_image`` to ``None``.
        Increments ``st.session_state.capstone_uploader_nonce`` so the next
        ``st.file_uploader`` instance receives a fresh widget key.
    """
    st.session_state.capstone_pending_image = None
    st.session_state.capstone_uploader_nonce = (
        int(st.session_state.get("capstone_uploader_nonce", 0)) + 1
    )


def init_session() -> None:
    """Bootstrap capstone session state on first page load.

    Loads persisted user names from disk, seeds default session keys
    (active user, conversation, receipts, trace buffer, uploader state),
    and ensures an active conversation exists for the current user.

    Side effects:
        Calls ``memory.ensure_state`` and ``memory.load_user_names``.
        Writes missing keys into ``st.session_state`` without overwriting
        existing values.
        May create a default conversation via ``_ensure_active_conversation``.
    """
    memory.ensure_state(st.session_state)
    if not st.session_state.get("capstone_conversations_hydrated"):
        conv_warning = memory.hydrate_conversations(st.session_state)
        if conv_warning:
            existing = st.session_state.get("capstone_user_warning")
            st.session_state.capstone_user_warning = (
                f"{existing}\n{conv_warning}" if existing else conv_warning
            )
        st.session_state.capstone_conversations_hydrated = True
    names, warning = memory.load_user_names()
    defaults: dict[str, Any] = {
        "capstone_saved_user_names": names,
        "capstone_user_warning": warning,
        "capstone_active_user": user_id_from_name(names[0]),
        "capstone_active_conversation": None,
        "capstone_session_receipts": [],
        "capstone_trace_events": [],
        "capstone_pending_image": None,
        "capstone_uploader_nonce": 0,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value
    _ensure_active_conversation()


def _ensure_active_conversation() -> str:
    """Ensure the active user has a valid conversation id selected."""
    user_id = st.session_state.capstone_active_user
    conv_id = st.session_state.capstone_active_conversation
    ids = memory.conversation_ids(st.session_state, user_id)
    if conv_id and conv_id in ids:
        return conv_id
    if ids:
        st.session_state.capstone_active_conversation = ids[0]
        return ids[0]
    new_id = memory.create_conversation(st.session_state, user_id, "Main chat")
    st.session_state.capstone_active_conversation = new_id
    return new_id


def credential_secrets() -> tuple[str, ...]:
    """Collect loaded provider API keys for trace redaction.

    Returns:
        A tuple of non-empty API key strings read from environment variables
        named in ``config.API_KEY_ENV``. Empty or unset keys are omitted.

    Side effects:
        Reads process environment via ``os.getenv``; does not mutate state.
    """
    return tuple(v for v in (os.getenv(name) for name in config.API_KEY_ENV.values()) if v)


def trace_sink() -> tracing.JsonlTraceSink:
    """Return the default JSONL trace sink for this app.

    Returns:
        A ``tracing.JsonlTraceSink`` configured to append events to
        ``TRACE_PATH`` (``logs/trace.jsonl`` under the project root).

    Side effects:
        None until ``emit`` is called on the returned sink.
    """
    return tracing.JsonlTraceSink(TRACE_PATH)


def emit_trace(
    stage: str,
    *,
    run_id: str,
    metadata: dict[str, Any] | None = None,
    content: dict[str, Any] | None = None,
    include_content: bool = False,
) -> None:
    """Append one trace event to in-memory and on-disk trace logs.

    Args:
        stage: Trace stage label (e.g. ``"model.started"``, ``"receipt.calculated"``).
        run_id: Unique identifier grouping all events for one model call.
        metadata: Optional flat dict of run context (user, workflow, tokens, etc.).
        content: Optional payload dict; included only when ``include_content`` is
            ``True`` (e.g. prompt/response text for debug logging).
        include_content: When ``True``, ``content`` is embedded in the event;
            otherwise content is omitted for privacy.

    Raises:
        None. Disk write failures are caught and surfaced via ``st.warning``.

    Side effects:
        Appends the redacted event to ``st.session_state.capstone_trace_events``.
        Attempts to append the same event to ``logs/trace.jsonl`` via
        ``trace_sink().emit``. On ``OSError``, shows a Streamlit warning and
        keeps the in-memory copy.
    """
    secrets = credential_secrets()
    event = tracing.make_event(
        stage,
        run_id=run_id,
        metadata=metadata,
        content=content,
        include_content=include_content,
        secrets=secrets,
    )
    st.session_state.capstone_trace_events.append(event)
    try:
        trace_sink().emit(event)
    except OSError as exc:
        st.warning(f"Trace write failed (result kept): {exc}")


def conversation_receipts(user_id: str, conv_id: str) -> list[llm.Receipt]:
    """Rebuild receipt objects from assistant turns in one conversation.

    Args:
        user_id: Casefolded active user key from ``user_id_from_name``.
        conv_id: Conversation id whose assistant turns are scanned.

    Returns:
        A list of ``llm.Receipt`` instances reconstructed from each assistant
        turn that stored a ``receipt`` dict. Order matches turn order; turns
        without receipts are skipped.

    Side effects:
        Reads ``st.session_state`` via ``memory.turns``; does not mutate state.
    """
    receipts: list[llm.Receipt] = []
    for turn in memory.turns(st.session_state, user_id, conv_id):
        raw = turn.get("receipt")
        if not raw:
            continue
        receipts.append(llm.Receipt(**raw))
    return receipts


def session_receipts() -> list[llm.Receipt]:
    """Return all receipts accumulated during the current browser session.

    Returns:
        A shallow copy of the list stored at
        ``st.session_state.capstone_session_receipts``. Includes receipts from
        every conversation and user touched this session.

    Side effects:
        None; read-only access to session state.
    """
    return list(st.session_state.capstone_session_receipts)


def record_receipt(receipt: llm.Receipt) -> None:
    """Append one call receipt to the session-level usage accumulator.

    Args:
        receipt: Token and cost metadata from a completed model invocation.

    Side effects:
        Appends ``receipt`` to ``st.session_state.capstone_session_receipts``.
        Used by ``usage_summary_caption`` for session-wide cost totals.
    """
    st.session_state.capstone_session_receipts.append(receipt)


def ensure_conversation_id(user_id: str) -> str:
    """Resolve or create the active conversation id for a user.

    Args:
        user_id: Casefolded user key. Currently unused by the internal resolver,
            which reads ``st.session_state.capstone_active_user``; kept for a
            stable public API aligned with sidebar callers.

    Returns:
        The conversation id stored in ``st.session_state.capstone_active_conversation``
        after validation. If the prior selection is missing or invalid, selects
        the first existing conversation or creates ``"Main chat"``.

    Side effects:
        May update ``st.session_state.capstone_active_conversation`` and create
        a new conversation via ``memory.create_conversation``.
    """
    return _ensure_active_conversation()


def usage_summary_caption(user_id: str, conv_id: str) -> str:
    """Format a human-readable estimated-cost caption for the sidebar.

    Args:
        user_id: Casefolded user key for conversation-scoped receipts.
        conv_id: Conversation id for conversation-scoped receipts.

    Returns:
        A single-line summary string combining estimated cost totals for the
        given conversation and the entire browser session, produced by
        ``format_cost_totals``.

    Side effects:
        Reads conversation turns and session receipt lists; does not mutate state.
    """
    return format_cost_totals(conversation_receipts(user_id, conv_id), session_receipts())
