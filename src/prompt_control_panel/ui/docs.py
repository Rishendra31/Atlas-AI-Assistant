"""In-app Docs page — student guide rendered inside Streamlit."""

from __future__ import annotations

import streamlit as st

from prompt_control_panel import config, workflows
from prompt_control_panel.assets import list_sample_assets
from prompt_control_panel.orchestration import DEFAULT_FEW_SHOT
from prompt_control_panel.paths import PROJECT_ROOT

_DOCS = PROJECT_ROOT / "docs"


def _read_doc(name: str) -> str:
    path = _DOCS / name
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return f"*(Missing: docs/{name})*"


def render_docs_page() -> None:
    """Render the student documentation page."""
    st.title("📖 Docs")
    st.caption(
        "Quick reference while you work. Full markdown copies live in the `docs/` folder."
    )

    tab_start, tab_tasks, tab_samples, tab_controls, tab_files = st.tabs([
        "Start here",
        "Task examples",
        "Sample images",
        "Controls",
        "Project files",
    ])

    with tab_start:
        st.markdown(_read_doc("README.md"))

    with tab_tasks:
        st.markdown(_read_doc("TASK_EXAMPLES.md"))

    with tab_samples:
        _render_sample_images()

    with tab_controls:
        _render_controls_reference()

    with tab_files:
        _render_project_files()


def _render_sample_images() -> None:
    st.subheader("Sample images (lesson 3.13A)")
    st.markdown(
        "These files ship in `data/assets/`. On the **Chat** page, pick one from "
        "**Try a sample image** above the attach strip — or upload the file manually."
    )

    assets = list_sample_assets()
    if not assets:
        st.warning(
            "Sample images not found. Run:\n\n"
            "```bash\npython scripts/generate_sample_assets.py\n```"
        )
        return

    for asset in assets:
        workflow = workflows.WORKFLOWS[asset.task_mode]
        st.markdown(f"#### {asset.label}")
        st.caption(asset.hint)
        col_img, col_meta = st.columns([1, 1])
        with col_img:
            st.image(str(asset.path), caption=asset.filename, use_container_width=True)
        with col_meta:
            st.markdown(
                f"- **File:** `{asset.filename}`\n"
                f"- **Task mode:** {workflow.label}\n"
                f"- **Path:** `data/assets/{asset.filename}`"
            )
            if asset.task_mode == "receipt_extractor":
                st.code(
                    "Extract all visible receipt fields.",
                    language="text",
                )
            else:
                st.code(
                    "What error code is shown? What should the customer do next?",
                    language="text",
                )
        st.divider()


def _render_controls_reference() -> None:
    st.subheader("Sidebar controls")
    st.markdown(
        "| Control | What it does |\n"
        "|---|---|\n"
        "| **User** | Switch between saved display names |\n"
        "| **Conversation** | Pick a chat thread for the active user |\n"
        "| **Task mode** | Select one of four prompt workflows |\n"
        "| **Provider / Model** | Which LLM API to call |\n"
        "| **Reasoning effort** | More effort → more reasoning tokens (billed as output) |\n"
        "| **Temperature** | Randomness — disabled on some models |\n"
        "| **Context budget** | How much history is *sent* to the model (UI stays full) |\n"
        "| **Server-side prompt cache** | OpenAI Luna only — watch cached tokens on receipt |\n"
        "| **Under the hood** | Token receipt, run ID, trace stages per answer |"
    )

    st.subheader("Task modes at a glance")
    rows = []
    for wf in workflows.WORKFLOWS.values():
        rows.append(
            f"| **{wf.label}** | `{wf.variable}` | "
            f"{'Yes' if wf.history else 'No'} | "
            f"{'Yes' if wf.structured else 'No'} | "
            f"{'Required' if wf.vision else 'Optional' if wf.key == 'general_chat' else 'No'} |"
        )
    st.markdown(
        "| Mode | Input variable | History | Structured | Image |\n"
        "|---|---|---|---|---|\n" + "\n".join(rows)
    )

    st.subheader("Built-in few-shot pairs")
    st.caption("Injected automatically in **Few-Shot Classification** only.")
    for human, ai in DEFAULT_FEW_SHOT:
        st.markdown(f"- `{human}` → **{ai}**")

    st.subheader("Model capabilities")
    cap_rows = []
    for provider in config.providers():
        for model in config.models(provider):
            caps = []
            if config.supports(provider, model, "vision"):
                caps.append("vision")
            if config.supports(provider, model, "structured"):
                caps.append("structured")
            if config.supports(provider, model, "cache"):
                caps.append("cache")
            if config.is_free(provider, model):
                caps.append("free")
            cap_rows.append(
                f"| {config.label(provider, model)} | {', '.join(caps) or '—'} |"
            )
    st.markdown(
        "| Model | Capabilities |\n|---|---|\n" + "\n".join(cap_rows)
    )


def _render_project_files() -> None:
    st.subheader("Where things live")
    st.markdown(
        "| Path | Purpose |\n"
        "|---|---|\n"
        "| `prompts/` | Versioned system and user prompts |\n"
        "| `data/assets/` | Sample receipt and screenshot images |\n"
        "| `data/conversations.json` | Saved chat turns (local, gitignored) |\n"
        "| `logs/trace.jsonl` | Metadata-only request trace |\n"
        "| `src/prompt_control_panel/` | Application code |\n"
        "| `docs/` | Markdown documentation (same content as this page) |"
    )

    st.subheader("More documentation")
    for name, blurb in (
        ("README.md", "Install and quick start"),
        ("docs/README.md", "Documentation hub"),
        ("docs/TASK_EXAMPLES.md", "Copy-paste inputs per task"),
        ("docs/SYSTEM_SCHEMATIC.md", "Architecture and diagrams"),
        ("docs/PROJECT_TOOLING.md", "pyproject.toml and Makefile"),
        ("capstone_teaching_guide.md", "Instructor walkthrough"),
    ):
        path = PROJECT_ROOT / name if name != "README.md" else PROJECT_ROOT / name
        if path.is_file():
            st.markdown(f"- [`{name}`]({path}) — {blurb}")
