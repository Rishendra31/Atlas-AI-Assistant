#!/usr/bin/env python3
"""Build SYSTEM_SCHEMATIC.pdf with rendered Mermaid diagram images.

Pipeline:
1. Extract ```mermaid blocks from docs/SYSTEM_SCHEMATIC.md
2. Render each to PNG via ``mmdc`` (@mermaid-js/mermaid-cli on PATH)
3. Replace blocks with markdown images
4. Convert to PDF via scripts/md_to_pdf.py (WeasyPrint)

Run from capstone root::

    make schematic-pdf

macOS WeasyPrint note: set ``DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib`` if
you see ``libgobject-2.0-0`` load errors (``brew install pango cairo``).
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from md_to_pdf import markdown_to_pdf  # noqa: E402

DOCS_DIR = PROJECT_ROOT / "docs"
SOURCE_MD = DOCS_DIR / "SYSTEM_SCHEMATIC.md"
PDF_DIR = DOCS_DIR / "_pdf"
DIAGRAMS_DIR = PDF_DIR / "diagrams"
PREVIEW_MD = DOCS_DIR / "SYSTEM_SCHEMATIC.render.md"
OUTPUT_PDF = PDF_DIR / "SYSTEM_SCHEMATIC.pdf"
ROOT_PDF = PROJECT_ROOT / "Prompt Engineering Chatbot — System Schematic.pdf"

MERMAID_BLOCK = re.compile(r"```mermaid\s*\n(.*?)```", re.DOTALL)


def render_mermaid_diagrams(md_text: str) -> str:
    """Replace mermaid fences with PNG image references."""
    if DIAGRAMS_DIR.exists():
        shutil.rmtree(DIAGRAMS_DIR)
    DIAGRAMS_DIR.mkdir(parents=True, exist_ok=True)

    index = 0

    def _replace(match: re.Match[str]) -> str:
        nonlocal index
        index += 1
        name = f"diagram-{index:02d}"
        mermaid_src = match.group(1).strip()
        png_path = DIAGRAMS_DIR / f"{name}.png"
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".mmd",
            delete=False,
            encoding="utf-8",
        ) as handle:
            handle.write(mermaid_src)
            mmd_path = Path(handle.name)

        try:
            subprocess.run(
                [
                    "mmdc",
                    "-i",
                    str(mmd_path),
                    "-o",
                    str(png_path),
                    "-b",
                    "white",
                    "-w",
                    "1400",
                    "-H",
                    "900",
                    "--scale",
                    "2",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
        except FileNotFoundError as exc:
            raise SystemExit(
                "mmdc not found. Install: npm install -g @mermaid-js/mermaid-cli"
            ) from exc
        except subprocess.CalledProcessError as exc:
            raise SystemExit(f"mmdc failed for {name}:\n{exc.stderr}") from exc
        finally:
            mmd_path.unlink(missing_ok=True)

        rel = f"_pdf/diagrams/{name}.png"
        return f"\n![Figure {index}]({rel})\n"

    return MERMAID_BLOCK.sub(_replace, md_text)


def main() -> None:
    if not SOURCE_MD.exists():
        raise SystemExit(f"Missing source: {SOURCE_MD}")

    raw = SOURCE_MD.read_text(encoding="utf-8")
    processed = render_mermaid_diagrams(raw)
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_MD.write_text(processed, encoding="utf-8")

    generated = markdown_to_pdf(PREVIEW_MD, PDF_DIR / "SYSTEM_SCHEMATIC.render.pdf")
    shutil.copy2(generated, OUTPUT_PDF)
    shutil.copy2(generated, ROOT_PDF)
    count = len(list(DIAGRAMS_DIR.glob("*.png")))
    print(f"OK  diagrams -> {DIAGRAMS_DIR}/ ({count} PNGs)")
    print(f"OK  {OUTPUT_PDF}")
    print(f"OK  {ROOT_PDF}")


if __name__ == "__main__":
    main()
