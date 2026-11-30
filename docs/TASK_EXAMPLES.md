# Task mode examples — what to type and what to expect

This guide lists **copy-paste inputs** for each sidebar **Task mode**, the **models**
that work, and **sample outputs** so you can verify the app is behaving correctly.

Placeholders in chat input:

| Task mode | Chat placeholder text | Template variable |
|---|---|---|
| General Chat | `Type a message…` | `{input}` |
| Few-Shot Classification | `Describe an expense…` | `{expense}` |
| Structured Support Triage | `Paste a customer message…` | `{customer_message}` |
| Vision Receipt Extraction | `Optional extraction instruction…` | `{instruction}` |

---

## Quick reference

| Task mode | Text input | Image attach | Recommended model | Output type |
|---|---|---|---|---|
| **General Chat** | Any question or instruction | Optional (vision Q&A) | OpenAI GPT-5.6 Luna, Claude Haiku 4.5 | Plain text |
| **Few-Shot Classification** | One expense description | Not allowed | Any model with API key (Groq free OK) | Single category word |
| **Structured Support Triage** | Customer support message | Not allowed | OpenAI Luna, Claude Sonnet/Opus | JSON (`SupportTicket`) |
| **Vision Receipt Extraction** | Optional instruction | **Required** | OpenAI Luna, Claude Haiku/Sonnet/Opus | JSON (`ReceiptDetails`) |

---

## 1. General Chat

**What it teaches:** LangChain prompt templates, conversation history, optional
multimodal messages (lesson 3.8, 3.8A, 3.13A).

**Pinned prompt:** `prompts/general_chat/v1.1.0/`

**Behavior:**

- Remembers prior turns in the active conversation (subject to context budget)
- Can **stream** tokens when Advanced → **Stream responses** is on
- Accepts an optional image for freeform vision Q&A

### Recommended models

| Provider | Model | Why |
|---|---|---|
| OpenAI | GPT-5.6 Luna | Cheap, vision, streaming, prompt cache |
| Anthropic | Claude Haiku 4.5 | Vision, good for quick Q&A |
| Groq | Qwen 3.8 27B | Free — text only, no image attach |

### Example inputs (text only)

**Concept question:**

```
What is the difference between zero-shot and few-shot prompting?
```

**Capstone-specific:**

```
Where does this app load system prompts from, and why not hard-code them in app.py?
```

**Follow-up (uses history):**

```
Can you give me a one-sentence summary of that?
```

Send the follow-up in the **same conversation** after the first answer — General Chat
includes trimmed history on each turn.

### Example inputs (with image)

1. Select **General Chat**
2. Pick a **vision-capable** model (GPT-5.6 Luna or Claude Haiku 4.5)
3. **Try a sample image** → `sample_checkout_error_screenshot.png` → **Load sample**
4. Type:

```
What text do you see in this screenshot? List any error codes.
```

Or leave the text box empty-ish — the app defaults to `"Describe the attached image."`

**Good test images:** use the bundled samples in `data/assets/`:

| File | Task mode | What to type after loading |
|---|---|---|
| `sample_freshbasket_receipt.png` | Vision Receipt Extraction | *(empty — default instruction)* |
| `sample_checkout_error_screenshot.png` | General Chat + vision model | `What error code is shown?` |

Load them via **Try a sample image** on the Chat page, or open **Docs → Sample images**.

### What a good answer looks like

Plain text, concise paragraphs or bullets. Expand **Under the hood** to see:

- Prompt id `general_chat`, version `v1.1.0`
- Input/output token counts and estimated cost
- Trace stages ending in `turn.persisted`

---

## 2. Few-Shot Classification

**What it teaches:** Zero-shot instruction in the system prompt plus injected
human/AI example pairs before your input (lesson 3.9).

**Pinned prompt:** `prompts/expense_classifier/v1.0.0/`

**Behavior:**

- **No** conversation history — each submit is independent
- Injects three built-in examples before your expense text (see below)
- Returns **exactly one category word** with no explanation

### Built-in few-shot pairs (injected automatically)

You do not type these — the app adds them from `orchestration.DEFAULT_FEW_SHOT`:

| Input (human) | Output (AI) |
|---|---|
| Uber ride to client meeting | Travel |
| Starbucks coffee | Food |
| AWS monthly bill | Bills |

### Valid categories

`Food`, `Travel`, `Shopping`, `Bills`, `Other`

### Recommended models

| Provider | Model | Notes |
|---|---|---|
| Groq | Qwen 3.8 27B | Free — great for this mode |
| OpenAI | GPT-5.6 Luna | Paid, very reliable |
| Anthropic | Claude Haiku 4.5 | Paid |

### Example inputs — try these

| Type this in chat | Expected category | Why |
|---|---|---|
| `Zomato dinner order for team` | Food | Food delivery |
| `Ola ride to airport for conference` | Travel | Ride-share travel |
| `Netflix subscription renewal` | Bills | Recurring subscription |
| `Amazon order — laptop stand` | Shopping | One-time retail |
| `Doctor visit copay` | Other | Healthcare |
| `Shell petrol station — client visit fuel` | Travel | Message mentions client visit |
| `Shell petrol station — personal commute` | Other | Fuel without client context |

### What a good answer looks like

A single word, e.g.:

```
Travel
```

Not:

```
The category is Travel because...
```

If you get prose, try lowering temperature or switching models.

---

## 3. Structured Support Triage

**What it teaches:** Pydantic schemas and JSON-schema structured output (lesson 3.11).

**Pinned prompt:** `prompts/support_triage/v1.1.0/`

**Behavior:**

- **No** history — one ticket per submit
- **No** image attach
- Model must support **structured output** or submission is blocked
- Returns validated JSON matching `SupportTicket`

### Schema (what the model must return)

```json
{
  "category": "billing | technical | account | other",
  "priority": "low | medium | high",
  "summary": "One sentence describing the issue",
  "next_action": "Recommended step for a human agent"
}
```

### Recommended models

| Provider | Model | Structured? |
|---|---|---|
| OpenAI | GPT-5.6 Luna | Yes |
| Anthropic | Claude Sonnet 5 | Yes |
| Anthropic | Claude Opus 5 | Yes |
| Anthropic | Claude Haiku 4.5 | **No** — blocked |
| Groq | Any | **No** — blocked |

### Example inputs — billing

**Duplicate charge (medium priority, ask for second ID):**

```
Hi, I was charged twice for order #SE-88421 on March 3rd. Both charges of
INR 1,299 appear on my card ending 4421. Settlement ID on the first charge
is SET-99102. Please refund the duplicate.
```

**Payment failure PAY-402:**

```
My payment failed with error PAY-402 when checking out. I tried twice with
the same Visa card. Will retrying help?
```

**Large refund escalation:**

```
I need a refund of INR 32,000 for a cancelled bulk order #BULK-7721. The
amount was debited but the order shows cancelled in the app.
```

### Example inputs — technical

```
The ShopEasy app crashes every time I open My Orders on Android 14. I already
cleared cache and reinstalled. Order history never loads.
```

### Example inputs — account

```
Please update my account email from old@example.com to new@example.com.
I can verify identity via OTP on my registered phone.
```

### Example inputs — other / low priority

```
Do you partner with local bakeries for same-day delivery? I'm a small business
owner exploring wholesale options.
```

### What a good answer looks like

Indented JSON in the chat bubble, e.g.:

```json
{
  "category": "billing",
  "priority": "medium",
  "summary": "Customer reports duplicate INR 1,299 charge for order SE-88421 with one settlement ID provided.",
  "next_action": "Ask the customer for the second settlement ID before initiating a refund."
}
```

Expand **Under the hood** — trace should include `validation.completed` on success.

---

## 4. Vision Receipt Extraction

**What it teaches:** Multimodal messages + structured extraction from images (lesson 3.13A).

**Pinned prompt:** `prompts/receipt_extractor/v1.0.0/`

**Behavior:**

- **Image is required** — submission blocked without attach
- Text input is optional; defaults to `"Extract all visible receipt fields."`
- Returns validated JSON matching `ReceiptDetails`
- Model must support **vision** and **structured output**

### Schema (what the model must return)

```json
{
  "merchant": "Store name as printed",
  "receipt_id": "Invoice or bill number",
  "purchase_date": "YYYY-MM-DD when possible",
  "total": 123.45,
  "currency": "INR | USD | EUR"
}
```

### Recommended models

| Provider | Model | Vision + structured? |
|---|---|---|
| OpenAI | GPT-5.6 Luna | Yes |
| Anthropic | Claude Sonnet 5 | Yes |
| Anthropic | Claude Opus 5 | Yes |
| Anthropic | Claude Haiku 4.5 | Vision only — **structured blocked** |
| Groq | Any | **No vision** — blocked |

### How to run

1. Select **Vision Receipt Extraction** in the sidebar
2. Pick **GPT-5.6 Luna** (or Claude Sonnet/Opus)
3. Load **`sample_freshbasket_receipt.png`** via **Try a sample image**, or upload your own receipt
4. Optional text:

```
Extract all visible receipt fields.
```

Or leave the chat box empty and press Enter — the app fills the default instruction.

### Example optional instructions

```
Focus on the grand total and GSTIN if visible.
```

```
The receipt_id may be near the top — use UNKNOWN only if no ID is printed.
```

### What a good answer looks like

```json
{
  "merchant": "FreshBasket",
  "receipt_id": "RCP-88421",
  "purchase_date": "2026-03-03",
  "total": 847.50,
  "currency": "INR"
}
```

Values should match the **FreshBasket** sample receipt when using
`sample_freshbasket_receipt.png` (merchant, RCP-88421, 2026-03-03, 847.50 INR).

---

## Image attach rules (all modes)

| Situation | Result |
|---|---|
| Image + **General Chat** + vision model | Multimodal Q&A |
| Image + **Receipt Extraction** + vision + structured model | Structured JSON |
| Image + **Few-Shot Classification** | Blocked — switch mode or remove image |
| Image + **Structured Support Triage** | Blocked — switch mode or remove image |
| **Receipt Extraction** without image | Blocked — attach first |
| Image + non-vision model (e.g. Groq) | Blocked — pick Luna or Claude |

---

## Model capability matrix (from `config.py`)

Use this when a task is blocked and you are not sure which model to pick.

| Model | Vision | Structured | Prompt cache | Free |
|---|---|---|---|---|
| OpenAI GPT-5.6 Luna | Yes | Yes | Yes | No |
| OpenAI GPT-5.6 Terra | No | No | No | No |
| OpenAI GPT-5.6 Sol | No | No | No | No |
| Claude Haiku 4.5 | Yes | No | No | No |
| Claude Sonnet 5 | Yes | Yes | No | No |
| Claude Opus 5 | Yes | Yes | No | No |
| Groq Qwen / gpt-oss | No | No | No | Yes |

---

## Suggested learning path (try in order)

1. **General Chat** on Groq (free) — ask what few-shot prompting means
2. **Few-Shot Classification** on Groq — classify `Uber ride to client meeting`
3. Switch provider to OpenAI, **Structured Support Triage** — paste the duplicate charge example
4. **General Chat** on Luna — load `sample_checkout_error_screenshot.png`, ask about PAY-402
5. **Vision Receipt Extraction** on Luna — load `sample_freshbasket_receipt.png`
6. Enable **Server-side prompt cache** (Luna only), send two General Chat turns — compare
   cached input tokens in **Under the hood**
7. Lower **Context budget** to 256, continue General Chat — check trimmed turn count on receipt

---

## Troubleshooting examples

| Symptom | Likely cause | Fix |
|---|---|---|
| `Missing OPENAI_API_KEY` | No key in `.env` | Add key, restart `make run` |
| Chat disabled for triage | Haiku or Groq selected | Use Luna, Sonnet, or Opus |
| Chat disabled with image on triage | Wrong task mode | Switch to General Chat or Receipt Extraction |
| Receipt mode blocked | No image attached | Use attach strip first |
| Empty streamed answer | Reasoning used all tokens | Raise max tokens or lower reasoning effort |
| Category comes back as a sentence | Model ignored format | Retry or lower temperature |

See also [`../README.md`](../README.md) and [`SYSTEM_SCHEMATIC.md`](SYSTEM_SCHEMATIC.md) §15.
