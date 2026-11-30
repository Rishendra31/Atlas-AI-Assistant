"""Provider / model registry and capability flags for the control panel.

Prices are USD per 1,000,000 tokens (Aug 2026 snapshot — verify before recording).

Registry fields (per model)
---------------------------
in, out       : input/output price per 1M tokens
cached_in     : optional cached-input rate (OpenAI prompt cache)
reasoning     : accepts ``reasoning_effort`` dial
temperature   : accepts temperature (False for Claude Opus 5 / Sonnet 5)
vision        : image attachments and receipt extraction
structured    : Pydantic / JSON-schema structured output
cache         : server-side prompt caching
free          : Groq free tier ($0 receipts)
label         : display name for the UI

Adding a model: append a row under the provider dict. Adding a provider: add a
top-level key, ``pip install langchain-<provider>``, set ``API_KEY_ENV``, and
ensure ``llm.model_kwargs`` rules still apply.
"""

# provider -> { model_id -> {in, out, reasoning, temperature, vision, structured, cache, [free], label} }
MODELS = {
    "openai": {
        "gpt-5.6-luna": {
            "in": 0.20,
            "cached_in": 0.10,
            "out": 1.20,
            "reasoning": True,
            "temperature": True,
            "vision": True,
            "structured": True,
            "cache": True,
            "label": "GPT-5.6 Luna (cheap)",
        },
        "gpt-5.6-terra": {
            "in": 2.00,
            "out": 12.00,
            "reasoning": True,
            "temperature": True,
            "vision": False,
            "structured": False,
            "cache": False,
            "label": "GPT-5.6 Terra (balanced)",
        },
        "gpt-5.6-sol": {
            "in": 5.00,
            "out": 30.00,
            "reasoning": True,
            "temperature": True,
            "vision": False,
            "structured": False,
            "cache": False,
            "label": "GPT-5.6 Sol (frontier)",
        },
    },
    "anthropic": {
        "claude-haiku-4-5-20251001": {
            "in": 1.00,
            "out": 5.00,
            "reasoning": False,
            "temperature": True,
            "vision": True,
            "structured": False,
            "cache": False,
            "label": "Claude Haiku 4.5 (cheap)",
        },
        "claude-sonnet-5": {
            "in": 3.00,
            "out": 15.00,
            "reasoning": True,
            "temperature": False,
            "vision": True,
            "structured": True,
            "cache": False,
            "label": "Claude Sonnet 5 (balanced)",
        },
        "claude-opus-5": {
            "in": 5.00,
            "out": 25.00,
            "reasoning": True,
            "temperature": False,
            "vision": True,
            "structured": True,
            "cache": False,
            "label": "Claude Opus 5 (frontier)",
        },
    },
    "groq": {
        "qwen/qwen3.8-27b": {
            "in": 0.0,
            "out": 0.0,
            "reasoning": False,
            "temperature": True,
            "vision": False,
            "structured": False,
            "cache": False,
            "free": True,
            "label": "Qwen 3.8 27B (free)",
        },
        "openai/gpt-oss-20b": {
            "in": 0.0,
            "out": 0.0,
            "reasoning": False,
            "temperature": True,
            "vision": False,
            "structured": False,
            "cache": False,
            "free": True,
            "label": "gpt-oss 20B (free, fast)",
        },
        "openai/gpt-oss-120b": {
            "in": 0.0,
            "out": 0.0,
            "reasoning": False,
            "temperature": True,
            "vision": False,
            "structured": False,
            "cache": False,
            "free": True,
            "label": "gpt-oss 120B (free)",
        },
    },
}

CAPABILITIES = {"reasoning", "temperature", "vision", "structured", "cache"}

# The env var each provider needs (used by the app to warn about missing keys).
API_KEY_ENV = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "groq": "GROQ_API_KEY",
}

DEFAULT_PROVIDER = "openai"


def providers() -> list[str]:
    """Return all provider keys for the sidebar Provider dropdown.

    Returns:
        Provider names in registry declaration order, e.g.
        ``["openai", "anthropic", "groq"]``.
    """
    return list(MODELS.keys())


def models(provider: str) -> list[str]:
    """Return model ids registered under one provider.

    Args:
        provider: Registry key, e.g. ``"openai"``.

    Returns:
        Model id strings in declaration order (first entry is the default).

    Raises:
        KeyError: Unknown provider.
    """
    return list(MODELS[provider].keys())


def default_model(provider: str) -> str:
    """Return the first model listed for a provider.

    Args:
        provider: Registry key.

    Returns:
        Default model id string for that provider.
    """
    return models(provider)[0]


def info(provider: str, model: str) -> dict:
    """Return the full registry entry for one model.

    Args:
        provider: Registry key.
        model: Model id within that provider.

    Returns:
        Dict with pricing (``in``, ``out``, optional ``cached_in``) and
        capability booleans (``reasoning``, ``temperature``, ``vision``, etc.).

    Raises:
        KeyError: Unknown provider or model.
    """
    return MODELS[provider][model]


def label(provider: str, model: str) -> str:
    """Return the human-friendly display name for a model.

    Args:
        provider: Registry key.
        model: Model id.

    Returns:
        ``label`` field from the registry, or the raw ``model`` id if unset.
    """
    return MODELS[provider][model].get("label", model)


def supports(provider: str, model: str, capability: str) -> bool:
    """Check whether a model supports a named capability flag.

    Args:
        provider: Registry key.
        model: Model id.
        capability: One of ``CAPABILITIES``: ``reasoning``, ``temperature``,
            ``vision``, ``structured``, ``cache``.

    Returns:
        ``True`` when the registry marks the capability enabled for this model.

    Raises:
        ValueError: Unknown capability name (typo guard).
        KeyError: Unknown provider or model.
    """
    if capability not in CAPABILITIES:
        raise ValueError(f"Unknown capability: {capability}")
    return bool(MODELS[provider][model].get(capability, False))


def is_reasoning(provider: str, model: str) -> bool:
    """Return whether the sidebar Reasoning effort dial applies.

    Args:
        provider: Registry key.
        model: Model id.

    Returns:
        ``True`` when ``reasoning_effort`` may be passed to ``llm.build_model``.
    """
    return supports(provider, model, "reasoning")


def is_free(provider: str, model: str) -> bool:
    """Return whether this model is on a zero-cost tier.

    Args:
        provider: Registry key.
        model: Model id.

    Returns:
        ``True`` for Groq free models — receipts show ``$0.00``.
    """
    return bool(MODELS[provider][model].get("free"))
