# demo-price-scraper

**E-commerce price monitoring in Python: scrape product prices, store their history, and detect price changes between runs.**

Built with Playwright (async), SQLite and an optional LLM clean-up step. An n8n workflow can run it on a schedule and send price alerts to Telegram or email.

> Demo target: [books.toscrape.com](https://books.toscrape.com), a sandbox site built for scraping practice.
> Adapting it to a real store means adding that store's selectors and pagination in `scraper.py`; run settings live in `config.yaml`.

---

## What it does

```
Playwright (headless Chromium)
   → extract product name / price / currency / URL
   → optional LLM step: messy HTML → clean JSON (falls back to CSS selectors if no API key)
   → SQLite price history (prices.db)
   → compare with the previous run → price_changes.csv
   → export prices.csv (UTF-8 with BOM, opens cleanly in Excel)
```

- **Change detection**: every run is compared with the last one, and changed prices are written to `price_changes.csv`.
- **Price history**: every run is stored in SQLite, so trends can be charted later.
- **Optional LLM clean-up**: if it is enabled in `config.yaml` and an Anthropic or OpenAI key is set, an LLM normalises messy product HTML into structured JSON. Without a key the scraper uses plain CSS selectors, so nothing breaks. *Not yet run with a real API key: every demo run so far used the selector parser.*
- **Config-driven runs**: target site, number of pages, politeness delay and output paths live in `config.yaml`. Each site's selectors live in `scraper.py`.
- **Scheduling and alerts** (optional): an importable n8n workflow runs the scraper and sends a Telegram or email alert with the changed prices. An optional LLM step can rewrite the change table as a plain-language summary; it is not yet tested with a real API key, so the alerts shown here are the raw change table.

## Sample output

![prices.csv sample](docs/prices_csv.png)

![price change detected](docs/price_alert.png)

![Telegram alert sent by the n8n workflow](docs/telegram_alert.png)

*Telegram alert from a real run of `n8n-price-alert-workflow.json`. The price was edited in `prices.db` before the run to trigger a change; the live site price did not move.*

## Quick start

Requires Python 3.10+ (Linux, macOS, or Windows via WSL2 recommended).

```bash
git clone https://github.com/dinhnguyen2210/demo-price-scraper.git
cd demo-price-scraper

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -r requirements.txt
python -m playwright install chromium

python scraper.py --config config.yaml
```

### Optional: enable the LLM clean-up step

Set `llm.enabled: true` and `llm.provider` (`anthropic` or `openai`) in `config.yaml`, install that provider's SDK (`pip install anthropic` or `pip install openai`), and export `ANTHROPIC_API_KEY` or `OPENAI_API_KEY`. Keys are read from environment variables only, never from the config file. With no key, the selector-based parser is used.

## Output files

Written to `data/`:

| File | Contents |
|---|---|
| `prices.csv` | Latest snapshot: product, price, currency, URL, source, timestamp |
| `prices.db` | SQLite history of every run |
| `price_changes.csv` | Products whose price changed since the previous run (old price → new price) |

## Testing change detection

The demo site's prices are static, so a second run normally reports **0 changes**, which is correct.
To see a detected change, edit one price in `prices.db` (e.g. with DB Browser for SQLite), then run the scraper again.

## n8n alert workflow

`n8n-price-alert-workflow.json` contains: Schedule → run scraper → read `price_changes.csv` → optional LLM summary (Anthropic; not yet tested with a real key, falls back to the raw table) → Telegram / email.
See `n8n-README.md` for import and credential setup.

## Responsible scraping

- Only scrapes publicly available product data; no personal data (PII).
- Respects each site's Terms of Service and `robots.txt`; keeps request volume polite.
- For client work, the target site and data use are reviewed before starting.

See `ETHICS.md` for details.

## About

Built by **Dinh Nguyen**, a software engineer with 7 years of C++ and embedded Linux experience, now building reliable scraping and data pipelines in Python.

Need a price monitor for your store or competitors? Contact me on [Upwork](https://www.upwork.com/freelancers/~01b6fa0eb2c3994afe).
