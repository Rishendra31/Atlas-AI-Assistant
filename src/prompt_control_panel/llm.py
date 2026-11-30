"""LangChain model construction and usage accounting.

Responsibilities
----------------
1. ``model_kwargs`` / ``build_model`` — translate sidebar settings into a
   provider-safe LangChain chat model (omit unsupported dials such as
   temperature on Claude Opus 5 / Sonnet 5).
2. Message parsing — extract visible text and provider-exposed reasoning
   from heterogeneous ``AIMessage`` shapes.
3. ``Receipt`` — immutable per-call cost/latency/context summary for the UI.

This module is provider-agnostic: capability rules live in ``config.py``.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from langchain.chat_models import init_chat_model

from prompt_control_panel import config


def model_kwargs(
    provider: str,
    model: str,
    *,
    temperature: float = 0.7,
    max_tokens: int = 512,
    timeout: int = 30,
    max_retries: int = 2,
    reasoning_effort: str | None = None,
) -> dict[str, Any]:
    """Build provider-safe keyword arguments for ``init_chat_model``.

    Translates sidebar model settings into a kwargs dict that omits parameters
    the target model does not support. Capability rules are declared in
    ``config`` and enforced here so stray kwargs never reach provider APIs
    (e.g. Anthropic Opus 5 / Sonnet 5 reject unsupported ``temperature`` via
    ``extra_body`` with HTTP 400).

    Args:
        provider: Provider slug (e.g. ``"openai"``, ``"anthropic"``) used to
            look up capability flags in the registry.
        model: Model identifier within the provider (e.g. ``"gpt-4o"``).
        temperature: Sampling temperature in ``[0.0, 2.0]``. Included only
            when the registry marks the model as supporting temperature and
            no reasoning effort is active.
        max_tokens: Upper bound on generated tokens for a single completion.
        timeout: HTTP request timeout in seconds passed to the LangChain client.
        max_retries: Number of automatic retries on transient provider errors.
        reasoning_effort: Optional reasoning-intensity dial (e.g. ``"low"``,
            ``"medium"``, ``"high"``). When set and the model supports
            reasoning, this wins over ``temperature`` and temperature is omitted.

    Returns:
        A dict suitable for ``**`` unpacking into ``init_chat_model``. Always
        includes ``max_tokens``, ``timeout``, and ``max_retries``. Conditionally
        includes ``reasoning_effort``, ``temperature``, and ``stream_usage``
        (OpenAI only).

    Notes:
        - Reasoning effort takes precedence over temperature when both could
          apply; temperature is never sent to models that lack support.
        - OpenAI models always receive ``stream_usage=True`` so streaming calls
          still populate token counts for receipt generation.
    """
    kwargs: dict[str, Any] = {
        "max_tokens": max_tokens,
        "timeout": timeout,
        "max_retries": max_retries,
    }

    if reasoning_effort and config.is_reasoning(provider, model):
        kwargs["reasoning_effort"] = reasoning_effort
    elif config.supports(provider, model, "temperature"):
        kwargs["temperature"] = temperature

    if provider == "openai":
        kwargs["stream_usage"] = True

    return kwargs


def build_model(
    provider: str,
    model: str,
    *,
    temperature: float = 0.7,
    max_tokens: int = 512,
    timeout: int = 30,
    max_retries: int = 2,
    reasoning_effort: str | None = None,
):
    """Instantiate a LangChain chat model from sidebar settings.

    Combines ``model_kwargs`` with ``init_chat_model`` to produce a ready-to-
    invoke chat model bound to the requested provider and model id.

    Args:
        provider: Provider slug passed through to ``init_chat_model`` as
            ``"{provider}:{model}"``.
        model: Model identifier within the provider.
        temperature: Sampling temperature; forwarded to ``model_kwargs``.
        max_tokens: Maximum generated tokens; forwarded to ``model_kwargs``.
        timeout: Request timeout in seconds; forwarded to ``model_kwargs``.
        max_retries: Retry count for transient failures; forwarded to
            ``model_kwargs``.
        reasoning_effort: Optional reasoning dial; forwarded to
            ``model_kwargs``.

    Returns:
        A LangChain ``BaseChatModel`` instance configured for the given
        provider and model. The concrete type depends on the provider
        (OpenAI, Anthropic, Groq, etc.).

    Raises:
        ValueError: Propagated from ``init_chat_model`` when the
            ``"{provider}:{model}"`` string is unknown or misconfigured.
        ImportError: Propagated when the provider's LangChain integration
            package is not installed.

    Notes:
        Does not perform network I/O; model construction is lazy until the
        first ``invoke`` or ``stream`` call.
    """
    kwargs = model_kwargs(
        provider,
        model,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
        max_retries=max_retries,
        reasoning_effort=reasoning_effort,
    )
    return init_chat_model(f"{provider}:{model}", **kwargs)


def message_text(message) -> str:
    """Extract user-visible answer text from an AIMessage or stream chunk.

    Normalizes heterogeneous ``content`` shapes returned by different
    providers into a single plain string suitable for UI display.

    Args:
        message: A LangChain ``AIMessage``, ``AIMessageChunk``, or any object
            with a ``content`` attribute. May hold a plain string or a list of
            content blocks (Anthropic thinking models use typed blocks).

    Returns:
        Concatenated visible text. For block-list content, only blocks with
        ``type == "text"`` contribute; reasoning/thinking blocks are excluded.
        Returns ``""`` when ``content`` is empty or unparseable.

    Notes:
        On unexpected block shapes or missing ``content_blocks``, falls back
        to ``str(content)`` rather than raising, so the UI never breaks on
        provider schema drift.
    """
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    try:
        return "".join(b.get("text", "") for b in message.content_blocks if b.get("type") == "text")
    except Exception:
        return str(content)


def message_reasoning(message) -> str:
    """Extract provider-exposed reasoning or thinking text from a message.

    Some models (OpenAI o-series, Anthropic extended thinking) return internal
    reasoning in separate content blocks rather than in the main answer text.

    Args:
        message: A LangChain ``AIMessage`` or chunk expected to expose
            ``content_blocks`` as a list of typed dicts.

    Returns:
        Concatenated reasoning text from all blocks with
        ``type == "reasoning"``. Returns ``""`` when reasoning is hidden,
        unsupported, or the message shape is unrecognized.

    Notes:
        Swallows parsing errors and returns ``""`` so callers can always
        treat the result as display-safe optional metadata.
    """
    try:
        return "".join(
            b.get("reasoning", "") for b in message.content_blocks if b.get("type") == "reasoning"
        )
    except Exception:
        return ""


def _optional_int(value) -> int | None:
    if value is None:
        return None
    return int(value)


def _optional_detail(details: dict | None, key: str) -> int | None:
    if not details or key not in details:
        return None
    return _optional_int(details.get(key))


def token_counts(message) -> tuple[int | None, int | None, int | None]:
    """Parse input, output, and reasoning token counts from a response.

    Reads ``usage_metadata`` on the message and checks provider-specific
    locations for reasoning/thinking token breakdowns.

    Args:
        message: A LangChain ``AIMessage`` (or ``None``) that may carry
            ``usage_metadata`` and ``response_metadata`` after a completed
            call. Streaming final chunks may also carry usage when
            ``stream_usage`` is enabled.

    Returns:
        A 3-tuple ``(input_tokens, output_tokens, reasoning_tokens)``. Each
        element is a non-negative ``int`` when reported by the provider, or
        ``None`` when usage metadata is absent or the field is missing.
        Reasoning tokens aggregate OpenAI ``output_token_details.reasoning``
        and Anthropic ``thinking_tokens`` when present.

    Notes:
        Returns ``(None, None, None)`` for ``None`` messages or messages
        without ``usage_metadata``, allowing callers to distinguish "no data"
        from zero usage.
    """
    if message is None:
        return None, None, None

    usage = getattr(message, "usage_metadata", None)
    if not usage:
        return None, None, None

    inp = _optional_int(usage.get("input_tokens"))
    out = _optional_int(usage.get("output_tokens"))

    details = usage.get("output_token_details") or {}
    rsn = _optional_detail(details, "reasoning")
    if rsn is None:
        meta_usage = (getattr(message, "response_metadata", None) or {}).get("usage", {})
        rsn = _optional_detail(meta_usage.get("output_tokens_details"), "thinking_tokens")
    return inp, out, rsn


def cache_token_counts(message) -> tuple[int | None, int | None]:
    """Parse prompt-cache read and creation token counts from a response.

    OpenAI and Anthropic may report how many input tokens were served from
    cache versus newly written to cache, enabling accurate cost estimation.

    Args:
        message: A LangChain ``AIMessage`` (or ``None``) with optional
            ``usage_metadata.input_token_details``.

    Returns:
        A 2-tuple ``(cache_read_tokens, cache_creation_tokens)``. Each value
        is a non-negative ``int`` when the provider reports it, or ``None``
        when usage metadata or the specific detail key is absent.

    Notes:
        Returns ``(None, None)`` when the message is ``None`` or lacks
        ``usage_metadata``; this is distinct from zero cached tokens.
    """
    if message is None:
        return None, None
    usage = getattr(message, "usage_metadata", None)
    if not usage:
        return None, None
    details = usage.get("input_token_details")
    return (
        _optional_detail(details, "cache_read"),
        _optional_detail(details, "cache_creation"),
    )


def estimate_cost(
    provider: str,
    model: str,
    *,
    input_tokens: int | None,
    output_tokens: int | None,
    cached_input_tokens: int | None,
) -> float | None:
    """Estimate USD cost for a single LLM call from registry pricing.

    Applies per-million-token rates from ``config.info`` and treats cached
    input reads at the ``cached_in`` rate when declared, otherwise at the
    standard input rate.

    Args:
        provider: Provider slug used to look up pricing in the registry.
        model: Model identifier within the provider.
        input_tokens: Total input/prompt tokens for the call, or ``None`` if
            usage was not reported.
        output_tokens: Total output/completion tokens, or ``None`` if
            unreported.
        cached_input_tokens: Tokens served from prompt cache (subset of input),
            or ``None`` when cache breakdown is unavailable. Treated as ``0``
            for arithmetic when input/output counts are present.

    Returns:
        Estimated cost in US dollars as a ``float``, ``0.0`` for registry
        free-tier models (e.g. Groq), or ``None`` when ``input_tokens`` or
        ``output_tokens`` is ``None`` (cost cannot be computed).

    Notes:
        Uncached input is computed as ``max(input_tokens - cached, 0)``.
        When ``cached_input_tokens`` is ``None``, all input bills at the
        standard ``in`` rate even if some tokens may have been cached.
    """
    if input_tokens is None or output_tokens is None:
        return None
    if config.is_free(provider, model):
        return 0.0

    price = config.info(provider, model)
    cached = cached_input_tokens or 0
    uncached = max(input_tokens - cached, 0)
    cached_rate = price.get("cached_in", price["in"]) if cached_input_tokens is not None else price["in"]
    return (
        uncached * price["in"]
        + cached * cached_rate
        + output_tokens * price["out"]
    ) / 1_000_000


@dataclass(frozen=True)
class Receipt:
    """Immutable per-call usage summary for the **Under the hood** UI panel.

    Captures model identity, prompt versioning, token breakdowns, estimated
    cost, latency, and context-window trimming stats for one provider
    invocation. Instances are frozen and hashable.

    Attributes:
        provider: Provider slug for the model that served the call.
        model: Model identifier within the provider.
        prompt_id: Registry id of the prompt template used (may be empty).
        prompt_version: Version string of the prompt template (may be empty).
        input_tokens: Prompt/input token count, or ``None`` if unreported.
        output_tokens: Completion/output token count, or ``None`` if unreported.
        reasoning_tokens: Reasoning/thinking token count, or ``None`` if
            unreported or not applicable.
        cached_input_tokens: Tokens read from prompt cache, or ``None``.
        cache_write_tokens: Tokens written to prompt cache, or ``None``.
        estimated_cost: Estimated USD cost, or ``None`` when token counts
            were insufficient to compute cost.
        elapsed_seconds: Wall-clock duration of the call in seconds.
        retained_turns: Conversation turns included in the context sent to
            the model on this call.
        trimmed_turns: Older turns dropped by context trimming before the call.
        task_mode: Active task/mode label from the control panel (may be empty).
        delivery_mode: How the response was delivered (e.g. ``"invoke"``,
            ``"stream"``).

    Notes:
        ``retained_turns`` and ``trimmed_turns`` describe the history slice
        sent to the model; the visible chat UI may show a longer history.
    """

    provider: str
    model: str
    prompt_id: str
    prompt_version: str
    input_tokens: int | None
    output_tokens: int | None
    reasoning_tokens: int | None
    cached_input_tokens: int | None
    cache_write_tokens: int | None
    estimated_cost: float | None
    elapsed_seconds: float
    retained_turns: int
    trimmed_turns: int
    task_mode: str = ""
    delivery_mode: str = "invoke"

    def as_dict(self) -> dict[str, Any]:
        """Serialize the receipt to a plain dict for session persistence.

        Converts all dataclass fields to JSON-serializable primitives so the
        receipt can be stored on assistant turn metadata in Streamlit session
        state.

        Returns:
            A ``dict[str, Any]`` mapping field names to their values. Keys match
            ``Receipt`` attribute names; ``None`` values are preserved for
            missing usage fields.
        """
        return asdict(self)

    def as_lines(self) -> list[str]:
        """Format the receipt as fixed-width lines for ``st.code`` display.

        Produces a human-readable, column-aligned summary suitable for the
        **Under the hood** panel. Missing numeric fields render as
        ``"unavailable"``; missing cost renders as ``"unavailable"`` rather
        than a dollar amount.

        Returns:
            A list of formatted strings, one per metric row (model, task mode,
            delivery, prompt, token counts, cost, latency, context turns).
            Token counts use thousands separators when available.
        """
        def shown(value: int | None) -> str:
            return "unavailable" if value is None else f"{value:,}"

        cost = "unavailable" if self.estimated_cost is None else f"${self.estimated_cost:.6f}"
        task_mode = self.task_mode or "unavailable"
        return [
            f"model             : {self.provider}/{self.model}",
            f"task mode         : {task_mode}",
            f"delivery          : {self.delivery_mode}",
            f"prompt            : {self.prompt_id} {self.prompt_version}",
            f"input tokens      : {shown(self.input_tokens)}",
            f"cached input      : {shown(self.cached_input_tokens)}",
            f"cache write       : {shown(self.cache_write_tokens)}",
            f"output tokens     : {shown(self.output_tokens)}",
            f"reasoning tokens  : {shown(self.reasoning_tokens)}",
            f"estimated cost    : {cost}",
            f"latency           : {self.elapsed_seconds:.2f}s",
            f"context turns      : {self.retained_turns} kept / {self.trimmed_turns} trimmed",
        ]


def make_receipt(
    provider: str,
    model: str,
    message,
    *,
    elapsed_seconds: float = 0.0,
    prompt_id: str = "",
    prompt_version: str = "",
    retained_turns: int = 0,
    trimmed_turns: int = 0,
    task_mode: str = "",
    delivery_mode: str = "invoke",
) -> Receipt:
    """Build a ``Receipt`` from one provider response and call metadata.

    Parses token usage and cache breakdown from ``message``, estimates cost
    via ``estimate_cost``, and attaches control-panel context (prompt id,
    trimming stats, timing) into a frozen ``Receipt``.

    Args:
        provider: Provider slug that served the call.
        model: Model identifier within the provider.
        message: The LangChain ``AIMessage`` (or final stream chunk) returned
            by the provider; used to extract ``usage_metadata``. May be
            ``None``-like for failed calls with no response body.
        elapsed_seconds: Measured wall-clock latency for the invocation.
        prompt_id: Active prompt template id from the control panel.
        prompt_version: Active prompt template version string.
        retained_turns: Number of conversation turns sent in the request
            after context trimming.
        trimmed_turns: Number of conversation turns dropped before the request.
        task_mode: Label for the active task/mode in the UI.
        delivery_mode: How the model was called (default ``"invoke"``).

    Returns:
        A frozen ``Receipt`` instance. Token and cost fields may be ``None``
        when the message lacks usage metadata; other fields reflect the
        supplied call metadata.

    Notes:
        Side effect: reads ``message.usage_metadata`` and
        ``message.response_metadata`` only; does not mutate the message or
        perform I/O.
    """
    inp, out, rsn = token_counts(message)
    cached_in, cache_write = cache_token_counts(message)
    cost = estimate_cost(
        provider,
        model,
        input_tokens=inp,
        output_tokens=out,
        cached_input_tokens=cached_in,
    )
    return Receipt(
        provider=provider,
        model=model,
        prompt_id=prompt_id,
        prompt_version=prompt_version,
        input_tokens=inp,
        output_tokens=out,
        reasoning_tokens=rsn,
        cached_input_tokens=cached_in,
        cache_write_tokens=cache_write,
        estimated_cost=cost,
        elapsed_seconds=elapsed_seconds,
        retained_turns=retained_turns,
        trimmed_turns=trimmed_turns,
        task_mode=task_mode,
        delivery_mode=delivery_mode,
    )


def sum_receipts(receipts: list[Receipt]) -> tuple[float, int]:
    """Aggregate estimated costs across multiple receipts.

    Sums known per-call costs while tracking how many calls lacked enough
    usage data to produce an estimate.

    Args:
        receipts: List of ``Receipt`` instances, typically one per LLM call
            in a session or comparison run. Empty lists are valid.

    Returns:
        A 2-tuple ``(total_usd, unknown_call_count)`` where ``total_usd`` is
        the sum of all non-``None`` ``estimated_cost`` values (``0.0`` when
        none are known), and ``unknown_call_count`` is the number of receipts
        whose ``estimated_cost`` is ``None``.

    Notes:
        Receipts with ``estimated_cost == 0.0`` (free-tier models) contribute
        zero to the total and are not counted as unknown.
    """
    total = 0.0
    unknown = 0
    for receipt in receipts:
        if receipt.estimated_cost is None:
            unknown += 1
        else:
            total += receipt.estimated_cost
    return total, unknown


def cache_invoke_kwargs(
    provider: str,
    model: str,
    enabled: bool,
    cache_key: str,
) -> dict[str, Any]:
    """Build OpenAI explicit prompt-cache kwargs for ``invoke`` calls.

    When caching is enabled and the model registry marks the model as cache-
    capable, returns kwargs that pin the prompt to a stable cache key.

    Args:
        provider: Provider slug; only OpenAI models with cache support yield
            non-empty kwargs.
        model: Model identifier checked against the ``"cache"`` capability
            flag in ``config``.
        enabled: User toggle from the control panel; when ``False``, returns
            an empty dict regardless of model support.
        cache_key: Stable string identifying the prompt/system prefix to
            cache (e.g. derived from prompt id and version).

    Returns:
        Either an empty ``dict`` (caching off or unsupported) or a dict with
        ``prompt_cache_key`` and ``prompt_cache_options`` suitable for
        ``**`` unpacking into ``model.invoke``.

    Notes:
        No side effects; does not touch the provider cache—only supplies
        request parameters. Anthropic and other providers use different
        caching mechanisms and always receive ``{}`` here.
    """
    if not enabled or not config.supports(provider, model, "cache"):
        return {}
    return {
        "prompt_cache_key": cache_key,
        "prompt_cache_options": {"mode": "explicit"},
    }
