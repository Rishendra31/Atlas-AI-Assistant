"""Backward-compatible Streamlit entry — prefer `make run`.

Run:  streamlit run app.py
"""
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from prompt_control_panel.main import main  # noqa: E402

main()
