"""Chat turn rendering and collapsed per-call diagnostics."""

from __future__ import annotations

from typing import Any

import streamlit as st

from prompt_control_panel import llm


def render_turn(turn: dict[str, Any]) -> None:
    """Render one stored chat turn in the main history column.

    Args:
        turn: Turn dict from ``memory.turns`` / ``memory.append_turn``. Expected
            keys:

            * ``role`` (``str``): ``"user"`` or ``"assistant"`` (chat bubble style).
            * ``content`` (``str``, optional): Markdown message body.
            * ``image_bytes`` (``bytes``, optional): Attached image for user turns.
            Assistant turns may also include ``receipt``, ``trace_stages``,
            ``run_id``, and ``reasoning``; those are shown via
            ``render_under_the_hood``.

    Side effects:
        Renders a ``st.chat_message`` bubble with optional image, markdown body,
        and (for assistant turns) the collapsed diagnostics expander.
    """
    with st.chat_message(turn["role"]):
        if turn.get("image_bytes"):
            st.image(turn["image_bytes"], caption="Attached image", width=240)
        elif turn.get("has_image"):
            st.caption(
                "Attached image (saved as metadata only — re-attach to send to the model again)"
            )
        if turn.get("content"):
            st.markdown(turn["content"])
        if turn["role"] == "assistant":
            render_under_the_hood(turn)


def render_under_the_hood(turn: dict[str, Any]) -> None:
    """Show per-call diagnostics for an assistant turn.

    Args:
        turn: Assistant turn dict. Optional keys:

            * ``receipt`` (``dict``): Serialized ``llm.Receipt`` fields for token
              and cost lines.
            * ``trace_stages`` (``list[str]``): Ordered trace stage labels for
              this run.
            * ``run_id`` (``str``): Correlation id linking trace events.
            * ``reasoning`` (``str``): Provider-exposed chain-of-thought text.

    Side effects:
        Renders a collapsed ``"Under the hood"`` expander with receipt code
        block, trace stages, run id caption, and reasoning markdown when present.
    """
    with st.expander("Under the hood", expanded=False):
        receipt = turn.get("receipt")
        if receipt:
            st.code("\n".join(llm.Receipt(**receipt).as_lines()), language="text")
        stages = turn.get("trace_stages", [])
        if stages:
            st.markdown("**Trace stages**")
            st.code("\n".join(stages), language="text")
        if turn.get("run_id"):
            st.caption(f"Run ID: `{turn['run_id']}`")
        if turn.get("reasoning"):
            st.markdown("**Provider-exposed reasoning**")
            st.markdown(turn["reasoning"])
