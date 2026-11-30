"""Task modes, Pydantic contracts, and LangChain invoke paths.

Each ``Workflow`` maps a sidebar task mode to:
- a pinned ``prompt_id`` (see ``prompts.PINNED_VERSIONS``),
- a ``user.md`` template variable name,
- behavioral flags (history, structured JSON, vision).

Invoke helpers return ``WorkflowResult`` with both display text and the raw
provider message so ``llm.make_receipt`` can read usage metadata.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Any, Literal

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict

from prompt_control_panel import config, llm
from prompt_control_panel.prompts import PromptBundle, build_chat_prompt, build_history_prompt


@dataclass(frozen=True)
class Workflow:
    """Declarative task-mode configuration.

    Maps a sidebar task mode to prompt metadata and behavioral flags used by
    orchestration and invoke helpers.

    Attributes:
        key: Stable workflow identifier (e.g. ``"general_chat"``).
        label: Human-readable name shown in the UI.
        prompt_id: Folder name under ``prompts/`` for pinned bundle lookup.
        variable: ``user.md`` template placeholder name for user input.
        structured: When ``True``, invoke via ``with_structured_output``.
        vision: When ``True``, requires ``run_vision_workflow`` with an image.
        history: When ``True``, include conversation history in the prompt.

    Side effects:
        None — pure configuration record.
    """

    key: str
    label: str
    prompt_id: str
    variable: str
    structured: bool = False
    vision: bool = False
    history: bool = False


class SupportTicket(BaseModel):
    """Structured output schema for support triage (lesson 3.11).

    Pydantic model enforced via JSON schema when the support triage workflow
    calls ``with_structured_output``.

    Attributes:
        category: Ticket topic bucket.
        priority: Urgency level for routing.
        summary: One-line issue description for agents.
        next_action: Recommended follow-up step.

    Side effects:
        None — schema definition only.
    """

    model_config = ConfigDict(extra="forbid")

    category: Literal["billing", "technical", "account", "other"]
    priority: Literal["low", "medium", "high"]
    summary: str
    next_action: str


class ReceiptDetails(BaseModel):
    """Structured output schema for vision receipt extraction (lesson 3.13A).

    Pydantic model enforced via JSON schema when the receipt extractor
    workflow parses multimodal model output.

    Attributes:
        merchant: Store or vendor name visible on the receipt.
        receipt_id: Transaction or invoice identifier.
        purchase_date: Date string as printed on the receipt.
        total: Numeric total amount.
        currency: ISO-like currency code limited to supported literals.

    Side effects:
        None — schema definition only.
    """

    model_config = ConfigDict(extra="forbid")

    merchant: str
    receipt_id: str
    purchase_date: str
    total: float
    currency: Literal["INR", "USD", "EUR"]


@dataclass(frozen=True)
class WorkflowResult:
    """Normalized outcome of one workflow invocation.

    Attributes:
        display: Text shown in the chat UI (plain text or formatted JSON).
        raw_message: Original provider ``AIMessage`` (or structured-output
            wrapper) for token usage extraction.
        parsed: Validated Pydantic instance for structured workflows;
            ``None`` for plain text responses.

    Side effects:
        None — pure result container.
    """

    display: str
    raw_message: Any
    parsed: BaseModel | None = None


WORKFLOWS: dict[str, Workflow] = {
    "general_chat": Workflow(
        key="general_chat",
        label="General Chat",
        prompt_id="general_chat",
        variable="input",
        history=True,
    ),
    "expense_classifier": Workflow(
        key="expense_classifier",
        label="Few-Shot Classification",
        prompt_id="expense_classifier",
        variable="expense",
    ),
    "support_triage": Workflow(
        key="support_triage",
        label="Structured Support Triage",
        prompt_id="support_triage",
        variable="customer_message",
        structured=True,
    ),
    "receipt_extractor": Workflow(
        key="receipt_extractor",
        label="Vision Receipt Extraction",
        prompt_id="receipt_extractor",
        variable="instruction",
        structured=True,
        vision=True,
    ),
}

# Task modes that accept the universal image attach strip in the chat UI.
IMAGE_SUPPORTED_WORKFLOWS = frozenset({"general_chat", "receipt_extractor"})


def build_vision_message(image_bytes: bytes, mime_type: str, text: str) -> HumanMessage:
    """Build one multimodal human turn with a Base64 data-URL image block.

    Args:
        image_bytes: Raw image file contents.
        mime_type: MIME type for the data URL (e.g. ``"image/png"``).
        text: Accompanying user instruction or caption text.

    Returns:
        A LangChain ``HumanMessage`` with interleaved text and ``image_url``
        content blocks suitable for vision-capable chat models.

    Side effects:
        None — in-memory message construction only.
    """
    encoded = base64.b64encode(image_bytes).decode("ascii")
    return HumanMessage(content=[
        {"type": "text", "text": text},
        {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{encoded}"}},
    ])


def _workflow_values(
    workflow: Workflow,
    text: str,
    history: tuple[BaseMessage, ...] | list[BaseMessage],
) -> dict[str, Any]:
    """Map workflow input + optional history into prompt template variables."""
    values: dict[str, Any] = {workflow.variable: text}
    if workflow.history:
        values["history"] = list(history)
    return values


def run_multimodal_chat(
    model,
    bundle: PromptBundle,
    text: str,
    *,
    history: tuple[BaseMessage, ...] | list[BaseMessage] = (),
    image_bytes: bytes,
    mime_type: str = "image/png",
    **invoke_kwargs,
) -> WorkflowResult:
    """General chat with an attached image (multimodal ``HumanMessage``).

    Builds history from ``build_history_prompt``, appends a vision human
    message for the current turn, and invokes the model once.

    Args:
        model: LangChain chat model instance.
        bundle: Loaded general-chat prompt bundle.
        text: User message text; defaults to a describe-image prompt when blank.
        history: Prior conversation turns as LangChain messages.
        image_bytes: Required image payload for the current turn.
        mime_type: MIME type for ``image_bytes`` (default ``"image/png"``).
        **invoke_kwargs: Forwarded to ``model.invoke`` (e.g. cache kwargs).

    Returns:
        A ``WorkflowResult`` with plain-text ``display`` and ``parsed=None``.

    Side effects:
        Invokes the provider LLM API via ``model.invoke``.
    """
    history_prompt = build_history_prompt(bundle)
    messages = history_prompt.invoke({"history": list(history)}).to_messages()
    user_text = text.strip() or "Describe the attached image."
    messages.append(build_vision_message(image_bytes, mime_type, user_text))
    message = model.invoke(messages, **invoke_kwargs)
    return WorkflowResult(
        display=llm.message_text(message),
        raw_message=message,
        parsed=None,
    )


def run_text_workflow(
    model,
    workflow_key: str,
    bundle: PromptBundle,
    text: str,
    *,
    history: tuple[BaseMessage, ...] | list[BaseMessage] = (),
    examples: tuple[tuple[str, str], ...] = (),
    image_bytes: bytes | None = None,
    mime_type: str = "image/png",
    **invoke_kwargs,
) -> WorkflowResult:
    """Run a text workflow and return display text plus the raw provider message.

    Dispatches to structured output, multimodal general chat, or plain LCEL
    ``prompt | model`` depending on workflow flags and whether an image is
    attached.

    Args:
        model: LangChain chat model instance.
        workflow_key: Task mode key into ``WORKFLOWS``.
        bundle: Loaded prompt bundle for the workflow's ``prompt_id``.
        text: User input bound to the workflow template variable.
        history: Prior turns when ``workflow.history`` is ``True``.
        examples: Few-shot pairs (used only for expense classifier).
        image_bytes: Optional image for multimodal general chat.
        mime_type: MIME type for ``image_bytes`` (default ``"image/png"``).
        **invoke_kwargs: Forwarded to model invoke (e.g. cache kwargs).

    Returns:
        A ``WorkflowResult`` with UI ``display`` text, ``raw_message``, and
        optional ``parsed`` Pydantic model for structured workflows.

    Raises:
        ValueError: If ``workflow_key`` is a vision-only workflow, structured
            output parsing fails, or an incompatible combination is requested.

    Side effects:
        Invokes the provider LLM API via LangChain chains or structured output.
    """
    workflow = WORKFLOWS[workflow_key]
    if workflow.vision:
        raise ValueError(f"Workflow {workflow_key!r} requires run_vision_workflow()")

    if image_bytes and workflow.history:
        return run_multimodal_chat(
            model,
            bundle,
            text,
            history=history,
            image_bytes=image_bytes,
            mime_type=mime_type,
            **invoke_kwargs,
        )

    prompt = build_chat_prompt(
        bundle,
        examples=examples if workflow.key == "expense_classifier" else (),
        include_history=workflow.history,
    )
    values = _workflow_values(workflow, text, history)

    if workflow.structured:
        structured_model = model.with_structured_output(
            SupportTicket,
            method="json_schema",
            strict=True,
            include_raw=True,
        )
        result = (prompt | structured_model).invoke(values, **invoke_kwargs)
        if result["parsing_error"] is not None:
            raise ValueError(
                f"Structured output validation failed: {result['parsing_error']}"
            )
        return WorkflowResult(
            display=result["parsed"].model_dump_json(indent=2),
            raw_message=result["raw"],
            parsed=result["parsed"],
        )

    message = (prompt | model).invoke(values, **invoke_kwargs)
    return WorkflowResult(
        display=llm.message_text(message),
        raw_message=message,
        parsed=None,
    )


def run_vision_workflow(
    model,
    bundle: PromptBundle,
    *,
    provider: str,
    model_name: str,
    image_bytes: bytes,
    mime_type: str,
    instruction: str,
    **invoke_kwargs,
) -> WorkflowResult:
    """Extract receipt fields from an image via structured vision output.

    Sends the system prompt plus a multimodal human message to a structured
    output wrapper targeting ``ReceiptDetails``.

    Args:
        model: LangChain chat model instance.
        bundle: Loaded receipt-extractor prompt bundle.
        provider: Provider id for vision capability lookup.
        model_name: Model name for vision capability lookup.
        image_bytes: Raw receipt image contents.
        mime_type: MIME type for the image data URL.
        instruction: User instruction text accompanying the image.
        **invoke_kwargs: Forwarded to ``structured_model.invoke``.

    Returns:
        A ``WorkflowResult`` with JSON ``display``, ``raw_message``, and
        ``parsed`` set to a ``ReceiptDetails`` instance.

    Raises:
        ValueError: If the model lacks vision support or structured parsing
            fails.

    Side effects:
        Invokes the provider LLM vision API via structured output.
    """
    if not config.supports(provider, model_name, "vision"):
        raise ValueError(
            f"Model {provider}/{model_name} does not support vision"
        )

    structured_model = model.with_structured_output(
        ReceiptDetails,
        method="json_schema",
        strict=True,
        include_raw=True,
    )
    messages = [
        SystemMessage(content=bundle.system),
        build_vision_message(image_bytes, mime_type, instruction),
    ]
    result = structured_model.invoke(messages, **invoke_kwargs)
    if result["parsing_error"] is not None:
        raise ValueError(
            f"Structured output validation failed: {result['parsing_error']}"
        )
    return WorkflowResult(
        display=result["parsed"].model_dump_json(indent=2),
        raw_message=result["raw"],
        parsed=result["parsed"],
    )


def compare_versions(
    model,
    workflow_key: str,
    left: PromptBundle,
    right: PromptBundle,
    text: str,
    *,
    history: tuple[BaseMessage, ...] | list[BaseMessage] = (),
    examples: tuple[tuple[str, str], ...] = (),
    **invoke_kwargs,
) -> dict[str, WorkflowResult]:
    """Run the same input against two prompt versions (future A/B UI hook).

    Args:
        model: LangChain chat model instance.
        workflow_key: Task mode key into ``WORKFLOWS`` (must not be vision-only).
        left: First prompt bundle (typically older version).
        right: Second prompt bundle (typically candidate version).
        text: Shared user input for both invocations.
        history: Optional conversation history forwarded to both runs.
        examples: Optional few-shot pairs forwarded to both runs.
        **invoke_kwargs: Shared invoke kwargs (e.g. cache settings).

    Returns:
        A dict mapping each bundle's ``version`` string to its
        ``WorkflowResult``.

    Raises:
        ValueError: Propagated from ``run_text_workflow`` on validation or
            parsing failures in either side.

    Side effects:
        Invokes the provider LLM API twice (one call per bundle).
    """
    shared = {
        "history": history,
        "examples": examples,
        **invoke_kwargs,
    }
    return {
        left.version: run_text_workflow(model, workflow_key, left, text, **shared),
        right.version: run_text_workflow(model, workflow_key, right, text, **shared),
    }
