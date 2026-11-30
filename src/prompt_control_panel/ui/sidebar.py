"""Sidebar controls: users, task mode, model dials, and advanced settings.

Each ``render_*`` function writes Streamlit widgets and returns plain dicts
consumed by ``ui.chat`` and ``orchestration``. Pre-flight capability warnings
use ``submission_block_reason`` so gates match the chat submit path.
"""

from __future__ import annotations

import os
from typing import Any

import streamlit as st

from prompt_control_panel import config, memory, workflows
from prompt_control_panel.orchestration import submission_block_reason, user_id_from_name
from prompt_control_panel.ui.session import clear_pending_attachment, ensure_conversation_id, usage_summary_caption


def render_user_controls() -> tuple[str, str]:
    """Render user picker, conversation list, and chat management buttons.

    Returns:
        ``(user_id, conversation_id)`` for the active chat after resolving
        sidebar selections and ensuring a valid conversation exists.

    Side effects:
        Renders Streamlit widgets in the sidebar. May update
        ``capstone_active_user``, ``capstone_active_conversation``,
        ``capstone_saved_user_names``, and ``capstone_user_warning`` in session
        state. Save-user and new/clear-chat buttons may call ``st.rerun``.
        Clears pending image attachments when the user or conversation changes.
    """
    st.subheader("Users & conversations")
    names = st.session_state.capstone_saved_user_names
    active_id = st.session_state.capstone_active_user
    active_index = next(
        (index for index, name in enumerate(names) if user_id_from_name(name) == active_id),
        0,
    )
    user_name = st.selectbox("User", names, index=active_index, key="capstone_user_select")
    user_id = user_id_from_name(user_name)
    if user_id != st.session_state.capstone_active_user:
        st.session_state.capstone_active_user = user_id
        st.session_state.capstone_active_conversation = None
        clear_pending_attachment()

    new_name = st.text_input(
        "Add user name",
        max_chars=40,
        help="Display names go to data/users.json; chat turns go to data/conversations.json.",
    )
    if st.button("Save user", use_container_width=True):
        try:
            names = memory.save_user_name(new_name)
            saved_name = next(
                name for name in names if name.casefold() == new_name.strip().casefold()
            )
            st.session_state.capstone_saved_user_names = names
            st.session_state.capstone_active_user = user_id_from_name(saved_name)
            st.session_state.capstone_active_conversation = None
            clear_pending_attachment()
            st.rerun()
        except (ValueError, OSError) as exc:
            st.warning(f"User name was not saved: {exc}")

    warning = st.session_state.get("capstone_user_warning")
    if warning:
        st.warning(warning)
        st.session_state.capstone_user_warning = None

    conv_id = ensure_conversation_id(user_id)
    conv_ids = memory.conversation_ids(st.session_state, user_id)
    titles = {
        cid: st.session_state.capstone_users[user_id]["conversations"][cid]["title"]
        for cid in conv_ids
    }
    if conv_ids:
        picked = st.selectbox(
            "Conversation",
            conv_ids,
            index=conv_ids.index(conv_id),
            format_func=lambda cid: titles[cid],
            key="capstone_conversation_select",
        )
        if picked != st.session_state.capstone_active_conversation:
            st.session_state.capstone_active_conversation = picked
            clear_pending_attachment()
            conv_id = picked

    if st.button("➕ New conversation", use_container_width=True):
        new_id = memory.create_conversation(
            st.session_state, user_id, f"Chat {len(conv_ids) + 1}"
        )
        st.session_state.capstone_active_conversation = new_id
        clear_pending_attachment()
        st.rerun()

    if st.button("🗑️ Clear chat", use_container_width=True):
        memory.clear_conversation(st.session_state, user_id, conv_id)
        clear_pending_attachment()
        st.rerun()

    st.caption("Chats persist in `data/conversations.json` after each turn.")

    return user_id, conv_id


def render_task_controls() -> str:
    """Render the task mode selectbox in the sidebar.

    Returns:
        The selected workflow key (e.g. ``"general_chat"``,
        ``"receipt_extractor"``). Same value is also stored under the widget
        key ``capstone_task_mode`` in session state.

    Side effects:
        Renders a Streamlit selectbox; does not mutate conversation or model state.
    """
    st.subheader("Task mode")
    mode_labels = {w.key: w.label for w in workflows.WORKFLOWS.values()}
    return st.selectbox(
        "Task mode",
        list(mode_labels.keys()),
        format_func=lambda k: mode_labels[k],
        key="capstone_task_mode",
    )


def render_model_controls(workflow_key: str) -> dict[str, Any]:
    """Render provider and model dials and return a ``model_settings`` dict.

    Args:
        workflow_key: Active workflow id; determines whether invoke mode is
            forced for structured or vision tasks.

    Returns:
        A dict consumed by ``ui.chat`` and ``orchestration.build_model``:

        * ``provider`` (``str``): Selected provider id.
        * ``model`` (``str``): Selected model name.
        * ``temperature`` (``float``): Sampling temperature (0.0–1.0).
        * ``max_tokens`` (``int``): Maximum output tokens per call.
        * ``timeout`` (``int``): HTTP timeout in seconds.
        * ``max_retries`` (``int``): Provider retry attempts.
        * ``reasoning_effort`` (``str | None``): ``"low"``, ``"medium"``,
          ``"high"``, or ``None`` when effort is off or unsupported.
        * ``force_invoke`` (``bool``): ``True`` when the workflow requires
          non-streaming invoke (structured or vision).

    Side effects:
        Renders Streamlit widgets. Shows capability warnings via
        ``submission_block_reason``, missing API key errors, and free-tier
        success captions. Does not write to session state beyond widget keys.
    """
    st.subheader("Model controls")
    workflow = workflows.WORKFLOWS[workflow_key]
    force_invoke = workflow.structured or workflow.vision

    provider = st.selectbox("Provider", config.providers(), format_func=str.title, key="capstone_provider")
    model = st.selectbox(
        "Model",
        config.models(provider),
        format_func=lambda m: config.label(provider, m),
        key="capstone_model",
    )

    reasoning_capable = config.is_reasoning(provider, model)
    temperature_capable = config.supports(provider, model, "temperature")
    effort = st.selectbox(
        "Reasoning effort",
        ["off", "low", "medium", "high"],
        disabled=not reasoning_capable,
        help=(
            "Only reasoning-capable models support this dial."
            if not reasoning_capable
            else "More effort → more reasoning tokens (billed as output)."
        ),
    )
    reasoning_on = reasoning_capable and effort != "off"

    temperature_disabled = reasoning_on or not temperature_capable
    temperature_help = (
        "This model uses effort-based reasoning instead of temperature."
        if not temperature_capable
        else (
            "Reasoning models ignore temperature — disabled while effort is on."
            if reasoning_on
            else "Controls randomness for text generation."
        )
    )
    temperature = st.slider(
        "Temperature",
        0.0,
        1.0,
        0.7,
        0.1,
        disabled=temperature_disabled,
        help=temperature_help,
    )
    max_tokens = st.slider("Max tokens", 64, 2048, 512, 64)
    col_a, col_b = st.columns(2)
    timeout = col_a.number_input("Timeout (s)", 5, 120, 30, 5)
    max_retries = col_b.number_input("Max retries", 0, 10, 2, 1)

    block = submission_block_reason(workflow_key, {"provider": provider, "model": model})
    if block:
        st.caption(f"⚠️ {block}")

    env_var = config.API_KEY_ENV[provider]
    if not os.getenv(env_var):
        st.error(f"Missing `{env_var}` — this provider will error.")
    elif config.is_free(provider, model):
        st.success("Free tier — $0.00 per call. 🆓")

    return {
        "provider": provider,
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "timeout": timeout,
        "max_retries": max_retries,
        "reasoning_effort": effort if reasoning_on else None,
        "force_invoke": force_invoke,
    }


def render_advanced_controls(model_settings: dict[str, Any]) -> dict[str, Any]:
    """Render the advanced settings expander and return an ``advanced`` dict.

    Args:
        model_settings: Model dial dict from ``render_model_controls``. Uses:

            * ``provider`` (``str``): For cache capability lookup.
            * ``model`` (``str``): For cache capability lookup.
            * ``force_invoke`` (``bool``): Disables streaming when ``True``.

    Returns:
        A dict consumed by ``ui.chat`` and ``orchestration.run_traced_workflow``:

        * ``context_budget`` (``int``): Token budget for trimmed history sent
          to the model (visible history in UI is unchanged).
        * ``cache_enabled`` (``bool``): Whether server-side prompt caching is
          active (also requires model support).
        * ``streaming`` (``bool``): Whether General Chat may stream tokens
          (forced off when ``force_invoke`` is ``True``).
        * ``debug_content`` (``bool``): Whether trace JSONL includes prompt and
          response content.

    Side effects:
        Renders an expander with sliders/toggles. Shows a warning when debug
        content logging is enabled.
    """
    with st.expander("Advanced settings", expanded=False):
        context_budget = st.slider(
            "Context budget (tokens)",
            256,
            4096,
            1024,
            128,
            help="Only the trimmed copy sent to the model — visible history stays intact.",
        )

        provider = model_settings["provider"]
        model = model_settings["model"]
        cache_supported = config.supports(provider, model, "cache")
        cache_toggle = st.toggle(
            "Server-side prompt cache",
            value=False,
            disabled=not cache_supported,
            help=(
                "Not supported for this model."
                if not cache_supported
                else "Routes repeated system prompts through provider cache metadata."
            ),
        )

        streaming = st.toggle(
            "Stream responses",
            value=True,
            disabled=model_settings["force_invoke"],
            help=(
                "Structured and vision workflows always use invoke mode."
                if model_settings["force_invoke"]
                else "Stream visible tokens for general text chat."
            ),
        )

        debug_content = st.toggle(
            "Debug content logging",
            value=False,
            help="Writes prompt/response content to local JSONL — use only for teaching.",
        )
        if debug_content:
            st.warning("Debug logging writes conversation content to disk.")

    return {
        "context_budget": context_budget,
        "cache_enabled": cache_toggle and cache_supported,
        "streaming": streaming and not model_settings["force_invoke"],
        "debug_content": debug_content,
    }


def render_usage_summary(user_id: str, conv_id: str) -> None:
    """Render a collapsed session and conversation cost summary in the sidebar.

    Args:
        user_id: Casefolded active user key for conversation-scoped totals.
        conv_id: Active conversation id for conversation-scoped totals.

    Side effects:
        Renders a collapsed Streamlit expander with an estimated-cost caption
        from ``usage_summary_caption``.
    """
    with st.expander("Usage summary", expanded=False):
        st.caption(usage_summary_caption(user_id, conv_id))
