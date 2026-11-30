"""Main chat loop: history render, image attach, submit, and model dispatch.

Request flow (one user submit)
------------------------------
1. ``render_chat`` paints stored turns and the attach strip.
2. On submit: append user turn → ``execute_traced_request``.
3. Trim visible history to context budget (General Chat only uses it).
4. Dispatch:
   - **Stream** — text-only General Chat when streaming enabled.
   - **Invoke** — structured, vision, multimodal, or non-streaming paths via
     ``orchestration.run_traced_workflow``.
5. Append assistant turn, record receipt, clear pending attachment.

Sample vision images for manual testing live in ``data/assets/`` (lesson 3.13A).
"""

from __future__ import annotations

from time import perf_counter
from typing import Any

import streamlit as st
from langchain_core.messages import AIMessage

from prompt_control_panel import llm, memory, prompts, tracing, workflows
from prompt_control_panel.assets import list_sample_assets
from prompt_control_panel.orchestration import (
    build_model,
    bundle_for_workflow,
    cache_invoke_kwargs,
    rollback_last_user_turn,
    run_traced_workflow,
    submission_block_reason,
    trace_debug_content,
    trace_stages_for_run,
    validate_template,
)
from prompt_control_panel.ui.render import render_turn, render_under_the_hood
from prompt_control_panel.ui.session import clear_pending_attachment, emit_trace, record_receipt


def _pending_image() -> dict[str, Any] | None:
    """Return staged upload dict from session state, if any."""
    return st.session_state.get("capstone_pending_image")


def _load_sample_image(filename: str) -> None:
    """Stage a bundled sample image from ``data/assets/`` into session state."""
    for asset in list_sample_assets():
        if asset.filename == filename:
            st.session_state.capstone_pending_image = {
                "bytes": asset.path.read_bytes(),
                "mime_type": "image/png",
                "name": asset.filename,
            }
            return


def render_image_attach(workflow_key: str, model_settings: dict[str, Any]) -> tuple[bytes | None, str]:
    """Render the optional image attach strip above the chat input.

    Args:
        workflow_key: Active workflow id (e.g. ``"general_chat"``,
            ``"receipt_extractor"``). Used for capability pre-flight checks.
        model_settings: Sidebar model dial values. Expected keys:

            * ``provider`` (``str``): Provider id (e.g. ``"openai"``).
            * ``model`` (``str``): Model name for capability checks.
            * Other keys (``temperature``, ``max_tokens``, etc.) are ignored
              here but may be present on the same dict.

    Returns:
        A ``(image_bytes, mime_type)`` tuple. ``image_bytes`` is ``None`` when
        no image is staged; ``mime_type`` defaults to ``"image/png"``.

    Side effects:
        Renders Streamlit widgets (caption, file uploader, preview, Remove
        button). On upload, writes ``capstone_pending_image`` to session state
        with ``bytes``, ``mime_type``, and ``name``. Remove button calls
        ``clear_pending_attachment`` and ``st.rerun``. Shows a warning caption
        when ``submission_block_reason`` rejects the current attachment.
    """
    pending = _pending_image()
    samples = list_sample_assets()
    if samples:
        sample_labels = {a.filename: a.label for a in samples}
        picked = st.selectbox(
            "Try a sample image",
            ["None", *sample_labels.keys()],
            format_func=lambda k: "None" if k == "None" else sample_labels[k],
            key="capstone_sample_image_pick",
        )
        if picked != "None" and st.button("Load sample", key="capstone_load_sample"):
            _load_sample_image(picked)
            st.rerun()
        pending = _pending_image()

    st.caption("📎 Attach image (optional) — General Chat & Receipt Extraction")
    uploader_key = f"capstone_image_uploader_{st.session_state.get('capstone_uploader_nonce', 0)}"
    uploaded = st.file_uploader(
        "Attach image",
        type=["png", "jpg", "jpeg"],
        label_visibility="collapsed",
        key=uploader_key,
    )
    if uploaded is not None:
        st.session_state.capstone_pending_image = {
            "bytes": uploaded.getvalue(),
            "mime_type": uploaded.type or "image/png",
            "name": uploaded.name,
        }
        pending = st.session_state.capstone_pending_image

    image_bytes: bytes | None = None
    mime_type = "image/png"
    if pending:
        image_bytes = pending["bytes"]
        mime_type = pending["mime_type"]
        preview_col, clear_col = st.columns([3, 1])
        with preview_col:
            st.image(image_bytes, caption=pending.get("name", "Attached"), width=180)
        with clear_col:
            if st.button("Remove", key="capstone_clear_image"):
                clear_pending_attachment()
                st.rerun()

    if image_bytes:
        block = submission_block_reason(
            workflow_key, model_settings, image_bytes=image_bytes
        )
        if block:
            st.caption(f"⚠️ {block}")

    return image_bytes, mime_type


def run_streaming_general_chat(
    model,
    bundle: prompts.PromptBundle,
    text: str,
    history: list,
    invoke_kwargs: dict[str, Any],
) -> workflows.WorkflowResult:
    """Stream General Chat tokens into the UI via ``st.write_stream``.

    Args:
        model: LangChain chat model built from sidebar ``model_settings``.
        bundle: Selected prompt bundle for General Chat (system + template).
        text: Latest user message text for this turn.
        history: Trimmed prior turns as LangChain message objects.
        invoke_kwargs: Extra kwargs passed to ``stream`` (e.g. prompt-cache
            metadata from ``cache_invoke_kwargs``).

    Returns:
        A ``workflows.WorkflowResult`` with ``display`` set to the streamed
        answer text (or a placeholder when the token cap yields no visible
        output) and ``raw_message`` set to the final aggregated chunk.

    Side effects:
        Streams tokens to the active ``st.chat_message("assistant")`` context.
        May show ``st.warning`` when output is empty due to reasoning/token limits.
    """
    prompt = prompts.build_chat_prompt(bundle, include_history=True)
    values = {"input": text, "history": history}
    holder: dict[str, Any] = {}

    def _gen():
        full = None
        for chunk in (prompt | model).stream(values, **invoke_kwargs):
            full = chunk if full is None else full + chunk
            yield llm.message_text(chunk)
        holder["full"] = full

    answer = st.write_stream(_gen())
    full = holder.get("full")
    if not (answer and str(answer).strip()) and full is not None:
        meta = getattr(full, "response_metadata", {}) or {}
        reason = meta.get("finish_reason") or meta.get("stop_reason") or "length"
        st.warning(
            f"⚠️ No visible answer — token cap hit while reasoning "
            f"(finish reason: `{reason}`). Raise **Max tokens** or lower effort."
        )
        answer = "_(no visible answer — token budget spent on reasoning)_"
    return workflows.WorkflowResult(
        display=str(answer),
        raw_message=full,
    )


def execute_traced_request(
    *,
    workflow_key: str,
    bundle: prompts.PromptBundle,
    text: str,
    user_id: str,
    conv_id: str,
    model_settings: dict[str, Any],
    advanced: dict[str, Any],
    examples: tuple[tuple[str, str], ...] = (),
    image_bytes: bytes | None = None,
    mime_type: str = "image/png",
) -> llm.Receipt | None:
    """Run one traced model call after the user turn is already persisted.

    Chooses streaming (General Chat, text-only) or invoke (structured, vision,
    multimodal, or non-streaming) paths, emits trace stages, and persists the
    assistant turn on success.

    Args:
        workflow_key: Active workflow id from ``workflows.WORKFLOWS``.
        bundle: Prompt bundle for the selected workflow.
        text: User message text for this request.
        user_id: Casefolded active user key.
        conv_id: Active conversation id.
        model_settings: Sidebar model dial values. Expected keys:

            * ``provider`` (``str``): Provider id passed to ``build_model``.
            * ``model`` (``str``): Model name passed to ``build_model``.
            * ``temperature`` (``float``): Sampling temperature.
            * ``max_tokens`` (``int``): Output token cap.
            * ``timeout`` (``int``): Request timeout in seconds.
            * ``max_retries`` (``int``): Provider retry count.
            * ``reasoning_effort`` (``str | None``): ``"low"``/``"medium"``/``"high"``
              or ``None`` when reasoning is off.
            * ``force_invoke`` (``bool``): When ``True``, streaming is disabled
              (structured/vision workflows).

        advanced: Advanced sidebar settings. Expected keys:

            * ``context_budget`` (``int``): Max tokens of history sent to the
              model after trimming.
            * ``cache_enabled`` (``bool``): Whether to attach prompt-cache
              invoke kwargs.
            * ``streaming`` (``bool``): Whether General Chat may use the stream
              path (also requires workflow history and no image).
            * ``debug_content`` (``bool``): When ``True``, trace events include
              prompt/response content on disk.

        examples: Optional few-shot ``(input, output)`` pairs for workflows that
            support them.
        image_bytes: Optional attached image bytes for vision/multimodal calls.
        mime_type: MIME type for ``image_bytes`` (default ``"image/png"``).

    Returns:
        The ``llm.Receipt`` for the completed call, or ``None`` if the model
        call failed after rolling back the last user turn.

    Raises:
        None. Model errors are caught, shown via ``st.error``, and converted
        to a ``None`` return after rollback.

    Side effects:
        Emits trace events via ``emit_trace``. On success, appends an assistant
        turn to memory, calls ``record_receipt``, and renders the turn (stream
        path uses ``render_under_the_hood`` inside the assistant bubble; invoke
        path uses ``render_turn``). On failure, calls
        ``rollback_last_user_turn`` to remove the orphan user message.
    """
    workflow = workflows.WORKFLOWS[workflow_key]
    has_image = bool(image_bytes)

    run_id = tracing.new_run_id()
    base_meta = {
        "user_id": user_id,
        "conversation_id": conv_id,
        "workflow": workflow_key,
        "provider": model_settings["provider"],
        "model": model_settings["model"],
        "has_image": has_image,
    }

    visible = memory.turns(st.session_state, user_id, conv_id)
    trimmed, trimmed_count = memory.trimmed_messages(
        visible,
        max_tokens=advanced["context_budget"],
    )

    invoke_kwargs = cache_invoke_kwargs(
        model_settings["provider"],
        model_settings["model"],
        advanced["cache_enabled"],
        bundle,
    )

    use_stream = (
        workflow.history
        and advanced["streaming"]
        and not has_image
    )

    if use_stream:
        debug = advanced["debug_content"]
        debug_content = trace_debug_content(bundle, text, workflow_key) if debug else None
        emit_trace("request.accepted", run_id=run_id, metadata=base_meta, include_content=debug, content=debug_content)
        emit_trace(
            "prompt.selected",
            run_id=run_id,
            metadata={**base_meta, "prompt_id": bundle.prompt_id, "version": bundle.version},
            include_content=debug,
            content=debug_content,
        )
        emit_trace(
            "context.trimmed",
            run_id=run_id,
            metadata={
                **base_meta,
                "retained_turns": len(trimmed),
                "trimmed_turns": trimmed_count,
            },
            include_content=debug,
        )
        emit_trace("pipeline.built", run_id=run_id, metadata=base_meta, include_content=debug, content=debug_content)
        model_obj = build_model(model_settings)
        emit_trace("model.started", run_id=run_id, metadata=base_meta, include_content=debug)
        started = perf_counter()
        try:
            with st.chat_message("assistant"):
                result = run_streaming_general_chat(
                    model_obj, bundle, text, trimmed, invoke_kwargs
                )
                elapsed = perf_counter() - started
                reasoning = ""
                raw = result.raw_message
                if isinstance(raw, AIMessage):
                    reasoning = llm.message_reasoning(raw)
                receipt = llm.make_receipt(
                    model_settings["provider"],
                    model_settings["model"],
                    raw,
                    elapsed_seconds=elapsed,
                    prompt_id=bundle.prompt_id,
                    prompt_version=bundle.version,
                    retained_turns=len(trimmed),
                    trimmed_turns=trimmed_count,
                    task_mode=workflow_key,
                    delivery_mode="stream",
                )
                emit_trace(
                    "model.completed",
                    run_id=run_id,
                    metadata={**base_meta, "latency_seconds": round(elapsed, 3)},
                    include_content=debug,
                    content={"response": result.display} if debug else None,
                )
                emit_trace(
                    "receipt.calculated",
                    run_id=run_id,
                    metadata={
                        **base_meta,
                        "input_tokens": receipt.input_tokens,
                        "output_tokens": receipt.output_tokens,
                        "estimated_cost": receipt.estimated_cost,
                    },
                    include_content=debug,
                )
                emit_trace("turn.persisted", run_id=run_id, metadata=base_meta, include_content=debug)
                stages = trace_stages_for_run(st.session_state.capstone_trace_events, run_id)
                assistant_turn = {
                    "role": "assistant",
                    "content": result.display,
                    "reasoning": reasoning,
                    "receipt": receipt.as_dict(),
                    "run_id": run_id,
                    "trace_stages": stages,
                }
                memory.append_turn(
                    st.session_state,
                    user_id,
                    conv_id,
                    "assistant",
                    result.display,
                    reasoning=reasoning,
                    receipt=receipt.as_dict(),
                    run_id=run_id,
                    trace_stages=stages,
                )
                record_receipt(receipt)
                render_under_the_hood(assistant_turn)
            return receipt
        except Exception as exc:  # noqa: BLE001
            emit_trace(
                "model.failed",
                run_id=run_id,
                metadata={**base_meta, "error_type": type(exc).__name__},
                include_content=debug,
            )
            st.error(f"{type(exc).__name__}: {exc}")
            rollback_last_user_turn(st.session_state, user_id, conv_id)
            return None

    try:
        result, receipt, _elapsed = run_traced_workflow(
            workflow_key=workflow_key,
            bundle=bundle,
            text=text,
            model_settings=model_settings,
            advanced=advanced,
            emit=emit_trace,
            run_id=run_id,
            base_meta=base_meta,
            examples=examples,
            history=trimmed,
            trimmed_count=trimmed_count,
            image_bytes=image_bytes,
            mime_type=mime_type,
            model_builder=build_model,
        )
    except Exception as exc:  # noqa: BLE001
        st.error(f"{type(exc).__name__}: {exc}")
        rollback_last_user_turn(st.session_state, user_id, conv_id)
        return None

    reasoning = ""
    raw = result.raw_message
    if isinstance(raw, AIMessage):
        reasoning = llm.message_reasoning(raw)

    stages = trace_stages_for_run(st.session_state.capstone_trace_events, run_id)
    memory.append_turn(
        st.session_state,
        user_id,
        conv_id,
        "assistant",
        result.display,
        reasoning=reasoning,
        receipt=receipt.as_dict(),
        run_id=run_id,
        trace_stages=stages,
    )
    record_receipt(receipt)
    render_turn(
        {
            "role": "assistant",
            "content": result.display,
            "reasoning": reasoning,
            "receipt": receipt.as_dict(),
            "run_id": run_id,
            "trace_stages": stages,
        }
    )
    return receipt


def render_chat(
    user_id: str,
    conv_id: str,
    workflow_key: str,
    model_settings: dict[str, Any],
    advanced: dict[str, Any],
    examples: tuple[tuple[str, str], ...],
) -> None:
    """Paint chat history, attach strip, input box, and handle one submit cycle.

    Args:
        user_id: Casefolded active user key.
        conv_id: Active conversation id.
        workflow_key: Selected task mode key (e.g. ``"general_chat"``).
        model_settings: Model dial dict from ``render_model_controls``. See
            ``execute_traced_request`` for key documentation.
        advanced: Advanced settings dict from ``render_advanced_controls``. See
            ``execute_traced_request`` for key documentation.
        examples: Few-shot examples tuple for the active workflow.

    Side effects:
        Renders all stored turns via ``render_turn``. On submit: validates
        template, appends a user turn, renders the user bubble, invokes
        ``execute_traced_request``, then clears pending attachment. May show
        error/warning captions when submission is blocked or validation fails.
        Returns early without dispatch when input is empty (except receipt
        extraction with an image-only submit).
    """
    for turn in memory.turns(st.session_state, user_id, conv_id):
        render_turn(turn)

    image_bytes, mime_type = render_image_attach(workflow_key, model_settings)

    block = submission_block_reason(
        workflow_key,
        model_settings,
        image_bytes=image_bytes,
    )
    if block and not image_bytes:
        st.caption(f"⚠️ Chat disabled: {block}")

    placeholder = {
        "general_chat": "Type a message…",
        "expense_classifier": "Describe an expense…",
        "support_triage": "Paste a customer message…",
        "receipt_extractor": "Optional extraction instruction…",
    }[workflow_key]

    disabled = bool(block)
    prompt = st.chat_input(placeholder, disabled=disabled)
    if not prompt and not (image_bytes and workflow_key == "receipt_extractor"):
        return
    if not prompt and image_bytes and workflow_key == "receipt_extractor":
        prompt = "Extract all visible receipt fields."

    if block:
        return

    bundle = bundle_for_workflow(workflow_key)
    template_err = validate_template(workflow_key, bundle, prompt or " ")
    if template_err:
        st.error(template_err)
        return

    memory.append_turn(
        st.session_state,
        user_id,
        conv_id,
        "user",
        prompt or "",
        image_bytes=image_bytes,
        mime_type=mime_type,
    )
    with st.chat_message("user"):
        if image_bytes:
            st.image(image_bytes, caption="Attached image", width=240)
        if prompt:
            st.markdown(prompt)

    execute_traced_request(
        workflow_key=workflow_key,
        bundle=bundle,
        text=prompt or "",
        user_id=user_id,
        conv_id=conv_id,
        model_settings=model_settings,
        advanced=advanced,
        examples=examples,
        image_bytes=image_bytes,
        mime_type=mime_type,
    )
    clear_pending_attachment()
