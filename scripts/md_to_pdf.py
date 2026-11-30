#!/usr/bin/env python3
"""Markdown -> styled A4 PDF (WeasyPrint).

Used by ``build_schematic_pdf.py`` to export ``docs/SYSTEM_SCHEMATIC.md``.
"""
from __future__ import annotations

import re
from pathlib import Path

import markdown
from weasyprint import HTML

CODE_GLYPH_MAP = {
    "₹": "Rs.",
    "×": "x",
    "→": "->",
    "←": "<-",
    "↔": "<->",
    "▼": "v",
    "▲": "^",
    "•": "*",
    "≤": "<=",
    "≥": ">=",
    "≈": "~=",
    "─": "-",
    "│": "|",
    "┌": "+",
    "┐": "+",
    "└": "+",
    "┘": "+",
    "├": "+",
    "┤": "+",
    "┬": "+",
    "┴": "+",
    "┼": "+",
    "═": "=",
    "║": "|",
    "╔": "+",
    "╗": "+",
    "╚": "+",
    "╝": "+",
    "“": '"',
    "”": '"',
    "‘": "'",
    "’": "'",
    "…": "...",
}

CSS_STYLE = """
@page { size: A4; margin: 1.6cm 1.5cm; @bottom-right { content: "page " counter(page) " of " counter(pages); font-size: 8pt; color: #888; } }
body { font-family: "Helvetica Neue", "Arial Unicode MS", "Apple Color Emoji", sans-serif; font-size: 10.5pt; line-height: 1.5; color: #1a1a1a; }
h1 { color: #0d47a1; font-size: 21pt; border-bottom: 3px solid #0d47a1; padding-bottom: 4px; }
h2 { color: #1565c0; font-size: 16pt; margin-top: 1.1em; page-break-after: avoid; }
h3 { color: #1976d2; font-size: 13pt; page-break-after: avoid; }
h4 { color: #1e88e5; font-size: 11.5pt; page-break-after: avoid; }
code { font-family: Menlo, "Courier New", monospace; background: #f3eefb; border: 1px solid #e0d4f5; border-radius: 3px; padding: 1px 4px; font-size: 9pt; }
pre { font-family: Menlo, "Courier New", monospace; background: #f6f8fa; border-left: 4px solid #1565c0; border-radius: 4px; padding: 10px 12px; font-size: 8.5pt; line-height: 1.35; white-space: pre-wrap; page-break-inside: avoid; }
pre code { background: none; border: none; padding: 0; }
table { border-collapse: collapse; width: 100%; margin: 0.8em 0; font-size: 9.5pt; page-break-inside: avoid; }
th { background: #1565c0; color: #fff; padding: 6px 8px; text-align: left; }
td { border: 1px solid #d0d7de; padding: 5px 8px; }
tr:nth-child(even) td { background: #f4f8fd; }
blockquote { border-left: 4px solid #f0a500; background: #fff8e6; margin: 0.7em 0; padding: 6px 12px; }
img { max-width: 100%; page-break-inside: avoid; }
a { color: #1565c0; }
"""


def sanitize_code_blocks(md_text: str) -> str:
    """Replace unsupported glyphs only inside fenced code blocks."""
    out: list[str] = []
    in_block = False
    for line in md_text.splitlines():
        if line.lstrip().startswith("```"):
            in_block = not in_block
            out.append(line)
            continue
        if in_block:
            for bad, good in CODE_GLYPH_MAP.items():
                line = line.replace(bad, good)
        out.append(line)
    return "\n".join(out)


def expand_details(md_text: str) -> str:
    """Flatten ``<details>`` wrappers so inner markdown is parsed."""
    md_text = re.sub(r"</?details>", "", md_text)
    return re.sub(r"<summary>(.*?)</summary>", r"**\1**\n", md_text, flags=re.DOTALL)


def markdown_to_pdf(md_path: Path, out_path: Path | None = None) -> Path:
    """Convert one markdown file to a styled PDF."""
    md_path = md_path.resolve()
    raw = md_path.read_text(encoding="utf-8")
    raw = sanitize_code_blocks(raw)
    raw = expand_details(raw)

    html_body = markdown.markdown(
        raw,
        extensions=[
            "fenced_code",
            "codehilite",
            "tables",
            "toc",
            "sane_lists",
            "nl2br",
            "attr_list",
            "def_list",
            "smarty",
        ],
        extension_configs={"codehilite": {"noclasses": True, "guess_lang": False}},
    )
    html_doc = (
        f"<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<style>{CSS_STYLE}</style></head><body>{html_body}</body></html>"
    )

    if out_path is None:
        out_dir = md_path.parent / "_pdf"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{md_path.stem}.pdf"
    else:
        out_path.parent.mkdir(parents=True, exist_ok=True)

    HTML(string=html_doc, base_url=str(md_path.parent)).write_pdf(str(out_path))
    return out_path
