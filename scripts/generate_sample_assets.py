"""Generate fallback sample images when course PNGs are missing.

The capstone ships renamed lesson 3.13A assets in ``data/assets/``:

- ``sample_freshbasket_receipt.png``
- ``sample_checkout_error_screenshot.png``

Run only to recreate missing files::

    python scripts/generate_sample_assets.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "data" / "assets"


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in ("DejaVuSansMono.ttf", "Arial.ttf", "Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def write_receipt(path: Path) -> None:
    """FreshBasket receipt — use with Vision Receipt Extraction."""
    img = Image.new("RGB", (520, 720), "#fafafa")
    draw = ImageDraw.Draw(img)
    title = _font(28)
    body = _font(18)
    small = _font(14)

    draw.rectangle((24, 24, 496, 696), outline="#cccccc", width=2)
    draw.text((48, 48), "FreshBasket", fill="#1a7f37", font=title)
    draw.text((48, 92), "MG Road, Bengaluru", fill="#444444", font=small)
    draw.text((48, 118), "GSTIN: 29AABCF1234F1Z5", fill="#666666", font=small)
    draw.line((48, 150, 472, 150), fill="#dddddd", width=1)

    lines = [
        ("Receipt ID:", "RCP-88421"),
        ("Date:", "03/03/2026"),
        ("Time:", "14:22"),
        ("", ""),
        ("Tomatoes 1kg", "₹ 120.00"),
        ("Onions 2kg", "₹ 90.00"),
        ("Basmati Rice 5kg", "₹ 520.00"),
        ("", ""),
        ("Subtotal", "₹ 730.00"),
        ("GST (5%)", "₹ 36.50"),
        ("", ""),
        ("GRAND TOTAL", "₹ 847.50"),
    ]
    y = 170
    for left, right in lines:
        if not left and not right:
            y += 8
            continue
        draw.text((48, y), left, fill="#333333", font=body)
        if right:
            draw.text((320, y), right, fill="#111111", font=body)
        y += 32

    draw.text((48, 640), "Thank you for shopping!", fill="#666666", font=small)
    img.save(path)


def write_checkout_error(path: Path) -> None:
    """ShopEasy checkout error — use with General Chat + vision."""
    img = Image.new("RGB", (640, 480), "#f5f5f7")
    draw = ImageDraw.Draw(img)
    title = _font(22)
    body = _font(16)
    mono = _font(15)

    draw.rounded_rectangle(
        (40, 40, 600, 440), radius=16, fill="#ffffff", outline="#d0d0d5", width=2
    )
    draw.text((72, 72), "ShopEasy Checkout", fill="#111111", font=title)
    draw.text((72, 112), "Payment could not be completed", fill="#b42318", font=body)

    draw.rounded_rectangle(
        (72, 160, 568, 280), radius=8, fill="#fff5f5", outline="#fecdca", width=1
    )
    draw.text((96, 184), "Error code: PAY-402", fill="#912018", font=mono)
    draw.text((96, 214), "Your card issuer declined this charge.", fill="#444444", font=body)
    draw.text(
        (96, 242),
        "Retrying may not succeed until you contact your bank.",
        fill="#444444",
        font=body,
    )

    draw.text((72, 320), "Order #SE-88421  ·  Amount: INR 1,299.00", fill="#555555", font=body)
    draw.text(
        (72, 360),
        "[ Try again ]   [ Use another card ]   [ Contact support ]",
        fill="#175cd3",
        font=body,
    )
    img.save(path)


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    targets = {
        ASSETS / "sample_freshbasket_receipt.png": write_receipt,
        ASSETS / "sample_checkout_error_screenshot.png": write_checkout_error,
    }
    for path, writer in targets.items():
        if path.is_file():
            print(f"Skip existing {path.name}")
            continue
        writer(path)
        print(f"Wrote {path.name}")


if __name__ == "__main__":
    main()
