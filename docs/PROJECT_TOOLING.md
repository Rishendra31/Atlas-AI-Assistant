# Project tooling — `pyproject.toml`, Makefile, and layout

This document explains **how this capstone is packaged and run**. Module 02 used
a flat folder with `requirements.txt` and a single `app.py`. Module 03 introduces
patterns you will see in production Python repos: an installable package under
`src/`, a `pyproject.toml` manifest, and a `Makefile` for repeatable commands.

**Official references (read these for the full specs):**

| Topic | Link |
|---|---|
| `pyproject.toml` standard (PEP 621) | https://packaging.python.org/en/latest/specifications/pyproject-toml/ |
| Build system (PEP 518) | https://peps.python.org/pep-0518/ |
| Setuptools + `pyproject.toml` | https://setuptools.pypa.io/en/latest/userguide/pyproject_config.html |
| Pip editable installs (`-e`) | https://pip.pypa.io/en/stable/topics/local-project-installs/#editable-installs |
| Pip optional dependencies (`[extra]`) | https://pip.pypa.io/en/stable/topics/dependency-resolution/#extras |
| Python virtual environments | https://docs.python.org/3/library/venv.html |
| Ruff linter configuration | https://docs.astral.sh/ruff/configuration/ |
| Ruff rule sets (`E`, `F`, `I`, `W`) | https://docs.astral.sh/ruff/rules/ |
| GNU Make manual | https://www.gnu.org/software/make/manual/make.html |
| Streamlit run command | https://docs.streamlit.io/develop/concepts/architecture/run-your-app |
| LangChain install overview | https://python.langchain.com/docs/how_to/installation/ |

---

## Big picture: three files, three jobs

```
┌─────────────────────┐     ┌──────────────────┐     ┌─────────────────────┐
│   pyproject.toml    │     │     Makefile      │     │  requirements.txt   │
│  WHAT the project   │     │  HOW you run      │     │  Legacy shortcut    │
│  is + deps + tools  │     │  common tasks     │     │  → points at above  │
└─────────────────────┘     └──────────────────┘     └─────────────────────┘
         ▲                           │
         │                           │
         └──── pip / ruff read ──────┘
```

| File | Source of truth for… |
|---|---|
| **`pyproject.toml`** | Package name, version, Python version, runtime dependencies, dev extras, Ruff config, `src/` layout |
| **`Makefile`** | Short commands: `install`, `run`, `test`, `lint`, `clean` |
| **`requirements.txt`** | One-line shim: `-e ".[dev]"` for anyone still using `pip install -r requirements.txt` |

**Prefer `make install`** — it reads `pyproject.toml` automatically.

---

## `pyproject.toml` — section by section

Full file lives at the project root. Below is what each block does in *this*
capstone.

### `[build-system]` — how pip builds the package

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"
```

When you run `pip install -e .`, pip needs a **build backend** to turn this
directory into an installable Python package. Here we use **setuptools** (the
most common choice for application projects).

- **`requires`** — build tools pip installs temporarily to perform the install.
- **`build-backend`** — which setuptools API handles the build.

**Learn more:** [PEP 518 – Specifying pyproject.toml build dependencies](https://peps.python.org/pep-0518/)

---

### `[project]` — package metadata and runtime dependencies

```toml
[project]
name = "prompt-control-panel"
version = "0.3.0"
description = "Module 03 capstone — …"
readme = "README.md"
requires-python = ">=3.10"
dependencies = [
    "streamlit>=1.40",
    "langchain>=1.0",
    "langchain-openai>=1.4.1",
    "langchain-anthropic>=1.5.3",
    "langchain-groq>=0.3",
    "pydantic>=2.7",
    "python-dotenv>=1.0",
]
```

| Field | Purpose in this capstone |
|---|---|
| `name` | Package name on pip’s index *if you published it*; also used internally by setuptools |
| `version` | Semver for the capstone (`0.3.0` = Module 03) |
| `description` / `readme` | Metadata shown on PyPI / in tooling |
| `requires-python` | Blocks install on Python &lt; 3.10 |
| `dependencies` | **Runtime** libraries every user needs to run the app |

**Version pins (`>=`):** a minimum version, not an exact lock. Good for teaching
repos; production teams often add a `uv.lock` or `requirements-lock.txt` later
(Module 12 deployment).

**Learn more:** [PEP 621 – Storing project metadata in pyproject.toml](https://packaging.python.org/en/latest/specifications/pyproject-toml/)

---

### `[project.optional-dependencies]` — extras you install on purpose

```toml
[project.optional-dependencies]
dev = [
    "ruff>=0.8",
]
docs = [
    "markdown>=3.5",
    "pygments>=2.17",
    "weasyprint>=62",
]
```

Optional groups are **not** installed by default.

| Extra | Purpose | Install command |
|---|---|---|
| `dev` | Ruff linter (`make lint`) | `pip install -e ".[dev]"` |
| `docs` | PDF export (`make schematic-pdf`) | `pip install -e ".[docs]"` |

Install syntax:

```bash
pip install -e ".[dev]"           # project + runtime deps + ruff
pip install -e ".[docs]"          # project + PDF export deps
pip install -e ".[dev,docs]"      # everything for local development
pip install -e .                  # runtime only
```

**Learn more:** [Pip “extras” specification](https://pip.pypa.io/en/stable/topics/dependency-resolution/#extras)

---

### `[tool.setuptools.packages.find]` — where the code lives

```toml
[tool.setuptools.packages.find]
where = ["src"]
```

This tells setuptools to discover Python packages under **`src/`**, not the repo
root. That is why imports look like:

```python
from prompt_control_panel import config
from prompt_control_panel.ui.chat import render_chat
```

…instead of manipulating `sys.path` in every file (Module 02 style).

Layout:

```
capstone_prompt_engineering_control_panel/
├── src/
│   └── prompt_control_panel/    ← installable package
│       ├── __init__.py
│       ├── config.py
│       └── ui/
├── app.py                       ← thin Streamlit shim (not inside src/)
├── prompts/                     ← data at project root (not inside src/)
└── tests/
```

**Why `src/` layout?** Prevents accidentally importing from the working tree
instead of the installed package — a common foot-gun in flat projects.

**Learn more:** [Setuptools package discovery](https://setuptools.pypa.io/en/latest/userguide/package_discovery.html)

---

### `[tool.ruff]` and `[tool.ruff.lint]` — linter settings

```toml
[tool.ruff]
line-length = 100
target-version = "py310"

[tool.ruff.lint]
select = ["E", "F", "I", "W"]
```

**Ruff** is a fast Python linter (and formatter). Config lives in `pyproject.toml`
so one file defines both dependencies and quality rules.

| Setting | Meaning |
|---|---|
| `line-length = 100` | Flag lines longer than 100 characters |
| `target-version = "py310"` | Parse/lint assuming Python 3.10+ syntax |
| `select = ["E", "F", "I", "W"]` | Enable pycodestyle errors (`E`), Pyflakes (`F`), isort import order (`I`), warnings (`W`) |

Run manually:

```bash
.venv/bin/ruff check src tests app.py
# or
make lint
```

Ruff is **dev-only** — it is not imported at runtime by the Streamlit app.

**Learn more:**

- [Ruff configuration](https://docs.astral.sh/ruff/configuration/)
- [Full rule list](https://docs.astral.sh/ruff/rules/)

---

## Editable install (`pip install -e .`) — why it matters

```bash
pip install -e ".[dev]"
```

| Flag / syntax | Meaning |
|---|---|
| `-e` | **Editable** (development) mode — changes under `src/` are visible immediately without reinstalling |
| `.` | Install the project in the **current directory** |
| `[dev]` | Also install optional dependency group `dev` (Ruff) |

After install, Python can import `prompt_control_panel` from anywhere in the
venv because setuptools registered `src/prompt_control_panel` as a package.

**Learn more:** [Pip editable installs](https://pip.pypa.io/en/stable/topics/local-project-installs/#editable-installs)

---

## `requirements.txt` — legacy shim

```text
# Legacy requirements file — prefer: make install (reads pyproject.toml)
-e ".[dev]"
```

This is **not** a duplicate dependency list. It is a one-line pointer so
workflows that still do:

```bash
pip install -r requirements.txt
```

…get the same result as `make install`.

| Approach | When to use |
|---|---|
| `make install` / `pip install -e ".[dev]"` | **Preferred** — reads `pyproject.toml` |
| `pip install -r requirements.txt` | Compatibility only; same outcome here |

Module 02 used a **flat** `requirements.txt` with every package listed explicitly
and no installable package — fine for a 7-file script, not ideal once you have
`src/prompt_control_panel/`.

---

## `Makefile` — command shortcuts

A Makefile defines **named recipes**. You type `make <target>` instead of
remembering long shell commands.

```makefile
.PHONY: install run test lint clean   # targets that aren't files

VENV ?= .venv                          # override: make install VENV=.venv2
PYTHON := $(VENV)/bin/python
PIP := $(VENV)/bin/pip
STREAMLIT := $(VENV)/bin/streamlit
```

### `make install`

```makefile
install:
	python3 -m venv $(VENV)
	$(PIP) install -U pip
	$(PIP) install -e ".[dev]"
```

1. Creates `.venv/` (local virtual environment — not committed to git).
2. Upgrades pip.
3. Editable-installs this project + runtime deps + Ruff.

**Equivalent without Make:**

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -U pip
pip install -e ".[dev]"
```

**Learn more:** [Python venv](https://docs.python.org/3/library/venv.html)

---

### `make run`

```makefile
run:
	$(STREAMLIT) run app.py
```

Starts Streamlit using the venv’s binary. Entry flow:

```
app.py  →  adds src/ to path  →  prompt_control_panel.main.main()
```

Default URL: http://localhost:8501

**Learn more:** [Streamlit – Run your app](https://docs.streamlit.io/develop/concepts/architecture/run-your-app)

---

### `make test`

```makefile
test:
	$(PYTHON) -m unittest discover -s tests -v
```

Runs all tests under `tests/` with the standard library **unittest** runner.
No API keys required — tests use fakes and mocks.

**Learn more:** [unittest discovery](https://docs.python.org/3/library/unittest.html#unittest-test-discovery)

---

### `make lint`

```makefile
lint:
	$(VENV)/bin/ruff check src tests app.py
```

Static analysis only; does not run the app.

---

### `make schematic-pdf`

Exports [`docs/SYSTEM_SCHEMATIC.md`](SYSTEM_SCHEMATIC.md) to PDF with rendered
Mermaid diagrams.

```makefile
schematic-pdf: install-docs
	$(PYTHON) scripts/build_schematic_pdf.py
```

**Requires:**

- `pip install -e ".[docs]"` (WeasyPrint + Markdown — auto-run via `install-docs`)
- `mmdc` on PATH: `npm install -g @mermaid-js/mermaid-cli`
- macOS: Homebrew `pango` / `cairo`; Makefile sets `DYLD_FALLBACK_LIBRARY_PATH`

**Outputs:**

- `docs/_pdf/SYSTEM_SCHEMATIC.pdf`
- `Prompt Engineering Chatbot — System Schematic.pdf` (capstone root)

Scripts live in [`scripts/`](../scripts/) — not outside this project.

---

### `make clean`

```makefile
clean:
	rm -rf $(VENV) src/*.egg-info .ruff_cache
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
```

Removes the virtualenv, setuptools egg metadata, Ruff cache, and `__pycache__`
directories. Use when you want a completely fresh `make install`.

---

### Makefile vs `pyproject.toml` (again)

| Question | Answer |
|---|---|
| Where are dependencies declared? | `pyproject.toml` → `[project] dependencies` |
| Where is Ruff configured? | `pyproject.toml` → `[tool.ruff]` |
| Where is “run the app” defined? | `Makefile` → `run` target |
| Does Make replace pip? | No — Make **calls** pip, streamlit, ruff, python |

**Platform note:** `make` is preinstalled on macOS and Linux. On Windows, use
WSL, Git Bash, or run the underlying commands directly (shown above).

**Learn more:** [GNU Make manual](https://www.gnu.org/software/make/manual/make.html)

---

## `app.py` — why a root shim exists

```python
# app.py — Streamlit expects a script at the repo root
from prompt_control_panel.main import main
main()
```

Streamlit’s CLI is `streamlit run app.py`. The shim:

1. Ensures `src/` is on `sys.path` when needed.
2. Delegates to `prompt_control_panel.main.main()` where page wiring lives.

Production apps sometimes use `streamlit run src/...` or a console script entry
point; the shim keeps the student command identical to Module 02.

---

## Other project files (quick reference)

| File / folder | Role |
|---|---|
| `.env` / `.env.example` | API keys (never commit `.env`) |
| `.gitignore` | Ignores `.venv/`, `data/users.json`, `data/conversations.json`, `logs/trace.jsonl` |
| `prompts/` | Versioned prompt artifacts (not Python code) |
| `data/assets/` | Sample receipt and checkout screenshot for vision demos |
| `data/users.json` | Saved **display names** (gitignored at runtime) |
| `data/conversations.json` | Persisted **chat turns** after each message (gitignored at runtime) |
| `logs/trace.jsonl` | Metadata-only trace log (gitignored) |
| `capstone_teaching_guide.md` | Instructor walkthrough and lesson map |
| `docs/README.md` | Documentation hub — start here for concepts and FAQ |
| `docs/TASK_EXAMPLES.md` | Example chat inputs per sidebar task mode |

---

## Common workflows (cheat sheet)

### First time on this machine

```bash
cd content/Module_03/capstone_prompt_engineering_control_panel
make install
cp .env.example .env    # add keys
make run
```

### After pulling code changes

```bash
make install            # picks up new dependencies from pyproject.toml
make test               # verify nothing broke
make run
```

### Before opening a PR (or submitting homework)

```bash
make test
make lint
```

### Nuclear reset

```bash
make clean
make install
```

### Add a new runtime dependency

1. Add the package under `[project] dependencies` in `pyproject.toml`.
2. Run `make install` (or `pip install -e ".[dev]"`).
3. Import and use in `src/prompt_control_panel/`.

Do **not** maintain a separate full list in `requirements.txt` unless you
introduce a lockfile strategy later.

---

## Module 02 vs Module 03 (tooling)

| | Module 02 | Module 03 (this capstone) |
|---|---|---|
| Layout | Flat scripts in one folder | `src/prompt_control_panel/` package |
| Dependencies | `requirements.txt` only | `pyproject.toml` (+ shim `requirements.txt`) |
| Install | `pip install -r requirements.txt` | `pip install -e ".[dev]"` |
| Run | `streamlit run app.py` | Same command via `make run` |
| Tests | None / minimal | `tests/` + `make test` |
| Lint | None | Ruff + `make lint` |
| Prompts | String in `app.py` | Files under `prompts/` |

The app behavior grew; the **tooling** grew to match how teams ship Python
services incrementally — without Docker or FastAPI yet (Module 12).

---

## Where to read code docs

In addition to this file, every module under `src/prompt_control_panel/` has a
module-level docstring describing responsibilities and data flow. Start at:

```python
import prompt_control_panel   # see __init__.py for the package map
```

Or open `src/prompt_control_panel/__init__.py` in your editor.
