# API reference — reading the codebase

Every public function in `src/prompt_control_panel/` has a **Google-style docstring**
with **Args**, **Returns**, **Raises**, and **Side effects** where relevant.

In your editor: hover a function name, or use *Go to Definition* — the docstring
is the authoritative reference. This page is an **index** plus data-shape notes that
apply across modules.

**Related docs:**

- [`README.md`](README.md) — documentation hub for new users
- [`TASK_EXAMPLES.md`](TASK_EXAMPLES.md) — example inputs per task mode
- [`PROJECT_TOOLING.md`](PROJECT_TOOLING.md) — `pyproject.toml`, Makefile, install
- [`SYSTEM_SCHEMATIC.md`](SYSTEM_SCHEMATIC.md) — architecture and user journeys
- [`../README.md`](../README.md) — student quick start and feature overview
- [`../capstone_teaching_guide.md`](../capstone_teaching_guide.md) — instructor walkthrough

---

## Module index

| Module | Responsibility | Key entry points |
|---|---|---|
| `config.py` | Provider/model registry, capability flags, pricing | `supports()`, `info()`, `models()` |
| `llm.py` | Build LangChain models, parse responses, receipts | `model_kwargs()`, `build_model()`, `make_receipt()` |
| `prompts.py` | Load versioned prompts from `prompts/` | `load_pinned_prompt()`, `build_chat_prompt()` |
| `workflows.py` | Task modes, Pydantic schemas, invoke paths | `run_text_workflow()`, `run_vision_workflow()` |
| `memory.py` | Users, conversations, context trimming, JSON persistence | `turns()`, `append_turn()`, `hydrate_conversations()`, `save_conversations()`, `trimmed_messages()` |
| `orchestration.py` | Pre-flight gates, traced execution | `submission_block_reason()`, `run_traced_workflow()` |
| `tracing.py` | Metadata-only JSONL trace + redaction | `make_event()`, `redact()` |
| `paths.py` | Project-root constants | `PROJECT_ROOT`, `PROMPTS_ROOT`, `ASSETS_DIR` |
| `main.py` | Streamlit page wiring | `main()` |
| `ui/session.py` | Session bootstrap, trace sink | `init_session()`, `emit_trace()` |
| `ui/sidebar.py` | Sidebar widgets → settings dicts | `render_model_controls()` |
| `ui/chat.py` | Chat loop, attach, dispatch | `render_chat()`, `execute_traced_request()` |
| `ui/render.py` | Turn bubbles + diagnostics | `render_turn()`, `render_under_the_hood()` |

---

## Shared dict shapes

Functions pass plain dicts between UI, orchestration, and LLM layers. Shapes are
documented in the **Args** sections of the functions that produce them.

### `model_settings` (from `ui.sidebar.render_model_controls`)

| Key | Type | Meaning |
|---|---|---|
| `provider` | `str` | Registry key: `openai`, `anthropic`, `groq` |
| `model` | `str` | Model id within provider |
| `temperature` | `float` | Sidebar slider (may be ignored at API layer) |
| `max_tokens` | `int` | Max output tokens per call |
| `timeout` | `int` | Request timeout seconds |
| `max_retries` | `int` | LangChain retry count |
| `reasoning_effort` | `str \| None` | `low` / `medium` / `high`, or `None` when off |
| `force_invoke` | `bool` | `True` for structured/vision — disables streaming |

### `advanced` (from `ui.sidebar.render_advanced_controls`)

| Key | Type | Meaning |
|---|---|---|
| `context_budget` | `int` | Max approximate tokens of history sent to model |
| `cache_enabled` | `bool` | OpenAI explicit prompt cache toggle |
| `streaming` | `bool` | Stream General Chat when True |
| `debug_content` | `bool` | Write prompt/response content to trace JSONL |

### Turn dict (stored in `memory.append_turn`)

See module docstring in `memory.py` for the full schema. Minimal shape:

```python
{"role": "user" | "assistant", "content": str, ...optional fields...}
```

### `Receipt` (from `llm.make_receipt`)

Immutable dataclass — serialized on assistant turns via `Receipt.as_dict()`.
Displayed in UI via `Receipt.as_lines()`.

### Conversation persistence (`data/conversations.json`)

| Function | When called | Effect |
|---|---|---|
| `hydrate_conversations(state)` | Once in `init_session()` | Loads disk → `capstone_users` |
| `append_turn(...)` | Every user/assistant message | Mutates session + writes JSON |
| `create_conversation(...)` | New thread button | Creates empty thread + writes JSON |
| `clear_conversation(...)` | Clear chat button | Clears turns + writes JSON |
| `persist_conversations(state)` | After rollback | Rewrites JSON from session |

On disk, turns omit `image_bytes`; reloaded turns may include `has_image: true`.

---

## Request path (one chat submit)

```
render_chat()
  → memory.append_turn(user)          → save_conversations (disk)
  → memory.trimmed_messages(visible, max_tokens=advanced["context_budget"])
  → orchestration.submission_block_reason()  [already checked in UI]
  → execute_traced_request()
       ├─ stream path: run_streaming_general_chat()
       └─ invoke path: orchestration.run_traced_workflow()
            → workflows.run_text_workflow() | run_vision_workflow()
            → llm.build_model() → llm.make_receipt()
  → memory.append_turn(assistant)     → save_conversations (disk)
  → ui.render.render_turn()
```

On app start: `init_session()` → `hydrate_conversations()` reloads threads from disk.

Trace stages emitted along this path are listed in the `run_traced_workflow`
docstring in `orchestration.py`.

---

## How to browse docstrings from the terminal

```bash
# Example: read trimmed_messages docs
.venv/bin/python -c "from prompt_control_panel.memory import trimmed_messages; help(trimmed_messages)"

# Example: list Receipt fields
.venv/bin/python -c "from prompt_control_panel.llm import Receipt; help(Receipt)"
```

IDE users: open any file under `src/prompt_control_panel/` and use the outline /
symbol panel — every public function includes parameter documentation.

---

## Tests as executable specification

The `tests/` package documents expected behavior without API keys:

| Test file | What it specifies |
|---|---|
| `test_memory.py` | Trimming does not mutate visible turns; multimodal rebuild |
| `test_model_kwargs.py` | Provider-safe kwargs matrix (temperature, reasoning) |
| `test_workflows.py` | Structured output, vision message shape |
| `test_orchestration.py` | (via `test_app.py`) trace trim counts, block reasons |
| `test_config.py` | Capability flags match provider docs |

Run: `make test`
