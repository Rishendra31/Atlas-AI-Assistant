# Documentation — Prompt Engineering Chatbot

Welcome. This folder is the **full documentation set** for the Module 03 capstone.
You do not need to read every file before your first run — use the paths below based
on where you are in the learning journey.

---

## Start here (new to the project?)

| If you want to… | Read this |
|---|---|
| Install and run the app in 5 minutes | [`../README.md`](../README.md) |
| Understand what the app does without opening code | [`SYSTEM_SCHEMATIC.md`](SYSTEM_SCHEMATIC.md) |
| Try example inputs for each task mode | [`TASK_EXAMPLES.md`](TASK_EXAMPLES.md) |
| Learn `pyproject.toml`, Makefile, editable installs | [`PROJECT_TOOLING.md`](PROJECT_TOOLING.md) |
| Look up functions and data shapes when reading code | [`API_REFERENCE.md`](API_REFERENCE.md) |
| Follow the instructor live-build walkthrough | [`../capstone_teaching_guide.md`](../capstone_teaching_guide.md) |

**Recommended first-time path:**

1. [`../README.md`](../README.md) — install, add API keys, run the app
2. [`TASK_EXAMPLES.md`](TASK_EXAMPLES.md) — copy-paste inputs for each sidebar task mode
3. [`SYSTEM_SCHEMATIC.md`](SYSTEM_SCHEMATIC.md) — architecture, user journeys, how pieces connect
4. Open `prompts/*/system.md` in your editor — see real production-style prompts

---

## What this app is (30-second version)

This is a **Streamlit chat app** that teaches prompt engineering by making every
important concept visible:

- **External prompts** live in `prompts/` as versioned files — not hard-coded in Python
- **Four task modes** in the sidebar demonstrate different prompting patterns
- **Model dials** (temperature, reasoning, max tokens) from Module 02 still work
- **Under the hood** beneath each answer shows token usage, cost estimate, and trace stages
- **Per-user conversations** persist locally in `data/conversations.json`

You type in the chat box, pick settings in the sidebar, and inspect what happened
after each answer.

---

## Core concepts (plain language)

### Task mode

The sidebar **Task mode** dropdown selects *which workflow* runs when you press Enter.
Each mode uses a different system prompt, different model requirements, and sometimes
a different output format (plain text vs JSON).

See [`TASK_EXAMPLES.md`](TASK_EXAMPLES.md) for copy-paste inputs per mode.

### Externalized prompts

Instead of embedding long instructions in Python, each task reads from disk:

```
prompts/{task_name}/{version}/system.md   ← what the model should be
prompts/{task_name}/{version}/user.md     ← how your chat input is wrapped
```

The app loads a **pinned** version from `PINNED_VERSIONS` in `prompts.py` — it never
silently picks the newest folder. Production teams review prompt changes in PRs before
updating the pin.

### Few-shot vs zero-shot

- **Zero-shot:** the model gets instructions only — no example input/output pairs
- **Few-shot:** the model also sees approved example pairs before your input

Only **Few-Shot Classification** injects built-in example pairs. The other modes are
zero-shot unless their `system.md` contains examples.

### Structured output

Some tasks force the model to return **valid JSON** matching a Pydantic schema:

- **Structured Support Triage** → `SupportTicket` (category, priority, summary, next_action)
- **Vision Receipt Extraction** → `ReceiptDetails` (merchant, receipt_id, date, total, currency)

These require a model with the **structured** capability flag in `config.py`.

### Vision / image attach

Above the chat input, use **Attach image (optional)** or **Try a sample image**
(files in `data/assets/`). Only **General Chat** and **Vision Receipt Extraction**
accept images. Other modes block submission if an image is attached.

Open the in-app **Docs → Sample images** tab to preview bundled images and copy
suggested prompts.

### Context trimming

**Advanced settings → Context budget** limits how much conversation history is *sent to the
model*. The chat UI still shows every turn — trimming only affects the API payload and is
reported on the receipt under **Under the hood**.

### Tracing

Every request emits metadata-only events to `logs/trace.jsonl`. Expand **Under the hood**
to see the stage list (`request.accepted`, `model.completed`, etc.). Enable **Debug content
logging** only when teaching — it writes prompt/response text to disk.

---

## Document map

| File | Audience | Contents |
|---|---|---|
| [`../README.md`](../README.md) | Students | Quick start, feature overview, troubleshooting |
| **Docs tab in the app** | Students | In-browser guides + sample image previews |
| [`TASK_EXAMPLES.md`](TASK_EXAMPLES.md) | Students | Example inputs, expected outputs, model picks |
| [`SYSTEM_SCHEMATIC.md`](SYSTEM_SCHEMATIC.md) | Students + reviewers | Architecture, diagrams, user journeys, gates |
| [`PROJECT_TOOLING.md`](PROJECT_TOOLING.md) | Students new to Python packaging | `pyproject.toml`, Makefile, editable install |
| [`API_REFERENCE.md`](API_REFERENCE.md) | Code readers | Module index, dict shapes, request path |
| [`../capstone_teaching_guide.md`](../capstone_teaching_guide.md) | Instructors | Live-build increments, lesson map, checkpoints |

**PDF export:** [`Prompt Engineering Chatbot — System Schematic.pdf`](../Prompt%20Engineering%20Chatbot%20%E2%80%94%20System%20Schematic.pdf)
(regenerate with `make schematic-pdf`).

---

## Sidebar controls cheat sheet

| Section | What it controls |
|---|---|
| **Users & conversations** | Who you are chatting as; which thread; clear or start new |
| **Task mode** | Which of the four workflows runs (see TASK_EXAMPLES) |
| **Model controls** | Provider, model, reasoning effort, temperature, token limits |
| **Advanced settings** | Context budget, prompt cache, streaming, debug logging |
| **Usage summary** | Estimated spend for this conversation and browser session |

---

## Where data lives

| Path | What it stores | Committed to git? |
|---|---|---|
| `prompts/` | Versioned system and user prompt files | Yes |
| `data/users.json` | Saved display names | No (gitignored at runtime) |
| `data/conversations.json` | Chat turns after each message | No (gitignored at runtime) |
| `logs/trace.jsonl` | Metadata-only trace events | No (gitignored at runtime) |
| `.env` | API keys | Never commit |

Image bytes are **not** stored in JSON — only `has_image: true` metadata persists.

---

## Common questions

**Which API key do I need?**
At least one of `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `GROQ_API_KEY` in `.env`.
Groq is free but text-only — no structured output or receipt extraction.

**Why is chat disabled?**
Check the sidebar caption. Common blocks: missing API key, wrong task mode for an
attached image, or a model that lacks vision/structured support for the selected task.

**Why does temperature not work?**
Some models (Claude Opus 5, Sonnet 5) reject temperature at the API. Reasoning models
also disable temperature while reasoning effort is on.

**Can I edit prompts without changing Python?**
Yes — edit `prompts/{task}/vX.Y.Z/system.md`, or add a new version folder and update
`PINNED_VERSIONS` in `prompts.py` after review.

**Where is the code?**
All runtime logic is under `src/prompt_control_panel/`. Start at `main.py` for page
wiring, `ui/chat.py` for the chat loop, `workflows.py` for task modes.

---

## Next steps after this capstone

| Not in this app | Taught in |
|---|---|
| Tools, ReAct, function calling | Module 4 — Agents |
| Vector / durable memory | Module 7 — Memory |
| Eval harnesses | Module 10 — Evaluation |
| Deployment | Module 12 — Deployment |
| LangSmith dashboards | Module 13 — Observability |

The same chat shell and trace seams you built here are where those features plug in.
