"""Sample vision assets shipped with the capstone (lesson 3.13A)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from prompt_control_panel.paths import ASSETS_DIR


@dataclass(frozen=True)
class SampleAsset:
    """One bundled image students can load from the chat or Docs page."""

    filename: str
    label: str
    task_mode: str
    hint: str

    @property
    def path(self) -> Path:
        return ASSETS_DIR / self.filename

    def exists(self) -> bool:
        return self.path.is_file()


SAMPLE_ASSETS: tuple[SampleAsset, ...] = (
    SampleAsset(
        filename="sample_freshbasket_receipt.png",
        label="FreshBasket receipt",
        task_mode="receipt_extractor",
        hint=(
            "Vision Receipt Extraction — expect FreshBasket, "
            "RCP-88421, total 847.50 INR."
        ),
    ),
    SampleAsset(
        filename="sample_checkout_error_screenshot.png",
        label="Checkout error (PAY-402)",
        task_mode="general_chat",
        hint="General Chat + vision — ask what error code appears and what it means.",
    ),
)


def list_sample_assets() -> list[SampleAsset]:
    """Return sample assets whose files exist on disk."""
    return [asset for asset in SAMPLE_ASSETS if asset.exists()]


def sample_asset_by_filename(filename: str) -> SampleAsset | None:
    """Look up a sample asset by filename."""
    for asset in SAMPLE_ASSETS:
        if asset.filename == filename:
            return asset if asset.exists() else None
    return None
