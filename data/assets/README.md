# Sample vision images (lesson 3.13A)

Bundled PNGs for hands-on vision demos. **Committed to git** — no API call needed to inspect them.

| File | Use with | Expected fields / questions |
|---|---|---|
| `sample_freshbasket_receipt.png` | **Vision Receipt Extraction** | merchant FreshBasket, receipt_id RCP-88421, date 2026-03-03, total 847.50, currency INR |
| `sample_checkout_error_screenshot.png` | **General Chat** + vision model | Error code PAY-402, issuer declined charge |

## Load in the app

1. Open **Chat** → **Try a sample image** → **Load sample**
2. Or open **Docs → Sample images** to preview and copy suggested prompts

## Regenerate (optional)

Requires Pillow (one-time): `pip install Pillow`

```bash
python scripts/generate_sample_assets.py
```
