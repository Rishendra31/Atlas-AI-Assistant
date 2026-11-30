"""Session memory: users, conversations, and context trimming.

Persistence model
-----------------
- **Saved to disk:** display names (``data/users.json``) and full conversation
  threads (``data/conversations.json``) after every create / append / clear.
- **Not saved to disk:** raw ``image_bytes`` (too large for JSON). Reloaded turns
  keep ``has_image`` metadata so the UI can show a placeholder caption.

Session state shape (under ``st.session_state``)
------------------------------------------------
After ``ensure_state`` and ``hydrate_conversations``::

    capstone_users: {
        "<user_id>": {                    # casefolded display name
            "conversations": {
                "<conv_id>": {            # uuid4 hex string
                    "title": str,
                    "turns": [turn, ...],
                },
            },
        },
    }

Turn dict shape (each item in ``turns``)
----------------------------------------
Required keys:

- ``role`` (``"user"`` | ``"assistant"``)
- ``content`` (``str``) — visible message text

Optional keys (assistant turns):

- ``reasoning`` (``str``) — provider-exposed thinking text
- ``receipt`` (``dict``) — serialized ``llm.Receipt.as_dict()``
- ``run_id`` (``str``) — correlates with trace events
- ``trace_stages`` (``list[str]``) — ordered stage names for this call

Optional keys (user turns with image attach):

- ``image_bytes`` (``bytes``)
- ``mime_type`` (``str``) — e.g. ``"image/png"``

Trimming
--------
``trimmed_messages`` converts visible turns → LangChain messages, then drops
oldest turns until the approximate token count fits ``max_tokens``. The visible
``turns`` list in session state is **never** modified.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, MutableMapping
from uuid import uuid4

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, trim_messages

from prompt_control_panel.paths import DATA_DIR
from prompt_control_panel.workflows import build_vision_message

_VALID_ROLES = frozenset({"user", "assistant"})
DEFAULT_USER_NAME ="Guest"
USERS_PATH = DATA_DIR / "users.json"
CONVERSATIONS_PATH = DATA_DIR / "conversations.json"


def _clean_user_name(name: str) -> str:
    """Validate and normalize a display name before persistence.

    Args:
        name: Raw input from the sidebar text box (may include outer whitespace).

    Returns:
        Stripped name, at most 40 characters.

    Raises:
        ValueError: Empty name or length over 40 characters.
    """
    cleaned = name.strip()
    if not cleaned:
        raise ValueError("User name cannot be empty.")
    if len(cleaned) > 40:
        raise ValueError("User name must be 40 characters or fewer.")
    return cleaned


def load_user_names(path: Path = USERS_PATH) -> tuple[list[str], str | None]:
    """Load saved display names from disk.

    Args:
        path: JSON file path. Defaults to ``data/users.json``.

    Returns:
        A tuple ``(names, warning)`` where:

        - ``names`` is a deduplicated list of display names (always includes
          ``DEFAULT_USER_NAME`` when the file is missing or corrupt).
        - ``warning`` is a human-readable error string when load failed,
          otherwise ``None``.

    Side effects:
        None — read-only. Does not mutate session state.
    """
    if not path.exists():
        return [DEFAULT_USER_NAME], None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        raw_names = payload["users"]
        if not isinstance(raw_names, list):
            raise ValueError("users must be a list")

        names: list[str] = []
        seen: set[str] = set()
        for value in raw_names:
            if not isinstance(value, str):
                raise ValueError("every user must be a string")
            cleaned = _clean_user_name(value)
            folded = cleaned.casefold()
            if folded not in seen:
                names.append(cleaned)
                seen.add(folded)

        if DEFAULT_USER_NAME.casefold() not in seen:
            names.insert(0, DEFAULT_USER_NAME)
        return names or [DEFAULT_USER_NAME], None
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return [DEFAULT_USER_NAME], f"Saved user names could not be loaded: {exc}"


def save_user_name(name: str, path: Path = USERS_PATH) -> list[str]:
    """Append one display name to the local JSON file (atomic write).

    Args:
        name: New display name from the sidebar (validated via ``_clean_user_name``).
        path: Target JSON file. Defaults to ``data/users.json``.

    Returns:
        Updated full list of display names (including any names already on disk).

    Raises:
        ValueError: Invalid name (empty or too long).

    Side effects:
        Creates ``data/`` if needed. Writes ``path`` via a ``.tmp`` file + rename
        so a partial write cannot corrupt the existing file.
    """
    cleaned = _clean_user_name(name)
    names, _warning = load_user_names(path)
    if all(existing.casefold() != cleaned.casefold() for existing in names):
        names.append(cleaned)

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({"users": names}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)
    return names


def _turn_to_disk(turn: dict[str, Any]) -> dict[str, Any]:
    """Strip non-JSON fields from one turn before writing to disk."""
    stored = {key: value for key, value in turn.items() if key != "image_bytes"}
    if turn.get("image_bytes"):
        stored["has_image"] = True
        if turn.get("mime_type"):
            stored["mime_type"] = turn["mime_type"]
    return stored


def _turn_from_disk(turn: dict[str, Any]) -> dict[str, Any]:
    """Restore one turn loaded from disk into session memory."""
    return copy.deepcopy(turn)


def load_conversations(path: Path = CONVERSATIONS_PATH) -> tuple[dict[str, Any], str | None]:
    """Load all conversation threads from the local JSON file.

    Args:
        path: JSON file path. Defaults to ``data/conversations.json``.

    Returns:
        A tuple ``(users, warning)`` where:

        - ``users`` matches ``state["capstone_users"]`` shape (empty dict when
          the file is missing).
        - ``warning`` is a human-readable error string when load failed,
          otherwise ``None``.

    Side effects:
        None — read-only.
    """
    if not path.exists():
        return {}, None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        raw_users = payload["users"]
        if not isinstance(raw_users, dict):
            raise ValueError("users must be an object")

        users: dict[str, Any] = {}
        for user_id, bucket in raw_users.items():
            if not isinstance(user_id, str) or not isinstance(bucket, dict):
                raise ValueError("invalid user bucket")
            conversations_raw = bucket.get("conversations", {})
            if not isinstance(conversations_raw, dict):
                raise ValueError("conversations must be an object")

            conversations: dict[str, Any] = {}
            for conv_id, conversation in conversations_raw.items():
                if not isinstance(conv_id, str) or not isinstance(conversation, dict):
                    raise ValueError("invalid conversation")
                title = conversation.get("title", "Chat")
                if not isinstance(title, str):
                    raise ValueError("conversation title must be a string")
                raw_turns = conversation.get("turns", [])
                if not isinstance(raw_turns, list):
                    raise ValueError("turns must be a list")
                turns_list = [_turn_from_disk(turn) for turn in raw_turns]
                conversations[conv_id] = {"title": title, "turns": turns_list}
            users[user_id] = {"conversations": conversations}
        return users, None
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {}, f"Saved conversations could not be loaded: {exc}"


def save_conversations(
    state: MutableMapping[str, Any],
    path: Path = CONVERSATIONS_PATH,
) -> None:
    """Write all conversation threads to disk (atomic replace).

    Called after every mutation that changes stored turns — the same hook
    pattern a database layer would use after INSERT/UPDATE.

    Args:
        state: Session state mapping containing ``capstone_users``.
        path: Target JSON file. Defaults to ``data/conversations.json``.

    Side effects:
        Creates ``data/`` if needed. Writes ``path`` via a ``.tmp`` file + rename.
    """
    ensure_state(state)
    users_payload: dict[str, Any] = {}
    for user_id, bucket in state["capstone_users"].items():
        conversations_payload: dict[str, Any] = {}
        for conv_id, conversation in bucket.get("conversations", {}).items():
            conversations_payload[conv_id] = {
                "title": conversation["title"],
                "turns": [_turn_to_disk(turn) for turn in conversation.get("turns", [])],
            }
        users_payload[user_id] = {"conversations": conversations_payload}

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({"users": users_payload}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def hydrate_conversations(
    state: MutableMapping[str, Any],
    path: Path = CONVERSATIONS_PATH,
) -> str | None:
    """Load persisted conversations into session state on first app start.

    Args:
        state: Session state mapping (typically ``st.session_state``).
        path: JSON file path. Defaults to ``data/conversations.json``.

    Returns:
        Warning string when load failed, otherwise ``None``.

    Side effects:
        Replaces ``state["capstone_users"]`` with loaded data when the file
        exists and parses cleanly.
    """
    users, warning = load_conversations(path)
    if users:
        state["capstone_users"] = users
    return warning


def persist_conversations(
    state: MutableMapping[str, Any],
    path: Path = CONVERSATIONS_PATH,
) -> None:
    """Persist the current ``capstone_users`` tree after a mutation."""
    save_conversations(state, path)


def ensure_state(state: MutableMapping[str, Any]) -> None:
    """Initialize the top-level ``capstone_users`` key if absent.

    Args:
        state: Typically ``st.session_state`` (any mutable mapping).

    Returns:
        None.

    Side effects:
        Sets ``state["capstone_users"] = {}`` when the key is missing.
    """
    if "capstone_users" not in state:
        state["capstone_users"] = {}


def _user_bucket(state: MutableMapping[str, Any], user_id: str) -> dict[str, Any]:
    """Return one user's conversation bucket, creating it if needed.

    Args:
        state: Session state mapping.
        user_id: Casefolded user key (from ``user_id_from_name``).

    Returns:
        ``state["capstone_users"][user_id]`` — a dict with a ``conversations`` key.
    """
    ensure_state(state)
    users = state["capstone_users"]
    if user_id not in users:
        users[user_id] = {"conversations": {}}
    return users[user_id]


def create_conversation(
    state: MutableMapping[str, Any],
    user_id: str,
    title: str,
    *,
    conversations_path: Path = CONVERSATIONS_PATH,
) -> str:
    """Create an empty conversation thread for one user.

    Args:
        state: Session state mapping.
        user_id: Casefolded user key.
        title: Display label shown in the Conversation dropdown.

    Returns:
        New conversation id (``uuid4().hex`` string).

    Side effects:
        Adds ``state["capstone_users"][user_id]["conversations"][conv_id]`` with
        an empty ``turns`` list. Writes ``data/conversations.json``.
    """
    conversation_id = uuid4().hex
    bucket = _user_bucket(state, user_id)
    bucket["conversations"][conversation_id] = {"title": title, "turns": []}
    persist_conversations(state, conversations_path)
    return conversation_id


def conversation_ids(state: MutableMapping[str, Any], user_id: str) -> list[str]:
    """List conversation ids for one user.

    Args:
        state: Session state mapping.
        user_id: Casefolded user key.

    Returns:
        Conversation ids in insertion order. Empty list if the user has no
        conversations yet.
    """
    ensure_state(state)
    conversations = state["capstone_users"].get(user_id, {}).get("conversations", {})
    return list(conversations.keys())


def turns(
    state: MutableMapping[str, Any],
    user_id: str,
    conversation_id: str,
) -> list[dict[str, Any]]:
    """Read visible chat turns for one conversation.

    Args:
        state: Session state mapping.
        user_id: Casefolded user key.
        conversation_id: Target conversation id.

    Returns:
        Deep copy of the turn list. Returns ``[]`` if the conversation does not
        exist. Callers may pass the result to ``trimmed_messages`` without
        risking mutation of stored session data.
    """
    ensure_state(state)
    conversation = (
        state["capstone_users"]
        .get(user_id, {})
        .get("conversations", {})
        .get(conversation_id)
    )
    if conversation is None:
        return []
    return copy.deepcopy(conversation["turns"])


def append_turn(
    state: MutableMapping[str, Any],
    user_id: str,
    conversation_id: str,
    role: str,
    content: str,
    *,
    reasoning: str = "",
    receipt: dict[str, Any] | None = None,
    run_id: str = "",
    trace_stages: list[str] | None = None,
    image_bytes: bytes | None = None,
    mime_type: str = "",
    conversations_path: Path = CONVERSATIONS_PATH,
) -> None:
    """Append one turn to the visible chat history.

    Args:
        state: Session state mapping.
        user_id: Casefolded user key.
        conversation_id: Target conversation id.
        role: ``"user"`` or ``"assistant"``.
        content: Message text shown in the chat bubble.
        reasoning: Optional provider thinking text (assistant only).
        receipt: Optional ``Receipt.as_dict()`` payload (assistant only).
        run_id: Optional trace correlation id (assistant only).
        trace_stages: Optional ordered list of trace stage names.
        image_bytes: Optional raw image bytes (user turns with attach).
        mime_type: MIME type for ``image_bytes`` (defaults to ``"image/png"``).

    Returns:
        None.

    Raises:
        ValueError: Unsupported ``role``.
        KeyError: Unknown ``conversation_id`` for this user.

    Side effects:
        Mutates ``conversation["turns"]`` in session state in place.
        Writes ``data/conversations.json``.
    """
    if role not in _VALID_ROLES:
        raise ValueError(f"Unsupported role: {role!r}")

    bucket = _user_bucket(state, user_id)
    try:
        conversation = bucket["conversations"][conversation_id]
    except KeyError as exc:
        raise KeyError(f"Unknown conversation: {conversation_id!r}") from exc

    turn: dict[str, Any] = {"role": role, "content": content}
    if reasoning:
        turn["reasoning"] = reasoning
    if receipt is not None:
        turn["receipt"] = receipt
    if run_id:
        turn["run_id"] = run_id
    if trace_stages:
        turn["trace_stages"] = list(trace_stages)
    if image_bytes:
        turn["image_bytes"] = image_bytes
        turn["mime_type"] = mime_type or "image/png"
    conversation["turns"].append(turn)
    persist_conversations(state, conversations_path)


def clear_conversation(
    state: MutableMapping[str, Any],
    user_id: str,
    conversation_id: str,
    *,
    conversations_path: Path = CONVERSATIONS_PATH,
) -> None:
    """Remove all turns from one conversation (sidebar **Clear chat**).

    Args:
        state: Session state mapping.
        user_id: Casefolded user key.
        conversation_id: Target conversation id.

    Returns:
        None.

    Raises:
        KeyError: Unknown ``conversation_id``.

    Side effects:
        Clears ``turns`` in place; conversation metadata (title, id) remains.
        Writes ``data/conversations.json``.
    """
    ensure_state(state)
    conversation = (
        state["capstone_users"]
        .get(user_id, {})
        .get("conversations", {})
        .get(conversation_id)
    )
    if conversation is None:
        raise KeyError(f"Unknown conversation: {conversation_id!r}")
    conversation["turns"].clear()
    persist_conversations(state, conversations_path)


def _turns_to_messages(turns: list[dict[str, Any]]) -> list[BaseMessage]:
    """Convert stored turn dicts to LangChain message objects.

    Args:
        turns: List of turn dicts (see module docstring for schema).

    Returns:
        Ordered ``HumanMessage`` / ``AIMessage`` list. User turns with
        ``image_bytes`` become multimodal ``HumanMessage`` blocks via
        ``workflows.build_vision_message``.

    Raises:
        ValueError: Unsupported ``role`` in a turn dict.
    """
    messages: list[BaseMessage] = []
    for turn in turns:
        role = turn["role"]
        content = turn["content"]
        if role == "user":
            image_bytes = turn.get("image_bytes")
            if image_bytes:
                messages.append(
                    build_vision_message(
                        image_bytes,
                        turn.get("mime_type", "image/png"),
                        content or "See attached image.",
                    )
                )
            else:
                messages.append(HumanMessage(content=content))
        elif role == "assistant":
            messages.append(AIMessage(content=content))
        else:
            raise ValueError(f"Unsupported role: {role!r}")
    return messages


def trimmed_messages(
    visible: list[dict[str, Any]],
    *,
    max_tokens: int,
) -> tuple[list[BaseMessage], int]:
    """Build a token-budgeted history slice for the model.

    Called on every chat submit (``ui.chat.execute_traced_request``). Only
    **General Chat** actually sends the result to the model; other task modes
    still compute trim stats for receipts/traces.

    Args:
        visible: Turn dicts from ``turns()`` (deep copy recommended).
        max_tokens: Context budget from Advanced settings (sidebar slider).

    Returns:
        ``(messages, removed_count)`` where:

        - ``messages`` — LangChain history to pass as ``history=`` (newest
          turns kept, oldest dropped first).
        - ``removed_count`` — number of message objects removed by trimming
          (``0`` when everything fits).

    Side effects:
        None — does not mutate ``visible``.

    Notes:
        Uses LangChain ``trim_messages`` with ``strategy="last"``,
        ``token_counter="approximate"``, and ``start_on="human"`` so the
        retained slice always begins on a user turn.
    """
    messages = _turns_to_messages(visible)
    context = trim_messages(
        messages,
        strategy="last",
        token_counter="approximate",
        max_tokens=max_tokens,
        start_on="human",
        include_system=False,
    )
    removed_count = len(messages) - len(context)
    return context, removed_count
