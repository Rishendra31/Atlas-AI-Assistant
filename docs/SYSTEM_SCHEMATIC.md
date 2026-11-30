# Prompt Engineering Chatbot — System Schematic

**Module 03 Capstone** — how the Module 02 control panel becomes a chat-first
prompt-engineering lab.

> Read this document **before** opening Python files. It explains the tech stack,
> architecture, user journeys, and data model without implementation detail.
> Instructors: pair with [`capstone_teaching_guide.md`](../capstone_teaching_guide.md)
> for the live build walkthrough.

**One-line scope:** Streamlit UI + LangChain pipelines + external prompts + four
task workflows + per-user memory + metadata-only tracing.

**PDF export:** [`Prompt Engineering Chatbot — System Schematic.pdf`](../Prompt%20Engineering%20Chatbot%20%E2%80%94%20System%20Schematic.pdf)
— regenerate with `make schematic-pdf` (requires `pip install -e ".[docs]"` and
`mmdc` on PATH).

---

## Table of contents

1. [Module 02 → Module 03 evolution](#1-module-02--module-03-evolution)
2. [The stack](#2-the-stack)
3. [Fig 1 — Component map](#3-fig-1--component-map)
4. [Fig 2 — One chat turn](#4-fig-2--one-chat-turn)
5. [User journey flows](#5-user-journey-flows)
6. [Four task workflows](#6-four-task-workflows)
7. [Capability gates](#7-capability-gates)
8. [State and persistence](#8-state-and-persistence)
9. [Externalized prompts anatomy](#9-externalized-prompts-anatomy)
10. [Every control maps to a parameter](#10-every-control-maps-to-a-parameter)
11. [Trace pipeline](#11-trace-pipeline)
12. [Repository structure](#12-repository-structure)
13. [On purpose, not yet](#13-on-purpose-not-yet)
14. [Related documentation](#14-related-documentation)
15. [Troubleshooting](#15-troubleshooting)

---

## 1. Module 02 → Module 03 evolution

Module 02 gave you a **control panel** — every model dial on screen. Module 03
keeps those dials and wires in prompt-engineering concepts from Lessons 3.8–3.17.
The Module 02 project stays frozen as the **before** snapshot; this project is
the **after**.

| Module 02 gave you… | Module 03 adds… |
|---|---|
| Model dials (temp, tokens, reasoning) | **External prompts** in `prompts/*/system.md` |
| Token + cost receipt | **Pinned versions**, cache metadata, session totals |
| Naive chat history (one shared list) | **Per-user isolation** + context trimming + **JSON persistence** |
| Text-only chat | **Image attach** (multimodal messages, lesson 3.13A) |
| Single chat mode | **Four task workflows** (chat, few-shot, structured, vision) |
| — | **Structured output** (Pydantic triage + receipt extraction) |
| — | **Metadata-only tracing** (`logs/trace.jsonl`) |
| Three flat Python files | **Package layout** (`pyproject.toml`, `src/`, `tests/`) |
| — | **Capability-aware gates** (vision, structured, temperature) |

**Next (Module 04):** tools and function calling plug into this same chat shell.

---

## 2. The stack

Nine moving parts. Streamlit owns the screen. LangChain owns talking to models.
Custom Python modules sit between them for prompts, memory, gates, and tracing.

| Layer | Technology | Role in this app |
|---|---|---|
| **UI** | [Streamlit](https://docs.streamlit.io/) 1.40+ | Sidebar dials, chat loop, image attach strip, collapsed **Under the hood** panels |
| **Orchestration** | Custom Python (`orchestration.py`) | Pre-flight gates, trace stage emission, workflow dispatch |
| **LLM access** | [LangChain](https://python.langchain.com/) `init_chat_model` | One factory for OpenAI, Anthropic, and Groq |
| **Provider adapters** | `langchain-openai`, `langchain-anthropic`, `langchain-groq` | Thin translators LangChain calls underneath |
| **Prompts** | LangChain templates + LCEL | Load `system.md` / `user.md` from disk; build chat pipelines |
| **Schemas** | [Pydantic](https://docs.pydantic.dev/) v2 | `SupportTicket`, `ReceiptDetails` — enforced structured output |
| **Memory** | In-session dicts + LangChain `trim_messages` + `data/conversations.json` | Per-user threads; token-budgeted model history; full turns persisted after each message |
| **Observability** | JSONL trace (`tracing.py`) | Metadata-only events; optional content logging with redaction |
| **Config** | `python-dotenv` | Loads `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY` from `.env` |
| **Packaging** | `pyproject.toml` + editable install | `make install`, `make test`, `make run` |

**Provider APIs underneath:**

| Provider | Typical use in this app | Billing note |
|---|---|---|
| OpenAI | Luna (cheap, vision, structured, cache) | Paid; lowest-cost full-feature model |
| Anthropic | Haiku / Sonnet / Opus | Paid; Opus/Sonnet reject temperature |
| Groq | Qwen 3.8 27B | **Free tier** — text-only, no structured output |

Runs locally at **http://localhost:8501**. Keys are read from `.env` — never
hard-coded, never sent anywhere except the provider you pick.

---

## 3. Fig 1 — Component map

The app is deliberately layered. **`config.py`** is a static registry (models,
prices, capability flags). **`prompts/`** holds versioned prompt artifacts
students edit in PRs. **`orchestration.py`** is the spine between UI and
workflows. **`ui/`** is the only package that touches Streamlit widgets.

```mermaid
flowchart TB
  subgraph browser [Browser localhost:8501]
    User[User]
  end

  subgraph entry [Entry]
    appPy[app.py shim]
    mainPy[main.py]
  end

  subgraph uiPkg [ui package]
    sidebar[sidebar.py]
    chat[chat.py]
    renderMod[render.py]
    sessionMod[session.py]
  end

  subgraph core [Core modules]
    orchestration[orchestration.py]
    workflowsMod[workflows.py]
    promptsMod[prompts.py]
    memoryMod[memory.py]
    llmMod[llm.py]
    configMod[config.py]
    tracingMod[tracing.py]
  end

  subgraph artifacts [On disk]
    promptsDir["prompts/ versioned system.md"]
    usersJson[data/users.json]
    conversationsJson[data/conversations.json]
    traceJsonl[logs/trace.jsonl]
    dotenv[.env API keys]
  end

  subgraph providers [Provider APIs]
    openai[OpenAI]
    anthropic[Anthropic]
    groq[Groq]
  end

  User --> appPy --> mainPy
  mainPy --> sidebar
  mainPy --> chat
  chat --> orchestration
  orchestration --> workflowsMod
  workflowsMod --> promptsMod
  promptsMod --> promptsDir
  workflowsMod --> llmMod
  llmMod --> configMod
  llmMod --> openai
  llmMod --> anthropic
  llmMod --> groq
  chat --> memoryMod
  memoryMod --> conversationsJson
  orchestration --> tracingMod
  tracingMod --> traceJsonl
  sessionMod --> usersJson
  dotenv --> llmMod
  chat --> renderMod
  renderMod --> User
```

**Key callouts:**

- **`orchestration.py`** — single entry for traced provider calls; emits the
  stage sequence documented in [Section 11](#11-trace-pipeline).
- **`prompts/`** — the teaching artifact; production teams review prompt changes
  in PRs while the app loads a **pinned** version at runtime.
- **`config.py`** — one registry for model ids, USD prices, and capability
  flags (`vision`, `structured`, `temperature`, `reasoning`, `cache`).

---

## 4. Fig 2 — One chat turn

Streamlit reruns the entire script on every interaction. This sequence fires
fresh each time the user presses Enter. After each turn, `memory.py` writes the
full thread to `data/conversations.json` (see [Section 8](#8-state-and-persistence)).

```mermaid
sequenceDiagram
  participant User
  participant Chat as ui.chat
  participant Mem as memory
  participant Disk as conversations.json
  participant Orch as orchestration
  participant Wf as workflows
  participant LLM as llm
  participant API as ProviderAPI
  participant Trace as tracing

  User->>Chat: type message / attach image / Enter
  Chat->>Chat: submission_block_reason gate
  Chat->>Mem: append_turn user
  Mem->>Disk: save full thread
  Chat->>Mem: trimmed_messages context_budget
  alt General Chat + streaming enabled
    Chat->>Orch: run_streaming_general_chat
    Orch->>LLM: build_model dials
    LLM->>API: model.stream
    API-->>Chat: token chunks
    Chat->>User: st.write_stream live text
  else structured / vision / non-stream
    Chat->>Orch: run_traced_workflow
    Orch->>Trace: request.accepted prompt.selected context.trimmed
    Orch->>Wf: run_text or run_vision
    Wf->>LLM: build_model dials
    LLM->>API: model.invoke
    API-->>LLM: AIMessage + usage_metadata
    LLM-->>Orch: make_receipt
    Orch->>Trace: model.completed receipt.calculated
  end
  Chat->>Mem: append_turn assistant
  Mem->>Disk: save full thread
  Chat->>User: bubble + Under the hood receipt
```

**Runtime notes:**

- **General Chat** may **stream** when Advanced → Streaming is on.
- **Structured** and **vision** workflows always **invoke** (no streaming).
- **Trimming** runs on every submit but only **General Chat** sends the trimmed
  history to the model. Other modes still record trim stats on the receipt.
- Trimming **never deletes** turns from the chat UI or from `conversations.json` —
  only the copy sent to the model is budgeted.
- **Image bytes** are kept in session for the current run but are **not** written
  to JSON (`has_image` metadata only).

---

## 5. User journey flows

### 5a. First visit — bootstrap

```mermaid
flowchart LR
  clone[Clone repo] --> install["make install"]
  install --> env["cp .env.example .env"]
  env --> keys[Add API keys]
  keys --> run["make run"]
  run --> browser[Browser localhost:8501]
  browser --> defaultUser[Default user Balaji]
  defaultUser --> generalChat[General Chat mode]
```

1. `make install` — creates `.venv`, editable-installs the package.
2. Copy `.env.example` → `.env`, add at least one provider key.
3. `make run` — Streamlit opens in the browser.
4. Sidebar shows **Balaji**, **General Chat**, default model dials.
5. Type a message, press Enter — answer appears with **Under the hood** receipt.

### 5b. Switch user / conversation

```mermaid
flowchart TD
  start[Chatting as Balaji] --> sendMsg[Send messages]
  sendMsg --> switchMaya[Select Maya in sidebar]
  switchMaya --> emptyThread[Empty conversation thread]
  emptyThread --> mayaChat[Chat as Maya]
  mayaChat --> switchBack[Switch back to Balaji]
  switchBack --> restored[Balaji history restored]
```

- **User display names** persist in `data/users.json`.
- **Chat turns** persist in `data/conversations.json` after every append (like a DB write).
- **Refresh the browser** reloads conversations from disk.
- **Clear chat** (sidebar) wipes the active conversation's turns but keeps the
  user and conversation id.

### 5c. Task mode + image attach decision tree

The sidebar **Task mode** and optional **Attach image** strip determine which
path runs. Blocks happen **before** any API call via `submission_block_reason`.

```mermaid
flowchart TD
  submit[User submits] --> hasImage{Image attached?}
  hasImage -->|Yes| modeCheck{Task mode?}
  hasImage -->|No| modeOnly{Task mode?}

  modeCheck -->|General Chat| visionModel{Vision-capable model?}
  visionModel -->|Yes| generalVision[Freeform vision Q&A]
  visionModel -->|No| blockVisionModel[Block: pick vision model]

  modeCheck -->|Receipt Extraction| receiptPath[Structured ReceiptDetails JSON]
  modeCheck -->|Few-Shot or Triage| blockWrongMode[Block: switch mode or remove image]

  modeOnly -->|General Chat| generalText[Text chat with history + optional stream]
  modeOnly -->|Few-Shot Classification| fewShot[Zero-shot instruction + built-in examples]
  modeOnly -->|Structured Support Triage| triageCheck{Structured-capable model?}
  triageCheck -->|Yes| triageJSON[SupportTicket Pydantic JSON]
  triageCheck -->|No| blockStructured[Block: pick structured model]

  modeOnly -->|Receipt Extraction| blockNoImage[Block: attach an image first]
```

**Lesson 3.13A sample images** in `data/assets/`:

- `sample_freshbasket_receipt.png` — use with **Vision Receipt Extraction**
- `sample_checkout_error_screenshot.png` — use with **General Chat** vision Q&A

On the **Chat** page, pick one from **Try a sample image**, or preview them on the
**Docs → Sample images** tab. Regenerate with `python scripts/generate_sample_assets.py`.

---

## 6. Four task workflows

Each sidebar task mode maps to a pinned prompt bundle and behavioral flags.

| Task mode | Prompt bundle (pinned) | History | Structured | Vision | Module 03 lesson |
|---|---|---|---|---|---|
| **General Chat** | `general_chat/v1.1.0` | Yes | No | Optional attach | 3.8, 3.13A |
| **Few-Shot Classification** | `expense_classifier/v1.0.0` | No | No | No | 3.9 |
| **Structured Support Triage** | `support_triage/v1.1.0` | No | Yes (`SupportTicket`) | No | 3.11 |
| **Vision Receipt Extraction** | `receipt_extractor/v1.0.0` | No | Yes (`ReceiptDetails`) | Required | 3.13A |

**Pinning (lesson 3.15):** `PINNED_VERSIONS` in `prompts.py` selects one
approved folder per task — the app never auto-loads "latest":

| Prompt id | Pinned version |
|---|---|
| `general_chat` | `v1.1.0` |
| `expense_classifier` | `v1.0.0` |
| `support_triage` | `v1.1.0` (v1.0.0 also on disk for teaching diffs) |
| `receipt_extractor` | `v1.0.0` |

**Few-shot examples:** only **Few-Shot Classification** injects built-in
human/AI example pairs before the current expense text. Other modes are
zero-shot unless their pinned `system.md` contains examples.

**Example inputs:** see [`docs/TASK_EXAMPLES.md`](TASK_EXAMPLES.md) for copy-paste
messages, recommended models, and sample JSON outputs per mode.

---

## 7. Capability gates

`submission_block_reason` in `orchestration.py` centralizes pre-flight checks.
Sidebar and chat share this function — one source of truth with `config.py`.

### Gate order

```mermaid
flowchart TD
  start[Submit pressed] --> keyCheck{API key present?}
  keyCheck -->|No| blockKey[Block: Missing OPENAI_API_KEY etc.]
  keyCheck -->|Yes| imageCheck{Image attached?}

  imageCheck -->|Yes| imageMode{Allowed task mode?}
  imageMode -->|No| blockImageMode[Block: General Chat or Receipt only]
  imageMode -->|Yes| visionCap{Model supports vision?}
  visionCap -->|No| blockVision[Block: pick vision model]

  imageCheck -->|No| workflowCaps[Check workflow capability flags]
  visionCap -->|Yes| workflowCaps

  workflowCaps --> visionWf{Vision workflow needs vision model?}
  visionWf -->|Fail| blockVisionWf[Block: vision required]
  visionWf -->|Pass| structWf{Structured workflow needs structured model?}
  structWf -->|Fail| blockStruct[Block: structured output required]
  structWf -->|Pass| imageRequired{Vision workflow has image?}
  imageRequired -->|No| blockNoImage[Block: attach image first]
  imageRequired -->|Yes| allow[Allow submission]
```

### Block reasons reference

| Condition | User-visible message (summary) | Fix |
|---|---|---|
| Missing API key | `Missing OPENAI_API_KEY` (or Anthropic/Groq) | Add key to `.env`, restart app |
| Image on wrong task mode | Images work in General Chat and Receipt Extraction only | Switch mode or remove attachment |
| Image attached, no vision model | Selected model does not support vision | Pick Luna, Haiku, Sonnet, or Opus |
| Structured task, no structured model | Selected model does not support structured output | Pick Luna, Sonnet, or Opus (not Haiku/Terra) |
| Receipt Extraction without image | Attach an image before running receipt extraction | Use attach strip |
| Vision workflow, no vision model | Selected model does not support vision | Pick a vision-capable model |

### UI behavior (not a block)

| Condition | Behavior |
|---|---|
| Opus 5 / Sonnet 5 selected | Temperature dial is **disabled** — these models reject temperature at the API |
| Structured or vision task | Streaming is **forced off** — invoke path only |
| Reasoning off | `reasoning_effort` omitted from API payload |

---

## 8. State and persistence

Two tiers: **runtime session** (active widget state) vs **disk** (names, threads, traces, prompts).

### Persistence write path

Every mutation in `memory.py` that changes stored turns ends with
`persist_conversations()` — the same hook pattern a database layer would use
after INSERT/UPDATE:

```mermaid
flowchart LR
  appendTurn[append_turn] --> sessionState[st.session_state.capstone_users]
  createConv[create_conversation] --> sessionState
  clearConv[clear_conversation] --> sessionState
  rollback[rollback_last_user_turn] --> sessionState
  sessionState --> saveJson[save_conversations atomic write]
  saveJson --> disk[data/conversations.json]
  initSession[init_session on load] --> hydrate[hydrate_conversations]
  hydrate --> sessionState
```

| Data | Where stored | Survives browser refresh? |
|---|---|---|
| Chat turns (user + assistant bubbles) | `data/conversations.json` via `memory.py` | **Yes** |
| Saved user display names | `data/users.json` | **Yes** |
| Raw image bytes in chat | Session only (not written to JSON) | **No** — `has_image` metadata persists |
| Trace events | `logs/trace.jsonl` (append) | **Yes** |
| Prompt content | `prompts/` in git | **Yes** (version-controlled) |
| API keys | `.env` (gitignored) | **Yes** (local machine) |
| Session usage totals | `st.session_state` | **No** |

### Trimming vs visible history

```mermaid
flowchart LR
  visible[Visible turns in UI] --> copy[Deep copy via memory.turns]
  copy --> trim[trimmed_messages budget]
  trim --> modelCtx[Slice sent to model]
  visible -.->|never mutated| visible
```

- **Visible turns** — everything the user sees in the chat window.
- **Model context** — a token-budgeted slice (Advanced → **Context budget**).
- Oldest turns drop first; retained slice always starts on a **user** turn.
- **Under the hood** reports how many turns were trimmed on each receipt.

---

## 9. Externalized prompts anatomy

Prompts live on disk, not in Python strings. Each task family has semver
folders; production pins one version at deploy time.

```
prompts/
├── general_chat/
│   ├── v1.0.0/
│   │   ├── system.md
│   │   ├── user.md
│   │   └── manifest.json
│   └── v1.1.0/          ← pinned
├── expense_classifier/v1.0.0/
├── support_triage/
│   ├── v1.0.0/          ← older version (teaching diff)
│   └── v1.1.0/          ← pinned
└── receipt_extractor/v1.0.0/
```

**Each version folder contains:**

| File | Purpose |
|---|---|
| `system.md` | System prompt — the main teaching artifact |
| `user.md` | User message template with `{placeholder}` variables |
| `manifest.json` | Metadata: id, version, variable names, cache key |

**5-part system prompt skeleton** (see `prompts/general_chat/v1.1.0/system.md`):

1. **Role** — persona and boundaries
2. **Instruction** — what to do this turn
3. **Context** — app/company background the model should assume
4. **Output** — format, tone, length constraints
5. **Constraints** — safety rails, refusal rules, edge cases

Changing a prompt means editing `system.md` in a **new version folder**, then
updating `PINNED_VERSIONS` after review — not editing Python.

---

## 10. Every control maps to a parameter

Nothing on the sidebar is decorative. Each control becomes a named argument
somewhere in `config.py`, `llm.py`, `memory.py`, or the chat loop.

### Users and conversations

| Control | Effect | Module |
|---|---|---|
| User picker | Select active display name → casefolded `user_id` | `memory.py`, `ui/sidebar.py` |
| Conversation picker | Select thread within active user | `memory.py` |
| Clear chat | Wipe turns for active conversation (metadata kept) | `memory.clear_conversation` |

### Task mode

| Control | Effect | Module |
|---|---|---|
| Task mode dropdown | Selects workflow key → prompt bundle + invoke path | `workflows.WORKFLOWS` |

### Model dials

| Control | API / concept | Module |
|---|---|---|
| Provider | `init_chat_model("provider:model")` | `config.py`, `llm.py` |
| Model | Model id within provider registry | `config.py` |
| Reasoning effort | `reasoning_effort` (or omitted when off) | `llm.model_kwargs()` |
| Temperature | `temperature` (omitted for Opus 5 / Sonnet 5) | `llm.model_kwargs()` |
| Max tokens | `max_tokens` | `llm.build_model()` |
| Timeout | `timeout` | `llm.build_model()` |
| Max retries | `max_retries` | `llm.build_model()` |

### Advanced settings (collapsed)

| Control | Effect | Module |
|---|---|---|
| Context budget | Max approximate tokens of history sent to model | `memory.trimmed_messages` |
| Server-side prompt cache | OpenAI explicit cache flag on invoke | `orchestration.cache_invoke_kwargs` |
| Streaming | `model.stream()` vs `.invoke()` for General Chat | `ui/chat.py` |
| Debug content logging | Write prompt/response text to trace JSONL | `tracing.py`, `orchestration.py` |

### Chat area

| Control | Effect | Module |
|---|---|---|
| Attach image strip | Multimodal `HumanMessage` with Base64 data URL | `workflows.build_vision_message` |
| Chat input | User text bound to workflow template variable | `ui/chat.py` |
| Under the hood expander | Receipt lines, run ID, trace stages, reasoning | `llm.Receipt`, `ui/render.py` |

---

## 11. Trace pipeline

Every invoke-path request through `run_traced_workflow` emits a consistent
stage sequence. Stages appear in **Under the hood** and append to
`logs/trace.jsonl`.

```
request.accepted
  → prompt.selected
  → context.trimmed
  → pipeline.built
  → model.started
  → model.completed | model.failed
  → validation.passed | validation.failed
  → receipt.calculated
  → turn.persisted
```

**Privacy defaults:**

- **Debug content logging** is off by default — trace events contain metadata
  only (provider, model, workflow, token counts, trim count).
- When debug is on, `tracing.redact()` strips sensitive fields before write.
- API keys never appear in trace output.

---

## 12. Repository structure

```
capstone_prompt_engineering_control_panel/
├── app.py                      # Streamlit entry shim → prompt_control_panel.main
├── pyproject.toml              # Package definition, dependencies, Ruff config
├── Makefile                    # install | run | test | lint | clean
├── requirements.txt            # Shim: editable install pointer for pip users
├── README.md                   # Student quick start
├── capstone_teaching_guide.md  # Instructor increment walkthrough
│
├── docs/
│   ├── README.md               # Documentation hub (start here for newbies)
│   ├── TASK_EXAMPLES.md        # Example inputs per task mode
│   ├── SYSTEM_SCHEMATIC.md     # ← this document
│   ├── PROJECT_TOOLING.md      # pyproject, Makefile, editable install guide
│   └── API_REFERENCE.md        # Module index + dict shapes (for code readers)
│
├── prompts/                    # Versioned prompt artifacts (the teaching product)
│   ├── general_chat/
│   ├── expense_classifier/
│   ├── support_triage/
│   └── receipt_extractor/
│
├── data/
│   ├── users.json              # Saved display names (gitignored at runtime)
│   └── conversations.json      # Chat turns — written after every message (gitignored)
│
├── logs/
│   └── trace.jsonl             # Runtime trace sink (gitignored)
│
├── src/prompt_control_panel/   # Application package
│   ├── main.py                 # Streamlit page wiring
│   ├── config.py               # Provider/model registry + capability flags
│   ├── llm.py                  # build_model, model_kwargs, Receipt
│   ├── prompts.py              # Loader, PINNED_VERSIONS, LCEL pipelines
│   ├── memory.py               # Users, conversations, context trimming
│   ├── workflows.py            # Four task modes + Pydantic schemas
│   ├── orchestration.py        # Gates, trace hooks, workflow dispatch
│   ├── tracing.py              # JSONL events + redaction
│   ├── paths.py                # PROJECT_ROOT, PROMPTS_ROOT constants
│   └── ui/                     # Streamlit-only layer
│       ├── session.py          # Bootstrap, trace emit helper
│       ├── sidebar.py          # All sidebar widgets → settings dicts
│       ├── chat.py             # Chat loop, attach, request dispatch
│       └── render.py           # Turn bubbles + Under the hood
│
└── tests/                      # Unit tests — no paid API calls (make test)
    ├── test_app.py
    ├── test_config.py
    ├── test_llm.py
    ├── test_memory.py
    ├── test_model_kwargs.py
    ├── test_session.py
    └── test_workflows.py
```

**Folder purposes (one sentence each):**

- **`prompts/`** — versioned prompt files students diff in PRs; not Python code.
- **`src/prompt_control_panel/`** — all runtime logic; importable as a package.
- **`ui/`** — Streamlit widgets only; no direct provider calls.
- **`tests/`** — executable specification; runs without API keys.
- **`docs/`** — project documentation for students and reviewers.
- **`data/`** — local persistence for user names; optional test assets.
- **`logs/`** — append-only trace file created at runtime.

---

## 13. On purpose, not yet

This capstone is a **prompt-engineering lab**, not a production deployment.
Features below are intentionally deferred so later modules have something real
to plug into this same layout.

| Not in this app | Lands in |
|---|---|
| Tools, ReAct, function calling | **Module 4 — Agents** |
| Durable / vector memory | **Module 7 — Memory** |
| Eval harnesses, LLM-as-judge | **Module 10 — Evaluation** |
| Docker, FastAPI, deployment | **Module 12 — Deployment** |
| LangSmith dashboards | **Module 13 — Observability** |

**Also deferred in this capstone:**

- Persona editor UI (prompts edited as files instead)
- Side-by-side compare v1/v2 prompts in the product UI
- Automated eval loop against golden datasets
- LangSmith or third-party trace dashboards

---

## 14. Related documentation

| Document | When to read it |
|---|---|
| [`README.md`](../README.md) | Quick start, first run, feature overview |
| [`docs/README.md`](README.md) | Documentation hub — concepts and FAQ for new users |
| [`docs/TASK_EXAMPLES.md`](TASK_EXAMPLES.md) | Copy-paste inputs and expected outputs per task mode |
| [`docs/PROJECT_TOOLING.md`](PROJECT_TOOLING.md) | `pyproject.toml`, Makefile, editable install |
| [`docs/API_REFERENCE.md`](API_REFERENCE.md) | When you **do** open code — module index, dict shapes |
| [`capstone_teaching_guide.md`](../capstone_teaching_guide.md) | Instructor live-build increments and lesson map |

**Browse docstrings in the terminal:**

```bash
.venv/bin/python -c "from prompt_control_panel.memory import trimmed_messages; help(trimmed_messages)"
```

---

## 15. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `Missing OPENAI_API_KEY` (or Anthropic/Groq) | Key not in environment | Add to `.env`, restart Streamlit |
| Image attach blocked | Wrong task mode or non-vision model | Use General Chat or Receipt Extraction; pick vision model |
| Structured triage blocked | Model lacks structured output (e.g. Haiku, Terra) | Pick Luna, Sonnet, or Opus |
| Conversations vanished after refresh | `data/conversations.json` missing or corrupt | Check file exists; delete to start fresh; watch sidebar warning on load |
| Temperature dial disabled | Opus 5 or Sonnet 5 selected | Expected — API rejects temperature; use reasoning effort instead |
| Tests fail after prompt edit | Manifest or pinned version mismatch | Check `manifest.json` and `PINNED_VERSIONS` |

Run the test suite anytime: `make test` (76+ tests, no API keys required).
