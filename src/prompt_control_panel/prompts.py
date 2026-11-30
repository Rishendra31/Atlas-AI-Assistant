"""Externalized prompt bundles and LangChain template construction.

On-disk layout (under ``prompts/``)::

    {prompt_id}/{version}/
        manifest.json   # id, version, label, description
        system.md       # five-part system prompt skeleton
        user.md         # template with ``{variable}`` placeholders

Production apps pin an approved version at deploy time — see ``PINNED_VERSIONS``.
Runtime never auto-selects "latest".
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from prompt_control_panel.paths import PROMPTS_ROOT

_VERSION_PATTERN = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")

# Approved versions for each task family (explicit, not "latest").
PINNED_VERSIONS = {
    "general_chat": "v1.1.0",
    "expense_classifier": "v1.0.0",
    "support_triage": "v1.1.0",
    "receipt_extractor": "v1.0.0",
}


@dataclass(frozen=True)
class PromptBundle:
    """One loaded prompt version ready for template construction.

    Immutable snapshot of a single on-disk prompt bundle (``manifest.json``,
    ``system.md``, and ``user.md``) after validation.

    Attributes:
        prompt_id: Task-family identifier matching the ``prompts/`` folder name.
        version: Semver folder name (e.g. ``"v1.1.0"``).
        label: Human-readable title from the manifest (falls back to ``prompt_id``).
        description: Short manifest description for UI or tooling.
        system: Full system prompt text from ``system.md``.
        user_template: Raw ``user.md`` string with ``{variable}`` placeholders.

    Side effects:
        None — pure data container.
    """

    prompt_id: str
    version: str
    label: str
    description: str
    system: str
    user_template: str

    @property
    def cache_key(self) -> str:
        """Stable id for server-side prompt cache routing.

        Returns:
            A string of the form ``"{prompt_id}:{version}"`` used by
            ``llm.cache_invoke_kwargs`` to scope provider prompt caching.

        Side effects:
            None — read-only property.
        """
        return f"{self.prompt_id}:{self.version}"

    def render(self, **values: str) -> str:
        """Format ``user.md`` with workflow input variables.

        Args:
            **values: Mapping of template placeholder names to string values.
                Keys must cover every ``{name}`` reference in ``user_template``.

        Returns:
            The ``user_template`` string after Python ``str.format`` substitution.

        Raises:
            ValueError: If a required template variable is missing from
                ``values``; message includes the missing key, ``prompt_id``,
                and ``version``.

        Side effects:
            None — pure formatting.
        """
        try:
            return self.user_template.format(**values)
        except KeyError as exc:
            raise ValueError(
                f"Missing template variable {exc.args[0]!r} "
                f"for {self.prompt_id} {self.version}"
            ) from exc


def _parse_version(name: str) -> tuple[int, int, int]:
    """Parse a ``vMAJOR.MINOR.PATCH`` folder name into sortable integers."""
    match = _VERSION_PATTERN.match(name)
    if match is None:
        raise ValueError(f"Malformed version folder: {name!r}")
    return tuple(int(part) for part in match.groups())


def list_prompt_versions(prompt_id: str, *, root: Path | None = None) -> list[str]:
    """Return semver-sorted version folder names for one prompt family.

    Args:
        prompt_id: Task-family folder name under ``prompts/`` (e.g.
            ``"general_chat"``).
        root: Optional override for the prompts root directory. Defaults to
            ``PROMPTS_ROOT``.

    Returns:
        Version folder names (e.g. ``["v1.0.0", "v1.1.0"]``) sorted ascending
        by ``(major, minor, patch)``.

    Raises:
        FileNotFoundError: If ``{root}/{prompt_id}`` does not exist.
        ValueError: If any child folder name is not ``vMAJOR.MINOR.PATCH``.

    Side effects:
        None — read-only directory listing.
    """
    base = (root or PROMPTS_ROOT) / prompt_id
    if not base.exists():
        raise FileNotFoundError(f"Prompt family not found: {base}")

    versions: list[tuple[tuple[int, int, int], str]] = []
    for path in base.iterdir():
        if not path.is_dir():
            continue
        versions.append((_parse_version(path.name), path.name))

    versions.sort(key=lambda item: item[0])
    return [name for _, name in versions]


def load_prompt_bundle(
    prompt_id: str,
    version: str,
    *,
    root: Path | None = None,
) -> PromptBundle:
    """Load ``manifest.json``, ``system.md``, and ``user.md`` for one version.

    Args:
        prompt_id: Expected task-family id; must match ``manifest.prompt_id``.
        version: Semver folder name (e.g. ``"v1.1.0"``).
        root: Optional override for the prompts root directory. Defaults to
            ``PROMPTS_ROOT``.

    Returns:
        A validated ``PromptBundle`` with manifest metadata and prompt text.

    Raises:
        FileNotFoundError: If ``{root}/{prompt_id}/{version}`` does not exist.
        ValueError: If ``version`` is malformed or manifest fields disagree
            with ``prompt_id`` / ``version``.

    Side effects:
        Reads three UTF-8 files from disk; does not mutate filesystem state.
    """
    base = (root or PROMPTS_ROOT) / prompt_id / version
    if not base.exists():
        raise FileNotFoundError(f"Prompt bundle not found: {base}")

    _parse_version(version)

    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    system = (base / "system.md").read_text(encoding="utf-8").strip()
    user_template = (base / "user.md").read_text(encoding="utf-8").strip()

    if manifest.get("prompt_id") != prompt_id:
        raise ValueError(
            f"manifest prompt_id mismatch: {manifest.get('prompt_id')} != {prompt_id}"
        )
    if manifest.get("version") != version:
        raise ValueError(
            f"manifest version mismatch: {manifest.get('version')} != {version}"
        )

    return PromptBundle(
        prompt_id=manifest["prompt_id"],
        version=manifest["version"],
        label=str(manifest.get("label", prompt_id)),
        description=str(manifest.get("description", "")),
        system=system,
        user_template=user_template,
    )


def load_pinned_prompt(prompt_id: str) -> PromptBundle:
    """Load the production-pinned version for a task family.

    Args:
        prompt_id: Task-family key present in ``PINNED_VERSIONS``.

    Returns:
        The ``PromptBundle`` for the deploy-time approved version of
        ``prompt_id``.

    Raises:
        KeyError: If ``prompt_id`` has no entry in ``PINNED_VERSIONS``.
        FileNotFoundError: Propagated from ``load_prompt_bundle`` when the
            pinned bundle folder is missing.
        ValueError: Propagated from ``load_prompt_bundle`` on manifest mismatch.

    Side effects:
        Reads prompt files from disk via ``load_prompt_bundle``.
    """
    try:
        version = PINNED_VERSIONS[prompt_id]
    except KeyError as exc:
        raise KeyError(f"No pinned version for prompt {prompt_id!r}") from exc
    return load_prompt_bundle(prompt_id, version)


def build_chat_prompt(
    bundle: PromptBundle,
    *,
    examples: tuple[tuple[str, str], ...] = (),
    include_history: bool = True,
) -> ChatPromptTemplate:
    """Build system + optional few-shot + history + user template chain.

    Args:
        bundle: Loaded prompt bundle supplying ``system`` and ``user_template``.
        examples: Optional ``(human_input, ai_output)`` pairs inserted after
            the system message and before history (few-shot classification).
        include_history: When ``True``, insert an optional
            ``MessagesPlaceholder("history")`` before the human template.

    Returns:
        A LangChain ``ChatPromptTemplate`` ready for ``prompt | model`` invoke.

    Side effects:
        None — constructs an in-memory template only.
    """
    messages: list[object] = [("system", bundle.system)]
    for example_input, example_output in examples:
        messages.extend((("human", example_input), ("ai", example_output)))
    if include_history:
        messages.append(MessagesPlaceholder("history", optional=True))
    messages.append(("human", bundle.user_template))
    return ChatPromptTemplate.from_messages(messages)


def build_history_prompt(bundle: PromptBundle) -> ChatPromptTemplate:
    """System + history placeholder — used when the current turn is multimodal.

    Args:
        bundle: Loaded prompt bundle supplying the system message text.

    Returns:
        A ``ChatPromptTemplate`` with system + optional history placeholder.
        The caller appends a multimodal ``HumanMessage`` for the current turn.

    Side effects:
        None — constructs an in-memory template only.
    """
    return ChatPromptTemplate.from_messages([
        ("system", bundle.system),
        MessagesPlaceholder("history", optional=True),
    ])


def build_system_prompt(
    role: str,
    instruction: str,
    context: str,
    output_format: str,
) -> str:
    """Join the five-part prompt skeleton into one system string (authoring aid).

    Args:
        role: Persona or responsibility block.
        instruction: Task directive for the model.
        context: Background facts or constraints.
        output_format: Expected response shape or schema hints.

    Returns:
        A single system prompt string with labeled sections separated by
        blank lines.

    Side effects:
        None — pure string assembly.
    """
    return "\n\n".join((
        f"Role:\n{role.strip()}",
        f"Instruction:\n{instruction.strip()}",
        f"Context:\n{context.strip()}",
        f"Output format:\n{output_format.strip()}",
    ))
