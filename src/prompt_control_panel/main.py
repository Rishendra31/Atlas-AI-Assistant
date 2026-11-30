"""Streamlit entry point for the Module 03 capstone.

Wiring
------
1. Load ``.env`` from repo root, project root, and cwd (first match wins per
   ``python-dotenv`` rules).
2. Initialize session state (users, conversations, trace buffers).
3. ``st.navigation`` — **Chat** (main loop) and **Docs** (student guide).
4. Chat page: sidebar controls → ``ui.chat.render_chat``.

Run via the root shim::

    make run
    # equivalent: streamlit run app.py
"""

from __future__ import annotations

import streamlit as st
from dotenv import load_dotenv

from prompt_control_panel import config, workflows
from prompt_control_panel.orchestration import examples_for_workflow, user_id_from_name
from prompt_control_panel.paths import PROJECT_ROOT
from prompt_control_panel.ui.chat import render_chat
from prompt_control_panel.ui.session import init_session
from prompt_control_panel.ui.sidebar import (
    render_advanced_controls,
    render_model_controls,
    render_task_controls,
    render_usage_summary,
    render_user_controls,
)

load_dotenv(PROJECT_ROOT.parents[2] / ".env")
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv()


def _render_chat_page() -> None:
    """Chat page: sidebar controls and main conversation area."""
    with st.sidebar:
        st.title("💬 Chat controls")
        user_id, conv_id = render_user_controls()
        st.divider()
        workflow_key = render_task_controls()
        st.divider()
        model_settings = render_model_controls(workflow_key)
        st.divider()
        advanced = render_advanced_controls(model_settings)
        st.divider()
        render_usage_summary(user_id, conv_id)

    workflow_key = st.session_state.get("capstone_task_mode", workflow_key)
    examples = examples_for_workflow(workflow_key)
    user_name = next(
        name
        for name in st.session_state.capstone_saved_user_names
        if user_id_from_name(name) == user_id
    )

    st.title("💬 Atlas AI Assistant")
    st.caption(
        f"**{user_name}** · {workflows.WORKFLOWS[workflow_key].label} · "
        f"{model_settings['provider'].title()} · "
        f"{config.label(model_settings['provider'], model_settings['model'])}"
    )

    render_chat(
        user_id,
        conv_id,
        workflow_key,
        model_settings,
        advanced,
        examples,
    )


def main() -> None:
    """Configure Streamlit and run Chat or Docs via sidebar navigation."""
    st.set_page_config(
        page_title="Atlas AI Assistant",
        page_icon="💬",
        layout="wide",
    )

    init_session()

    chat_page = st.Page(_render_chat_page, title="Chat", icon="💬", default=True)
    st.navigation([chat_page]).run()
