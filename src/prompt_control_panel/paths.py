"""Canonical filesystem paths for the capstone project.

All durable artifacts (prompts, sample assets, local data) live beside
``src/``, not inside the Python package, so students can edit them without
touching application code.

Attributes
----------
PROJECT_ROOT
    Root of ``capstone_prompt_engineering_control_panel/``.
PROMPTS_ROOT
    Externalized prompt families (``system.md``, ``user.md``, ``manifest.json``).
DATA_DIR
    Local runtime data (``users.json``, ``conversations.json``).
ASSETS_DIR
    Sample images for vision demos (see lesson 3.13A).
LOGS_DIR
    Append-only trace output.
TRACE_PATH
    Default JSONL sink for metadata-only trace events.
"""

from pathlib import Path

# capstone_prompt_engineering_control_panel/
PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROMPTS_ROOT = PROJECT_ROOT / "prompts"
DATA_DIR = PROJECT_ROOT / "data"
ASSETS_DIR = DATA_DIR / "assets"
LOGS_DIR = PROJECT_ROOT / "logs"
TRACE_PATH = LOGS_DIR / "trace.jsonl"
