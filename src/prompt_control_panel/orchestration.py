"""Request orchestration: gates, tracing hooks, and workflow dispatch.

Sits between the Streamlit UI and ``workflows`` / ``llm``. Every provider call
that goes through ``run_traced_workflow`` emits a consistent trace stage
sequence:

    request.accepted → prompt.selected → context.trimmed → pipeline.built
    → model.started → model.completed|failed → validation.* → receipt.calculated
    → turn.persisted

``submission_block_reason`` centralizes pre-flight checks (API keys, vision,
structured output, required attachments) so sidebar and chat share one source
of truth with ``config.py``.
"""

from __future__ import annotations

import hashlib
import os
from time import perf_counter
from typing import Any, Callable

from langchain_core.messages import AIMessage

from prompt_control_panel import config, llm, memory, prompts, tracing, workflows

# Built-in few-shot pairs for expense classification (lesson 3.9).
DEFAULT_FEW_SHOT = (
    ("Uber ride to client meeting", "Travel"),
    ("Starbucks coffee", "Food"),
    ("AWS monthly bill", "Bills"),
)


def submission_block_reason(
    workflow_key: str,
    model_settings: dict[str, Any],
    *,
    image_bytes: bytes | None = None,
) -> str | None:
    """Return a user-visible block reason, or ``None`` when submission is allowed.

    Central pre-flight gate shared by sidebar and chat UI. Checks run in
    order: missing API key → image/task compatibility → model capability
    flags → vision workflow without attachment.

    Args:
        workflow_key: Task mode key into ``workflows.WORKFLOWS``.
        model_settings: Sidebar dict with ``provider`` and ``model`` keys.
        image_bytes: Optional attached image payload for multimodal workflows.

    Returns:
        A human-readable block message when submission must be prevented,
        otherwise ``None``.

    Side effects:
        Reads environment variables via ``os.getenv``; does not mutate state.
    """
    workflow = workflows.WORKFLOWS[workflow_key]
    provider = model_settings["provider"]
    model = model_settings["model"]

    env_var = config.API_KEY_ENV[provider]
    if not os.getenv(env_var):
        return f"Missing API key `{env_var}`."

    if image_bytes:
        if workflow_key not in workflows.IMAGE_SUPPORTED_WORKFLOWS:
            return (
                "Images work in General Chat and Receipt Extraction modes. "
                "Switch task mode or remove the attachment."
            )
        if not config.supports(provider, model, "vision"):
            return "Selected model does not support vision — pick a vision-capable model."

    if workflow.vision and not config.supports(provider, model, "vision"):
        return "Selected model does not support vision."
    if workflow.structured and not config.supports(provider, model, "structured"):
        return "Selected model does not support structured output."
    if workflow.vision and not image_bytes:
        return "Attach an image before running receipt extraction."
    return None


def effective_cache_key(bundle: prompts.PromptBundle) -> str:
    """Derive a stable cache key from prompt id/version plus system prompt hash.

    Args:
        bundle: Loaded prompt bundle whose ``cache_key`` and ``system`` text
            define the cache scope.

    Returns:
        A string ``"{prompt_id}:{version}:{sha256_prefix}"`` where the hash
        prefix covers the full system prompt so content edits invalidate cache
        routing even when the semver folder is unchanged.

    Side effects:
        None — pure hashing.
    """
    digest = hashlib.sha256(bundle.system.encode("utf-8")).hexdigest()[:16]
    return f"{bundle.cache_key}:{digest}"


def cache_invoke_kwargs(
    provider: str,
    model: str,
    cache_enabled: bool,
    bundle: prompts.PromptBundle,
) -> dict[str, Any]:
    """Prompt-cache invoke kwargs scoped to one loaded bundle.

    Args:
        provider: Provider id (e.g. ``"openai"``, ``"anthropic"``).
        model: Model name for capability lookup.
        cache_enabled: Whether server-side prompt caching is active.
        bundle: Loaded prompt bundle used to derive ``effective_cache_key``.

    Returns:
        Provider-specific keyword arguments for ``model.invoke`` (empty when
        caching is disabled or unsupported).

    Side effects:
        None — delegates to ``llm.cache_invoke_kwargs``.
    """
    return llm.cache_invoke_kwargs(
        provider,
        model,
        cache_enabled,
        effective_cache_key(bundle),
    )


def format_cost_totals(
    conversation_receipt_objs: list[llm.Receipt],
    session_receipt_objs: list[llm.Receipt],
) -> str:
    """One-line caption for conversation and session estimated spend.

    Args:
        conversation_receipt_objs: Receipts for the active conversation only.
        session_receipt_objs: All receipts accumulated in the current session.

    Returns:
        A formatted caption with conversation total, session total, and count
        of calls whose cost could not be estimated.

    Side effects:
        None — read-only aggregation via ``llm.sum_receipts``.
    """
    conv_total, _ = llm.sum_receipts(conversation_receipt_objs)
    sess_total, sess_unknown = llm.sum_receipts(session_receipt_objs)
    return (
        f"Conversation estimated total: ${conv_total:.6f} · "
        f"Session estimated total: ${sess_total:.6f} · "
        f"Unknown-cost calls: {sess_unknown}"
    )


def trace_debug_content(
    bundle: prompts.PromptBundle,
    text: str,
    workflow_key: str,
) -> dict[str, Any]:
    """Payload written to trace ``content`` when debug logging is enabled.

    Args:
        bundle: Selected prompt bundle for the run.
        text: Raw user input text for the current turn.
        workflow_key: Task mode key into ``workflows.WORKFLOWS``.

    Returns:
        A dict with ``system_prompt``, ``user_template``, ``input``, and
        ``variable`` keys suitable for trace event ``content``.

    Side effects:
        None — pure dict construction.
    """
    workflow = workflows.WORKFLOWS[workflow_key]
    return {
        "system_prompt": bundle.system,
        "user_template": bundle.user_template,
        "input": text,
        "variable": workflow.variable,
    }


def bundle_for_workflow(workflow_key: str) -> prompts.PromptBundle:
    """Load the pinned prompt bundle for a task mode.

    Args:
        workflow_key: Task mode key into ``workflows.WORKFLOWS``.

    Returns:
        The production-pinned ``PromptBundle`` for the workflow's ``prompt_id``.

    Raises:
        KeyError: If ``workflow_key`` is unknown or has no pinned version.
        FileNotFoundError: Propagated from ``load_pinned_prompt`` when bundle
            files are missing.

    Side effects:
        Reads prompt files from disk via ``prompts.load_pinned_prompt``.
    """
    prompt_id = workflows.WORKFLOWS[workflow_key].prompt_id
    return prompts.load_pinned_prompt(prompt_id)


def examples_for_workflow(workflow_key: str) -> tuple[tuple[str, str], ...]:
    """Return workflow-specific few-shot examples (expense classifier only).

    Args:
        workflow_key: Task mode key into ``workflows.WORKFLOWS``.

    Returns:
        ``DEFAULT_FEW_SHOT`` pairs when ``workflow_key`` is
        ``"expense_classifier"``; an empty tuple for all other modes.

    Side effects:
        None — read-only lookup.
    """
    return DEFAULT_FEW_SHOT if workflow_key == "expense_classifier" else ()


def user_id_from_name(name: str) -> str:
    """Normalize a display name to a case-insensitive session key.

    Args:
        name: Raw display name from the user picker or input field.

    Returns:
        Stripped, case-folded string used as the key in ``capstone_users``.

    Side effects:
        None — pure string normalization.
    """
    return name.strip().casefold()


def trace_stages_for_run(
    events: list[dict[str, Any]],
    run_id: str,
) -> list[str]:
    """Collect trace stage names for one ``run_id`` in emission order.

    Args:
        events: Flat list of trace event dicts (session or JSONL replay).
        run_id: Correlation id shared by all stages of one user submit.

    Returns:
        Stage name strings (e.g. ``"model.completed"``) for matching events,
        preserving list order.

    Side effects:
        None — read-only filtering.
    """
    return [event["stage"] for event in events if event.get("run_id") == run_id]


def validate_template(
    workflow_key: str,
    bundle: prompts.PromptBundle,
    text: str,
) -> str | None:
    """Validate user input against the workflow's ``user.md`` template variables.

    Args:
        workflow_key: Task mode key into ``workflows.WORKFLOWS``.
        bundle: Loaded prompt bundle whose ``user_template`` is tested.
        text: Raw user input bound to the workflow's template variable.

    Returns:
        An error message string when ``bundle.render`` fails, otherwise
        ``None`` when all required placeholders can be filled.

    Side effects:
        None — dry-run render only; does not call the model.
    """
    workflow = workflows.WORKFLOWS[workflow_key]
    try:
        bundle.render(**{workflow.variable: text or " "})
    except ValueError as exc:
        return str(exc)
    return None


def build_model(model_settings: dict[str, Any]):
    """Build a LangChain model from sidebar ``model_settings`` dict.

    Args:
        model_settings: Sidebar configuration with ``provider``, ``model``,
            ``temperature``, ``max_tokens``, ``timeout``, ``max_retries``,
            and ``reasoning_effort`` keys.

    Returns:
        A LangChain chat model instance configured for the selected provider.

    Side effects:
        May read API keys from environment via ``llm.build_model``.
    """
    return llm.build_model(
        model_settings["provider"],
        model_settings["model"],
        temperature=model_settings["temperature"],
        max_tokens=model_settings["max_tokens"],
        timeout=model_settings["timeout"],
        max_retries=model_settings["max_retries"],
        reasoning_effort=model_settings["reasoning_effort"],
    )


def rollback_last_user_turn(
    state: dict[str, Any],
    user_id: str,
    conv_id: str,
) -> None:
    """Remove the last user turn after a failed model call (orphan cleanup).

    When a model invocation fails after the user message was persisted, this
    rolls back the dangling user turn so the conversation stays consistent.

    Args:
        state: Mutable Streamlit session state dict containing
            ``capstone_users``.
        user_id: Case-folded user key from ``user_id_from_name``.
        conv_id: Active conversation id within ``user_id``.

    Side effects:
        Mutates ``state["capstone_users"][user_id]["conversations"][conv_id]
        ["turns"]`` in place when the last turn is a user message.
    """
    turns = memory.turns(state, user_id, conv_id)
    if turns and turns[-1]["role"] == "user":
        state["capstone_users"][user_id]["conversations"][conv_id]["turns"].pop()
        memory.persist_conversations(state)


def run_traced_workflow(
    *,
    workflow_key: str,
    bundle: prompts.PromptBundle,
    text: str,
    model_settings: dict[str, Any],
    advanced: dict[str, Any],
    emit: Callable[..., None],
    run_id: str,
    base_meta: dict[str, Any],
    examples: tuple[tuple[str, str], ...] = (),
    history: list | None = None,
    trimmed_count: int = 0,
    image_bytes: bytes | None = None,
    mime_type: str = "image/png",
    persist_stage: str = "turn.persisted",
    model_builder: Callable[[dict[str, Any]], Any] | None = None,
    text_runner: Callable[..., workflows.WorkflowResult] | None = None,
    vision_runner: Callable[..., workflows.WorkflowResult] | None = None,
) -> tuple[workflows.WorkflowResult, llm.Receipt, float]:
    """Execute one traced provider call end-to-end.

    Emits the standard trace stage sequence (``request.accepted`` through
    ``turn.persisted``), invokes the text or vision workflow runner, builds
    a usage receipt, and returns normalized results.

    Args:
        workflow_key: Task mode key into ``workflows.WORKFLOWS``.
        bundle: Selected prompt bundle for this run.
        text: User input text (or vision instruction override).
        model_settings: Sidebar dict with provider, model, and generation
            parameters passed to ``build_model``.
        advanced: Advanced sidebar flags; uses ``debug_content`` and
            ``cache_enabled``.
        emit: Callable accepting ``(stage, *, run_id, metadata, ...)`` that
            appends trace events (typically wraps ``tracing.make_event``).
        run_id: Correlation id from ``tracing.new_run_id`` for this submit.
        base_meta: Metadata dict merged into every trace event for the run.
        examples: Optional few-shot pairs forwarded to ``run_text_workflow``.
        history: Pre-trimmed LangChain messages for General Chat history
            mode; ignored for non-history workflows.
        trimmed_count: Number of turns dropped by ``memory.trimmed_messages``;
            recorded on the usage receipt.
        image_bytes: Optional image payload for vision or multimodal chat.
        mime_type: MIME type for ``image_bytes`` (default ``"image/png"``).
        persist_stage: Final trace stage name (default ``"turn.persisted"``).
        model_builder: Injectable model factory for tests; defaults to
            ``build_model``.
        text_runner: Injectable text workflow runner; defaults to
            ``workflows.run_text_workflow``.
        vision_runner: Injectable vision workflow runner; defaults to
            ``workflows.run_vision_workflow``.

    Returns:
        A tuple ``(WorkflowResult, Receipt, elapsed_seconds)`` where
        ``WorkflowResult`` holds display text and the raw provider message,
        ``Receipt`` summarizes token usage and cost, and ``elapsed_seconds``
        is wall-clock model latency.

    Raises:
        ValueError: When a vision workflow is selected but ``image_bytes`` is
            ``None``.
        Exception: Re-raised after emitting ``model.failed`` and optional
            ``validation.failed`` trace events for any provider or parsing
            error.

    Side effects:
        Emits multiple trace events via ``emit``; may invoke a paid LLM API
        call through the selected workflow runner.
    """
    workflow = workflows.WORKFLOWS[workflow_key]
    provider = model_settings["provider"]
    model_name = model_settings["model"]
    debug = advanced["debug_content"]
    debug_content = trace_debug_content(bundle, text, workflow_key) if debug else None

    emit(
        "request.accepted",
        run_id=run_id,
        metadata=base_meta,
        include_content=debug,
        content=debug_content,
    )
    emit(
        "prompt.selected",
        run_id=run_id,
        metadata={**base_meta, "prompt_id": bundle.prompt_id, "version": bundle.version},
        include_content=debug,
        content=debug_content,
    )

    trimmed = list(history or [])
    emit(
        "context.trimmed",
        run_id=run_id,
        metadata={
            **base_meta,
            "retained_turns": len(trimmed),
            "trimmed_turns": trimmed_count,
        },
        include_content=debug,
    )
    emit(
        "pipeline.built",
        run_id=run_id,
        metadata=base_meta,
        include_content=debug,
        content=debug_content,
    )

    invoke_kwargs = cache_invoke_kwargs(
        provider,
        model_name,
        advanced["cache_enabled"],
        bundle,
    )

    build = model_builder or build_model
    run_text = text_runner or workflows.run_text_workflow
    run_vision = vision_runner or workflows.run_vision_workflow
    model_obj = build(model_settings)

    emit("model.started", run_id=run_id, metadata=base_meta, include_content=debug)
    started = perf_counter()

    try:
        if workflow.vision or (image_bytes and workflow_key == "receipt_extractor"):
            if image_bytes is None:
                raise ValueError("Missing image bytes")
            result = run_vision(
                model_obj,
                bundle,
                provider=provider,
                model_name=model_name,
                image_bytes=image_bytes,
                mime_type=mime_type,
                instruction=text or "Extract all visible receipt fields.",
                **invoke_kwargs,
            )
        else:
            result = run_text(
                model_obj,
                workflow_key,
                bundle,
                text,
                history=trimmed,
                examples=examples,
                image_bytes=image_bytes,
                mime_type=mime_type,
                **invoke_kwargs,
            )
        elapsed = perf_counter() - started
        emit(
            "model.completed",
            run_id=run_id,
            metadata={**base_meta, "latency_seconds": round(elapsed, 3)},
            include_content=debug,
            content={"response": result.display} if debug else None,
        )
        if workflow.structured:
            emit(
                "validation.completed",
                run_id=run_id,
                metadata=base_meta,
                include_content=debug,
            )
    except Exception as exc:
        elapsed = perf_counter() - started
        emit(
            "model.failed",
            run_id=run_id,
            metadata={
                **base_meta,
                "error_type": type(exc).__name__,
                "latency_seconds": round(elapsed, 3),
            },
            include_content=debug,
        )
        if workflow.structured:
            emit(
                "validation.failed",
                run_id=run_id,
                metadata={**base_meta, "error_type": type(exc).__name__},
                include_content=debug,
            )
        raise

    delivery = "invoke" if image_bytes else "invoke"
    receipt = llm.make_receipt(
        provider,
        model_name,
        result.raw_message,
        elapsed_seconds=elapsed,
        prompt_id=bundle.prompt_id,
        prompt_version=bundle.version,
        retained_turns=len(trimmed),
        trimmed_turns=trimmed_count,
        task_mode=workflow_key,
        delivery_mode=delivery,
    )
    emit(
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
    emit(persist_stage, run_id=run_id, metadata=base_meta, include_content=debug)
    return result, receipt, elapsed
