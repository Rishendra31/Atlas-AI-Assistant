# Capstone — Build the Prompt Engineering Chatbot

| Detail | Info |
|---|---|
| **Video** | Module 03 Capstone (3.18) — Prompt Engineering Chatbot |
| **Type** | Project walkthrough — *what & why* first, then live build |
| **Length** | ~12–15 min overview (this guide) · build ~45–60 min across increments |
| **Goal** | Upgrade the Module 02 LLM Control Panel into one chat-first prompt-engineering app that connects every major Module 03 concept. |
| **Stack** | Streamlit + LangChain (templates, LCEL, structured output) + Pydantic + OpenAI / Anthropic / Groq |
| **Prerequisites** | Module 02 capstone · Lessons 3.8–3.17 (see cross-references below) |

> 📝 🎙️ = on-camera script · 🖥️ = screen · 🧠 = callback to an earlier lesson

---

## Where we are — why this capstone exists

Module 02 gave you a **control panel** — every model dial on screen. Module 03
taught you how to **engineer prompts**: templates, history, few-shot examples,
reasoning, structured output, vision, versioning, and caching.

🎙️ *"Today we don't throw away the control panel. We copy it, keep every dial
that still matters, and wire in the prompt-engineering concepts you've been
learning — in the order you'd actually build them in production."*

The Module 02 project stays frozen as the **before** snapshot. Everything in
this guide modifies the Module 03 copy only.

### Build-on-each-other map

| Step | You control… | Where it lives |
|---|---|---|
| Module 02 | The **model** (dials, receipt) | `Module_02/capstone_llm_control_panel/` |
| Module 03 | What the model **knows** (prompts) | `prompts/*/system.md` |
| Module 03 | What the model **sees** (images) | Chat attach strip → multimodal `HumanMessage` |
| Module 04 (next) | What the model can **do** (tools) | Same chat shell — tools plug in here |

---

## Teaching increments

Each increment below follows the same shape: the **failure** that motivates the
change, the **files** to open, the **UI behavior** to demonstrate on camera, the
**Module 03 lesson** it reinforces, and one **checkpoint question** for
students.

---

### Increment 1 — Copy and run the Module 02 baseline

| | |
|---|---|
| **Failure** | Students open Module 03 and see an empty folder — no familiar starting point. |
| **Files** | `content/Module_02/capstone_llm_control_panel/` (read-only reference) → copy into `content/Module_03/capstone_prompt_engineering_control_panel/` |
| **UI demo** | Run `make install && make run` (or `streamlit run app.py`). Show provider/model dials, chat, and the Module 02 receipt. Confirm Module 02 originals are untouched. |
| **Lesson** | **Module 02** recap (2.5 models, 2.1 cost) — the baseline that **3.18** upgrades into the integrated capstone |
| **Checkpoint** | *What is the one file that lists every provider, model, and price?* → `src/prompt_control_panel/config.py` |

---

### Increment 2 — LangChain templates and LCEL pipelines

| | |
|---|---|
| **Failure** | Prompts are hard-coded strings inside `app.py`. Changing a system role requires editing UI code; there is no reusable pipeline. |
| **Files** | `src/prompt_control_panel/prompts.py`, `prompts/general_chat/v1.1.0/system.md` |
| **UI demo** | Switch to **General Chat** and send a message. Open `prompts/general_chat/v1.1.0/system.md` on screen — show the full **5-part skeleton** (Role · Instruction · Context · Output). Point out that `prompts.py` reads this file; nothing is hard-coded in the UI. Expand **Under the hood** for prompt ID/version. |
| **Lesson** | **3.8** — Prompt Templates and LCEL |
| **Checkpoint** | *Why load prompts from files instead of f-strings in `app.py`?* → separation of prompt content from UI; versionable artifacts |

---

### Increment 3 — Zero-shot and built-in few-shot prompting

| | |
|---|---|
| **Failure** | A zero-shot instruction may not make a custom label boundary obvious enough. |
| **Files** | `app.py` (`DEFAULT_FEW_SHOT`, `examples_for_workflow`), `prompts.py` (`build_chat_prompt`) |
| **UI demo** | Explain that General Chat sends its instruction and current input without example pairs: zero-shot. Then select **Few-Shot Classification** and classify an expense. Open `DEFAULT_FEW_SHOT` to show the approved human/AI pairs injected before the current input. The simplified product does not expose an examples editor. |
| **Lesson** | **3.9** — zero-shot vs few-shot prompting |
| **Checkpoint** | *Which task injects example pairs?* → Few-Shot Classification. The other task prompts remain zero-shot unless their pinned external prompt text contains examples. |

---

### Increment 4 — Simulated users and context trimming

| | |
|---|---|
| **Failure** | One shared chat history — switching "users" would leak messages; resending the full history blows the context window and cost. |
| **Files** | `memory.py`, `app.py` (Users & conversations sidebar, context budget slider) |
| **UI demo** | Chat as **Balaji**, send three messages. Open `data/conversations.json` on screen — show turns appending after each message. Save and switch to **Maya** — history is empty. Switch back to Balaji — history returns from disk. Lower **Context budget** under **Advanced settings** to 256, send another message — UI still shows all turns; **Under the hood** reports trimmed turns. Explain that `data/users.json` saves names while `data/conversations.json` saves threads (image bytes excluded). |
| **Lesson** | **3.8A** — conversation history, per-user dictionaries, `MessagesPlaceholder`, transient context trimming |
| **Checkpoint** | *Does trimming delete turns from the chat UI?* → No — only the model-context copy is trimmed |

---

### Increment 5 — Structured triage and vision receipt extraction

| | |
|---|---|
| **Failure** | Free-text replies cannot drive downstream routing; receipt data typed manually is error-prone. |
| **Files** | `src/prompt_control_panel/workflows.py`, `src/prompt_control_panel/ui/chat.py` |
| **UI demo** | **Structured Support Triage** on OpenAI `gpt-5.6-luna` — paste a ShopEasy message, show validated Pydantic fields. Load `sample_checkout_error_screenshot.png` in **General Chat** (vision model) — show thumbnail and multimodal answer. Switch to **Receipt Extraction**, load `sample_freshbasket_receipt.png` — structured JSON. Try triage on Anthropic Haiku — blocked before any API call. Point students to the in-app **Docs** page. |
| **Lesson** | **3.11** — Pydantic structured support triage · **3.13A** — images in chat via attach strip + structured receipt extraction |
| **Checkpoint** | *Where does the system prompt for triage live?* → `prompts/support_triage/v1.1.0/system.md`, loaded by `prompts.py` |

---

### Increment 6 — Pinned externalized prompts

| | |
|---|---|
| **Failure** | Loading “latest” at runtime makes behavior change when someone adds a folder, while a version picker makes the final chatbot feel like an engineering dashboard. |
| **Files** | `prompts.py` (`PINNED_VERSIONS`, `load_pinned_prompt`), `prompts/support_triage/v1.0.0/` and `v1.1.0/` |
| **UI demo** | Show both externalized support-triage bundles, then show that `PINNED_VERSIONS` selects one approved version with no UI picker. Send a triage request and expand **Under the hood** to confirm the pinned version in the receipt. |
| **Lesson** | **3.15** — pinned externalized prompts: prompt history remains auditable while the product UI stays simple |
| **Checkpoint** | *Why not automatically load the newest folder?* → A new artifact must not silently change production behavior; update the explicit pin after review. |

---

### Increment 7 — Capability-aware server-side prompt caching

| | |
|---|---|
| **Failure** | Repeated identical system prompts re-bill full input tokens; students might think a local dict cache is the same as provider caching. |
| **Files** | `config.py` (`cache` flag), `llm.py` (`cache_invoke_kwargs`), `app.py` (cache toggle) |
| **UI demo** | Select OpenAI `gpt-5.6-luna`, enable **Server-side prompt cache**, send two general-chat turns with the same system prompt. Receipt shows **cached input tokens** on the second call. Switch to a model without cache support — toggle is disabled with explanation. |
| **Lesson** | **3.17** — server-side prompt caching |
| **Checkpoint** | *Is the app using a local response cache?* → No — only provider-reported cache metadata on supported models |

---

### Increment 8 — Reasoning tokens and cumulative estimated costs

| | |
|---|---|
| **Failure** | Module 02 showed one receipt per call but not reasoning-token billing or cumulative conversation/session totals. Persistent diagnostics also distract from the answer. |
| **Files** | `llm.py` (`make_receipt`, `sum_receipts`), `app.py` (`Under the hood`, reasoning effort dial, `Usage summary`) |
| **UI demo** | Enable **Reasoning effort** on a capable model. Send three turns: answers stay clean. Expand **Under the hood** on one answer to show reasoning tokens billed as output, then open the collapsed **Usage summary** for conversation/session totals. Show `unavailable` when usage metadata is missing. |
| **Lesson** | **3.10** — reasoning prompting and reasoning-token/cost behavior |
| **Checkpoint** | *Does a failed API call add to session estimated total?* → No — only successful billed turns count |

---

### Increment 9 — Safe local stage tracing

| | |
|---|---|
| **Failure** | When a request fails mid-pipeline, there is no correlated audit trail — debugging means guessing which stage broke. |
| **Files** | `tracing.py`, `app.py` (`run_traced_workflow`, `Under the hood`), `logs/sample_trace.jsonl` |
| **UI demo** | Send a successful chat turn and expand **Under the hood** — show correlated stage names and one `run_id`. Open `logs/trace.jsonl` — metadata-only by default. Toggle **Debug content logging** under **Advanced settings** — the warning appears; show the redacted prompt snapshot in the file. |
| **Lesson** | **3.18** — integrated capstone and the **Under the hood** local-trace seam |
| **Checkpoint** | *What is logged by default — full prompts or metadata-only?* → Metadata-only; content requires explicit debug opt-in |

---

### Increment 10 — Boundaries recap and look ahead

| | |
|---|---|
| **Failure** | Students assume this app is production-ready multi-tenant SaaS with agents, durable memory, and deployment built in. |
| **Files** | `README.md` (deferred features table), `data/conversations.json`, `memory.py` |
| **UI demo** | Refresh the browser — both saved names and chat turns reload from disk. Open `data/conversations.json` to show the persisted document. Walk the sidebar and name what is **in scope** (prompt engineering, JSON-file persistence as a DB stand-in) vs **deferred** (agents, vector memory, eval harness, deployment, LangSmith). |
| **Lesson** | **3.18** — capstone recap, trace seam, and intentional module boundaries |
| **Checkpoint** | *Where will autonomous tool-using agents be taught?* → Module 4 |

---

## Module 03 lesson map

| Lesson | Concept in this app |
|---|---|
| **3.8** | Prompt Templates and LCEL in `prompts.py` |
| **3.8A** | Per-user conversation isolation, `MessagesPlaceholder`, JSON persistence in `memory.py`, transient context trimming |
| **3.9** | Zero-shot vs few-shot classification workflow |
| **3.10** | Reasoning effort dial, reasoning tokens, and cost behavior in receipts |
| **3.11** | Pydantic structured support triage |
| **3.13A** | Vision receipt extraction from images/screenshots |
| **3.15** | Pinned external prompts with auditable version folders and no UI picker |
| **3.17** | Server-side prompt caching via capability gates |
| **3.18** | Integrated capstone, metadata-only tracing, and module boundaries |

---

## Bridges to later modules

| Future module | What this capstone prepares | What gets added later |
|---|---|---|
| **Module 4 — Agents** | Clean workflow functions and traced request path | Tools, ReAct loops, autonomous multi-step agents |
| **Module 7 — Memory** | JSON-file persistence + visible vs trimmed context | Vector DB, summarization, semantic/episodic memory at scale |
| **Module 10 — Evaluation** | Pinned prompt bundles provide stable evaluation candidates | Golden sets, metrics, LLM-as-judge harnesses |
| **Module 12 — Deployment** | Local Streamlit teaching app | Hosting, secrets management, scaling, CI/CD |
| **Module 13 — LangSmith** | JSONL trace sink + redaction seam in `tracing.py` | Native LangSmith callbacks, dashboards, production observability |

🎙️ *Close:* "You now have a chatbot that makes prompt engineering visible on
demand — pinned prompts, honest capability gates, real cache metadata, and safe traces.
The same seams you built today are where agents, memory, evaluation, deployment,
and LangSmith plug in next."

---

## Files (final project)

```
capstone_prompt_engineering_control_panel/
├── capstone_teaching_guide.md   ← you are here
├── README.md                    # student setup + troubleshooting
├── docs/README.md               # documentation hub for new users
├── docs/TASK_EXAMPLES.md        # example inputs per task mode
├── pyproject.toml               # package + dev dependencies
├── Makefile                     # install | run | test | lint
├── app.py                       # Streamlit entry shim
├── prompts/                     # versioned system.md + user.md (open these in PRs)
├── data/
│   ├── users.json               # saved display names (gitignored)
│   └── conversations.json       # persisted chat turns after each message (gitignored)
├── src/prompt_control_panel/
│   ├── main.py                  # page wiring
│   ├── config.py                # registry + capabilities
│   ├── llm.py                   # models + receipts + cache kwargs
│   ├── prompts.py               # loader + LCEL
│   ├── memory.py                # users + JSON persistence + trimming + image turns
│   ├── workflows.py             # four task modes
│   ├── tracing.py               # events + redaction
│   ├── orchestration.py         # traced request path
│   └── ui/                      # sidebar, chat (attach strip), render
├── logs/
│   ├── trace.jsonl              # runtime (gitignored)
│   └── sample_trace.jsonl       # safe sample
├── tests/
├── .env.example
└── requirements.txt             # legacy; prefer pyproject.toml + make install
```

---

## Verification checklist (instructor)

Run from the repo root with the course virtualenv:

```bash
python -m unittest discover \
  -s content/Module_03/capstone_prompt_engineering_control_panel/tests -v
python -m unittest \
  content.Module_03._test_3_18_capstone_contract \
  content.Module_03._test_3_13a_artifacts \
  content.Module_03._test_3_11_artifacts \
  content.Module_03._test_3_10_artifacts \
  content.Module_03._test_3_9_artifacts
python -m py_compile content/Module_03/capstone_prompt_engineering_control_panel/*.py
```

Confirm Module 02 baseline hashes still pass:

```bash
python -m unittest \
  content.Module_03.capstone_prompt_engineering_control_panel.tests.test_app.ProjectShapeTests.test_original_module_02_files_remain_unchanged -v
```

Optional live smoke (requires API keys, may incur cost): one chat turn on Groq
(free), one structured triage on OpenAI `gpt-5.6-luna`, one vision receipt with
cache enabled.

Launch command for demos:

```bash
streamlit run app.py
```
