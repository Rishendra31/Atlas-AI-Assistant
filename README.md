# Prompt Engineering Chatbot

A Streamlit-based chatbot application demonstrating prompt engineering techniques, multi-provider LLM integration, structured outputs, multimodal processing, conversation management, and execution tracing.

## Overview

The application provides an interactive interface for experimenting with different prompt-engineering workflows. Users can select a task, choose an LLM provider and model, configure generation settings, and inspect usage information for model calls.

It supports four workflows:

1. **General Chat** – Conversational interaction with persistent conversation history.
2. **Few-Shot Classification** – Classifies user input using examples included in the prompt.
3. **Structured Support Triage** – Processes support requests and produces structured results using Pydantic.
4. **Vision Receipt Extraction** – Extracts structured information from receipt images using a vision-capable model.

## Key Features

### Multiple LLM Providers

Supports model configuration for:

- OpenAI
- Anthropic
- Groq

Users can select a provider and model through the sidebar. API credentials are loaded from environment variables.

### Prompt Engineering Workflows

Each workflow uses a dedicated prompt template. The application supports:

- System and user prompt templates.
- Few-shot examples for classification.
- Structured output instructions.
- Multimodal prompts containing text and images.
- Version-controlled prompt bundles.

### Externalized Prompt Management

Prompts are stored separately from application code.

Each prompt bundle contains:

- `manifest.json` – Prompt metadata and version information.
- `system.md` – System instructions.
- `user.md` – User prompt template.

The application validates prompt metadata and loads explicitly pinned versions rather than automatically selecting the latest version.

Current prompt versions:

| Workflow | Prompt version |
|---|---|
| General Chat | `v1.1.0` |
| Few-Shot Classification | `v1.0.0` |
| Structured Support Triage | `v1.1.0` |
| Vision Receipt Extraction | `v1.0.0` |

### Structured Outputs

The application uses Pydantic models to validate structured responses.

- **SupportTicket:** Category, priority, summary, and next action.
- **ReceiptDetails:** Merchant, receipt ID, purchase date, total, and currency.

Unexpected fields are rejected by the configured schemas.

### Image Processing

Users can upload PNG and JPEG images for supported workflows.

Images are converted into multimodal messages containing text and image content.

Image bytes are held in session state and are not persisted in conversation JSON files. Reloaded conversations retain image metadata, allowing the interface to indicate that an image was previously attached.

### Conversation Management

The application supports:

- Multiple users.
- Multiple conversations per user.
- Creating and clearing conversations.
- Persistent conversation history.
- Saving user names and conversations as JSON files.

Data is stored in:

- `data/users.json`
- `data/conversations.json`

Conversation updates are written to disk as they occur.

### Context Management

The application uses LangChain's message-trimming functionality to manage conversation context within a configurable token budget.

Trimming uses an approximate token counter and preserves recent conversation messages.

The trimmed history is sent to the model in the General Chat workflow. Other workflows calculate trimming information for usage receipts and tracing.

### Model Configuration

The sidebar provides controls for:

- Provider and model selection.
- Temperature, where supported.
- Reasoning effort, where supported.
- Maximum output tokens.
- Request timeout.
- Maximum retries.

Unsupported controls are disabled based on the selected model's capabilities.

### Usage Receipts and Cost Estimation

The application records usage information for model calls, including:

- Input and output tokens.
- Reasoning tokens, when reported.
- Cache read and creation tokens, when reported.
- Estimated model cost.
- Request latency.
- Prompt ID and version.
- Context-retention information.
- Task mode and delivery mode.

Cost calculations use configurable model pricing rates. These are estimates, not guaranteed provider billing amounts. Usage information depends on what the provider reports.

### Execution Tracing

The application records execution events to help inspect workflow behavior.

Trace information includes events such as:

- Request accepted.
- Prompt selected.
- Context trimmed.
- Pipeline built.
- Model started and completed.
- Receipt calculated.
- Conversation persisted.
- Model failure.

Trace events are written to `logs/trace.jsonl`.

By default, tracing records metadata rather than full prompt and response content. An optional debug setting enables content logging. Sensitive-looking credentials are redacted, but debug logging should still be used carefully because it can store conversation content locally.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Application implementation |
| Streamlit | User interface |
| LangChain | LLM integration and message handling |
| LangChain OpenAI | OpenAI model integration |
| LangChain Anthropic | Anthropic model integration |
| LangChain Groq | Groq model integration |
| Pydantic | Structured output validation |
| python-dotenv | Environment variable loading |
| Ruff | Code linting |
| unittest / pytest | Automated testing |

## Project Structure

```text
prompt-control-panel/
│
├── app.py
├── Makefile
├── pyproject.toml
├── requirements.txt
├── .env.example
├── .gitignore
│
├── data/
│   ├── users.json
│   ├── conversations.json
│   └── assets/
│
├── prompts/
│   ├── general_chat/
│   ├── expense_classifier/
│   ├── support_triage/
│   └── receipt_extractor/
│
├── scripts/
│
├── src/
│   └── prompt_control_panel/
│       ├── config.py
│       ├── llm.py
│       ├── memory.py
│       ├── orchestration.py
│       ├── paths.py
│       ├── prompts.py
│       ├── tracing.py
│       ├── workflows.py
│       │
│       └── ui/
│           ├── chat.py
│           ├── session.py
│           └── sidebar.py
│
└── tests/
    ├── test_app.py
    ├── test_config.py
    ├── test_llm.py
    ├── test_memory.py
    ├── test_model_kwargs.py
    ├── test_prompts.py
    ├── test_session.py
    ├── test_tracing.py
    └── test_workflows.py
```

## Setup and Installation

### Prerequisites

- Python 3.10 or newer.
- API key for at least one supported LLM provider.

### 1. Clone the repository

```bash
git clone <repository-url>
cd prompt-control-panel
```

### 2. Create a virtual environment

**Windows PowerShell:**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

### 4. Configure environment variables

Create a `.env` file in the project root using `.env.example` as a starting point.

Add the API key for the provider you intend to use:

```env
OPENAI_API_KEY=your_openai_api_key
ANTHROPIC_API_KEY=your_anthropic_api_key
GROQ_API_KEY=your_groq_api_key
```

Keep your actual `.env` file private. Do not commit API keys to version control.

### 5. Run the application

```bash
python -m streamlit run app.py
```

Streamlit will display the local application URL in the terminal.

## Running Tests

Run the automated test suite with:

```bash
python -m pytest -q
```

Alternatively, use the Makefile test target:

```bash
make test
```

The test suite covers application structure, configuration, model behavior, conversation persistence, prompt loading, tracing, sessions, and workflows.

### Test status

The full test suite currently reports 79 passed and 1 skipped.
The skipped test checks the original project directory, which may
not be available in every environment.

## Important Implementation Notes

- Prompt versions are explicitly pinned in the application.
- Model capabilities determine which generation settings are available.
- Cost values are estimates based on configurable pricing.
- Provider usage metadata may not include every token category.
- Image bytes are not retained in persisted conversation history.
- Debug tracing can store prompt and response content locally.
- General Chat uses trimmed conversation history; other workflows calculate context-trimming information but do not send that trimmed history as conversation context.