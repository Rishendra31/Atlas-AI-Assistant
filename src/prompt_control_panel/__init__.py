"""Prompt Engineering Control Panel — Module 03 capstone.

A Streamlit application that extends the Module 02 LLM control panel with
externalized prompts, task workflows, multimodal chat, structured output,
tracing, and per-user conversation state.

Package layout
--------------
config          Provider/model registry and capability flags.
llm             Model construction, token extraction, cost receipts.
prompts         Versioned prompt bundles loaded from ``prompts/``.
workflows       Task modes, Pydantic schemas, LangChain invoke paths.
memory          Session users, visible turns, context trimming.
orchestration   Request gates, traced execution, shared helpers.
tracing         Metadata-only trace events and redaction.
paths           Project-root constants (prompts, data, logs, assets).
ui              Streamlit sidebar, chat loop, session wiring.
main            Application entry point (``streamlit run app.py``).

Public API surface is intentionally small; most modules are imported by
``main`` and ``ui`` rather than consumed as a library.
"""

__version__ = "0.3.0"
