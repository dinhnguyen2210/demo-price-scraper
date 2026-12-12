# demo-price-scraper

A small, **runnable** e-commerce price-monitoring demo. It scrapes product
name + price from a public sandbox site, stores every run in SQLite, exports a
CSV snapshot, and **detects price changes** versus the previous run.

It is the technical core you show a client: *"I scrape prices on a schedule,
store history, and alert you when something changes."*

---

## What it does

```
Playwright (headless Chromium)
      │  scrape listing pages
      ▼
[ optional LLM: clean HTML -> JSON ]  ── disabled by default, no API key needed
      │  (falls back to deterministic CSS-selector parser on any failure)
      ▼
Products: name, price, currency, url
      │
      ├──► prices.csv            (snapshot of this run)
      ├──► prices.db  (SQLite)   (full history, enables change detection)
      └──► price_changes.csv     (diff vs previous run: UP/DOWN + %)
```

**Degrades gracefully by design:** if the LLM step is off or fails, it uses a
CSS-selector parser. A price that cannot be parsed is stored as empty/NULL —
the scraper **never fabricates a number**.

---

## Install & run

> Requires Python 3.10+ (uses `list[str]` / `dict[str, float]` syntax).

```bash
# 1. (recommended) create a virtualenv
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 2. install dependencies
pip install -r requirements.txt

# 3. install the Chromium browser Playwright drives (one-time, ~100-150 MB)
python -m playwright install chromium

# 4. run
python scraper.py                # uses config.yaml
```

Run it **twice** to see change detection: the first run saves a baseline,
the second run compares against it. (On a static demo site prices won't move;
see "Testing change detection" below to force a change.)

---

## Configuration (`config.yaml`)

| Key | Meaning |
|---|---|
| `site.name` | `books` or `webscraper` — which demo target |
| `site.max_pages` | how many listing pages to crawl (books has 50) |
| `scrape.headless` | run Chromium without a visible window |
| `scrape.delay_between_pages_sec` | politeness delay between requests |
| `llm.enabled` | `false` = no API key needed (default); `true` = use LLM clean step |
| `llm.provider` | `openai` or `anthropic` |
| `output.*` | filenames for CSV / SQLite / changes report |

The LLM API key is read from an **environment variable**
(`OPENAI_API_KEY` or `ANTHROPIC_API_KEY`), never from the config file.

---

## Sample output

> **Captured run.** The output below comes from a real local run on
> 2026-12-12 (Python 3.10, Playwright 1.48, `max_pages: 2`, `llm.enabled:
> false`). Prices are whatever books.toscrape.com listed on that day.

`data/prices.csv` (first rows, books.toscrape.com page 1):

| name | price | currency | source |
|---|---|---|---|
| A Light in the Attic | 51.77 | GBP | books.toscrape.com |
| Tipping the Velvet | 53.74 | GBP | books.toscrape.com |
| Soumission | 50.10 | GBP | books.toscrape.com |
| Sharp Objects | 47.82 | GBP | books.toscrape.com |
| Sapiens: A Brief History of Humankind | 54.23 | GBP | books.toscrape.com |
| The Requiem Red | 22.65 | GBP | books.toscrape.com |

`data/price_changes.csv` — empty on the first run. After the edit in
[Testing change detection](#testing-change-detection) (previous price set to
49.99), the second run produced:

| name | old_price | new_price | diff | pct_change | direction |
|---|---|---|---|---|---|
| A Light in the Attic | 49.99 | 51.77 | 1.78 | 3.56 | UP |

Console summary (first run):

```
[crawl] (1/2) https://books.toscrape.com/index.html
[crawl]   parsed 20 products
[crawl] (2/2) https://books.toscrape.com/catalogue/page-2.html
[crawl]   parsed 20 products
------------------------------------------------------------
[done] products scraped : 40
[done] with valid price : 40
[done] price changes    : 0 (first run, baseline saved)
```

---

## Testing change detection

Because demo sites are static, force a change to prove the logic works:

1. Run once (`python scraper.py`) — baseline saved to `prices.db`.
2. Open `data/prices.db` with any SQLite tool and edit one `price` in the
   latest run's rows, e.g.
   ```sql
   UPDATE price_history SET price = 49.99
   WHERE name = 'A Light in the Attic'
     AND scraped_at = (SELECT MAX(scraped_at) FROM price_history);
   ```
3. Run again — the second run compares against the (edited) previous run and
   writes the delta into `price_changes.csv`.

---

## Switching to the LLM clean step

Set in `config.yaml`:
```yaml
llm:
  enabled: true
  provider: openai
  model: gpt-4o-mini
```
Then `export OPENAI_API_KEY=sk-...` and `pip install openai`. If the key is
missing or the call fails, the scraper logs a warning and falls back to the
selector parser — it will not crash.

---

## Adapting to a real client site

1. Point `site.base_url` at the target **listing** page.
2. Update the selectors in `parse_products_fallback()` for that site's markup.
3. Re-check the target's `robots.txt` and Terms of Service first (see
   `../ETHICS.md`). Only scrape public, non-PII data you are allowed to access.

---

## Files

```
demo-price-scraper/
├── scraper.py          # main program
├── config.yaml         # settings
├── requirements.txt    # dependencies
├── README.md           # this file
└── data/               # created on first run (CSV + SQLite land here)
```
