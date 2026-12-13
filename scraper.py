#!/usr/bin/env python3
"""
demo-price-scraper
==================
An e-commerce price-monitoring demo that:

  1. Scrapes product name + price from a PUBLIC sandbox site using
     Playwright (async, headless Chromium).
  2. Optionally passes the raw HTML through an LLM "clean -> JSON" step.
     This step is OPTIONAL and has a deterministic fallback parser, so the
     scraper runs fully WITHOUT any API key.
  3. Writes a CSV snapshot of the current run.
  4. Stores every run in SQLite so it can DETECT PRICE CHANGES vs the
     previous run and write them to a separate changes CSV.

Design principle (matches the client's "degrade gracefully" value):
  - If the LLM step is disabled or fails, fall back to a selector parser.
  - Never fabricate a price. A missing price is stored as NULL/empty.

Ethics: targets only scrape-friendly sandbox sites (books.toscrape.com,
webscraper.io/test-sites). See ETHICS.md.

Usage:
    python -m playwright install chromium   # one-time, installs the browser
    python scraper.py                        # uses config.yaml
    python scraper.py --config config.yaml
"""

import argparse
import asyncio
import csv
import json
import os
import re
import sqlite3
import sys
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin

import yaml
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright


# --------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------
@dataclass
class Product:
    product_id: str          # stable key (slug/url) used to match across runs
    name: str
    price: Optional[float]   # None if we genuinely could not parse it
    currency: str
    url: str
    source: str
    scraped_at: str          # ISO-8601 UTC


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------
def load_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


# --------------------------------------------------------------------------
# Price parsing helper (deterministic, never guesses)
# --------------------------------------------------------------------------
_PRICE_RE = re.compile(r"[-+]?\d[\d,]*\.?\d*")


def parse_price(raw: str) -> Optional[float]:
    """Extract a float from strings like '£51.77', '$1,299.00'. Returns
    None if nothing numeric is present (we refuse to fabricate a number)."""
    if not raw:
        return None
    cleaned = raw.replace(",", "")
    m = _PRICE_RE.search(cleaned)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def detect_currency(raw: str) -> str:
    if not raw:
        return ""
    for sym, code in (("£", "GBP"), ("$", "USD"), ("€", "EUR"), ("₫", "VND")):
        if sym in raw:
            return code
    return ""


# --------------------------------------------------------------------------
# Deterministic fallback parser (NO API KEY NEEDED)
# --------------------------------------------------------------------------
async def parse_products_fallback(page, site: dict, run_ts: str) -> list[Product]:
    """Parse the current page using CSS selectors.

    run_ts is the single timestamp shared by every product in this run;
    change detection relies on it to identify the previous run.

    These selectors are verified against the real HTML of the two demo
    sites (checked 2026). If a site changes its markup, update here.
    """
    name = site["name"]
    products: list[Product] = []

    if name == "books":
        # books.toscrape.com: each product is <article class="product_pod">
        #   title: h3 > a[title]
        #   price: p.price_color  (e.g. "£51.77")
        #   link:  h3 > a[href]   (relative, under /catalogue/)
        cards = await page.query_selector_all("article.product_pod")
        for card in cards:
            a = await card.query_selector("h3 a")
            price_el = await card.query_selector("p.price_color")
            title = (await a.get_attribute("title")) if a else None
            href = (await a.get_attribute("href")) if a else None
            price_raw = (await price_el.inner_text()) if price_el else ""
            # Resolve relative links against the page they came from: the
            # same product is "catalogue/x/index.html" on index.html but
            # "x/index.html" on catalogue/page-N.html.
            url = urljoin(page.url, href) if href else ""
            pid = url or (title or "")
            products.append(Product(
                product_id=pid,
                name=(title or "").strip(),
                price=parse_price(price_raw),
                currency=detect_currency(price_raw),
                url=url,
                source="books.toscrape.com",
                scraped_at=run_ts,
            ))

    elif name == "webscraper":
        # webscraper.io/test-sites/e-commerce/allinone
        #   card:  div.thumbnail  (or div.card in newer markup)
        #   title: a.title   price: h4.price (or h4.pull-right.price)
        cards = await page.query_selector_all("div.thumbnail, div.card")
        for card in cards:
            a = await card.query_selector("a.title, h4 a")
            price_el = await card.query_selector("h4.price, h4.pull-right.price, .price")
            title = (await a.inner_text()) if a else None
            href = (await a.get_attribute("href")) if a else None
            price_raw = (await price_el.inner_text()) if price_el else ""
            url = urljoin(page.url, href) if href else ""
            pid = url or (title or "")
            products.append(Product(
                product_id=pid,
                name=(title or "").strip(),
                price=parse_price(price_raw),
                currency=detect_currency(price_raw) or "USD",
                url=url,
                source="webscraper.io",
                scraped_at=run_ts,
            ))
    else:
        raise ValueError(f"Unknown site.name: {name!r}")

    return products


# --------------------------------------------------------------------------
# Optional LLM "clean HTML -> JSON" step
# --------------------------------------------------------------------------
async def parse_products_llm(html: str, cfg: dict, site: dict,
                             run_ts: str) -> Optional[list[Product]]:
    """Ask an LLM to turn a compacted HTML snippet into structured JSON.

    Returns None on ANY failure (missing key, import error, bad JSON) so the
    caller can fall back to the deterministic parser. We never raise here.
    """
    llm = cfg["llm"]
    provider = llm.get("provider", "openai")
    model = llm.get("model")
    max_chars = int(llm.get("max_html_chars", 6000))
    snippet = html[:max_chars]

    system = (
        "You extract e-commerce product data from raw HTML. "
        "Return ONLY a JSON array. Each item: "
        '{"name": str, "price": number|null, "currency": str, "url": str}. '
        "If a price is not clearly present, use null. Do not invent prices."
    )
    user = f"HTML snippet:\n{snippet}"

    try:
        text = None
        if provider == "openai":
            from openai import OpenAI  # imported lazily; optional dependency
            api_key = os.environ.get("OPENAI_API_KEY")
            if not api_key:
                print("[llm] OPENAI_API_KEY not set -> falling back.", file=sys.stderr)
                return None
            client = OpenAI(api_key=api_key)
            resp = client.chat.completions.create(
                model=model or "gpt-4o-mini",
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
                temperature=0,
            )
            text = resp.choices[0].message.content

        elif provider == "anthropic":
            import anthropic  # optional dependency
            api_key = os.environ.get("ANTHROPIC_API_KEY")
            if not api_key:
                print("[llm] ANTHROPIC_API_KEY not set -> falling back.", file=sys.stderr)
                return None
            client = anthropic.Anthropic(api_key=api_key)
            resp = client.messages.create(
                model=model or "claude-3-5-haiku-latest",
                max_tokens=2000,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            text = resp.content[0].text
        else:
            print(f"[llm] unknown provider {provider!r} -> falling back.", file=sys.stderr)
            return None

        if not text:
            return None
        # strip code fences if the model wrapped the JSON
        text = text.strip()
        if text.startswith("```"):
            text = text.strip("`")
            text = text[text.find("["):]
        data = json.loads(text)
        products = []
        for item in data:
            raw_price = item.get("price")
            price = float(raw_price) if isinstance(raw_price, (int, float)) else None
            products.append(Product(
                product_id=item.get("url") or item.get("name", ""),
                name=(item.get("name") or "").strip(),
                price=price,
                currency=item.get("currency") or "",
                url=item.get("url") or "",
                source=site["name"],
                scraped_at=run_ts,
            ))
        return products
    except Exception as exc:  # noqa: BLE001 - deliberate: degrade gracefully
        print(f"[llm] step failed ({exc!r}) -> falling back to selectors.", file=sys.stderr)
        return None


# --------------------------------------------------------------------------
# Crawl
# --------------------------------------------------------------------------
DEFAULT_MAX_RETRIES = 3          # extra attempts after the first one
DEFAULT_RETRY_BACKOFF_SEC = 2.0  # wait before retry n is backoff * 2**(n-1)
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class PageLoadError(RuntimeError):
    """A listing page could not be loaded, even after retries."""


async def goto_with_retry(page, url: str, sc: dict) -> None:
    """Open url, retrying on network errors, timeouts and HTTP 429/5xx.

    Waits backoff, 2*backoff, 4*backoff... between attempts. Other HTTP
    errors (e.g. 404) are not retried: trying again will not fix them.
    Raises PageLoadError when the page cannot be loaded.
    """
    max_retries = max(0, int(sc.get("max_retries", DEFAULT_MAX_RETRIES)))
    backoff = float(sc.get("retry_backoff_sec", DEFAULT_RETRY_BACKOFF_SEC))
    timeout = sc.get("nav_timeout_ms", 30000)
    attempts = max_retries + 1

    for attempt in range(1, attempts + 1):
        try:
            response = await page.goto(
                url, timeout=timeout, wait_until="domcontentloaded")
            status = response.status if response else None
            if status is None or status < 400:
                return
            if status not in RETRYABLE_STATUS:
                raise PageLoadError(f"{url} returned HTTP {status}")
            reason = f"HTTP {status}"
        except PlaywrightError as exc:   # network errors and timeouts
            reason = str(exc).splitlines()[0]
        if attempt == attempts:
            raise PageLoadError(f"{url} failed after {attempts} attempts: {reason}")
        wait = backoff * 2 ** (attempt - 1)
        print(f"[crawl]   attempt {attempt}/{attempts} failed ({reason}); "
              f"retrying in {wait:g}s", file=sys.stderr)
        await asyncio.sleep(wait)


def build_page_urls(site: dict) -> list[str]:
    name = site["name"]
    base = site["base_url"].rstrip("/")
    max_pages = int(site.get("max_pages", 1))
    if name == "books":
        urls = [f"{base}/index.html"]
        for n in range(2, max_pages + 1):
            urls.append(f"{base}/catalogue/page-{n}.html")
        return urls[:max_pages]
    elif name == "webscraper":
        root = "https://webscraper.io/test-sites/e-commerce/allinone"
        return [root]  # single demo page
    raise ValueError(f"Unknown site.name: {name!r}")


async def crawl(cfg: dict) -> list[Product]:
    site = cfg["site"]
    sc = cfg["scrape"]
    urls = build_page_urls(site)
    all_products: list[Product] = []
    # One timestamp per RUN (not per page): previous_prices() identifies the
    # previous run by MAX(scraped_at), so every row of a run must share it.
    run_ts = datetime.now(timezone.utc).isoformat()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=sc.get("headless", True))
        context = await browser.new_context(user_agent=sc.get("user_agent"))
        page = await context.new_page()
        for i, url in enumerate(urls):
            print(f"[crawl] ({i+1}/{len(urls)}) {url}")
            await goto_with_retry(page, url, sc)
            products = None
            if cfg.get("llm", {}).get("enabled"):
                html = await page.content()
                products = await parse_products_llm(html, cfg, site, run_ts)
            if products is None:  # LLM disabled OR failed -> deterministic path
                products = await parse_products_fallback(page, site, run_ts)
            print(f"[crawl]   parsed {len(products)} products")
            all_products.extend(products)
            if i < len(urls) - 1:
                await asyncio.sleep(sc.get("delay_between_pages_sec", 1.5))
        await browser.close()
    return all_products


# --------------------------------------------------------------------------
# Storage: SQLite + CSV + change detection
# --------------------------------------------------------------------------
def init_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS price_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id TEXT NOT NULL,
            name       TEXT,
            price      REAL,
            currency   TEXT,
            url        TEXT,
            source     TEXT,
            scraped_at TEXT NOT NULL
        )
    """)
    conn.commit()
    return conn


def previous_prices(conn: sqlite3.Connection) -> dict[str, float]:
    """Return the most recent price per product_id from the PREVIOUS run
    (i.e. the latest scraped_at timestamp already in the DB)."""
    row = conn.execute("SELECT MAX(scraped_at) FROM price_history").fetchone()
    last_ts = row[0] if row else None
    if not last_ts:
        return {}
    cur = conn.execute(
        "SELECT product_id, price FROM price_history WHERE scraped_at = ?",
        (last_ts,),
    )
    return {pid: price for pid, price in cur.fetchall() if price is not None}


def insert_run(conn: sqlite3.Connection, products: list[Product]) -> None:
    conn.executemany(
        """INSERT INTO price_history
           (product_id, name, price, currency, url, source, scraped_at)
           VALUES (:product_id, :name, :price, :currency, :url, :source, :scraped_at)""",
        [asdict(p) for p in products],
    )
    conn.commit()


def detect_changes(prev: dict[str, float], products: list[Product]) -> list[dict]:
    changes = []
    for p in products:
        if p.price is None:
            continue
        old = prev.get(p.product_id)
        if old is None:
            continue  # new product; not a "change"
        if abs(old - p.price) > 1e-9:
            diff = round(p.price - old, 2)
            pct = round((diff / old) * 100, 2) if old else None
            changes.append({
                "name": p.name,
                "url": p.url,
                "old_price": old,
                "new_price": p.price,
                "diff": diff,
                "pct_change": pct,
                "currency": p.currency,
                "direction": "UP" if diff > 0 else "DOWN",
            })
    return changes


def write_csv(path: Path, products: list[Product]) -> None:
    # utf-8-sig writes a BOM so Excel on Windows opens Vietnamese / £ / € correctly.
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["product_id", "name", "price", "currency", "url", "source", "scraped_at"])
        for p in products:
            w.writerow([p.product_id, p.name,
                        "" if p.price is None else p.price,
                        p.currency, p.url, p.source, p.scraped_at])


def write_changes_csv(path: Path, changes: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["name", "old_price", "new_price", "diff", "pct_change",
                    "currency", "direction", "url"])
        for c in changes:
            w.writerow([c["name"], c["old_price"], c["new_price"], c["diff"],
                        c["pct_change"], c["currency"], c["direction"], c["url"]])


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description="Demo e-commerce price scraper")
    ap.add_argument("--config", default="config.yaml")
    args = ap.parse_args()

    cfg = load_config(args.config)
    out = cfg["output"]
    data_dir = Path(out.get("data_dir", "data"))
    data_dir.mkdir(parents=True, exist_ok=True)

    csv_path = data_dir / out.get("csv_filename", "prices.csv")
    db_path = data_dir / out.get("sqlite_filename", "prices.db")
    changes_path = data_dir / out.get("changes_filename", "price_changes.csv")

    try:
        products = asyncio.run(crawl(cfg))
    except PageLoadError as exc:
        # Save nothing: a partial run would become the "previous run" and hide
        # changes on the missing pages. The last complete run stays the baseline.
        print(f"[main] ERROR: {exc}", file=sys.stderr)
        print("[main] Run aborted; nothing was saved.", file=sys.stderr)
        return 2
    if not products:
        print("[main] WARNING: 0 products parsed. Check selectors / site.", file=sys.stderr)

    conn = init_db(db_path)
    prev = previous_prices(conn)          # read BEFORE inserting this run
    insert_run(conn, products)
    changes = detect_changes(prev, products)
    conn.close()

    write_csv(csv_path, products)
    write_changes_csv(changes_path, changes)

    with_price = sum(1 for p in products if p.price is not None)
    print("-" * 60)
    print(f"[done] products scraped : {len(products)}")
    print(f"[done] with valid price : {with_price}")
    print(f"[done] price changes    : {len(changes)} "
          f"({'first run, baseline saved' if not prev else 'vs previous run'})")
    print(f"[done] CSV snapshot     : {csv_path}")
    print(f"[done] change report    : {changes_path}")
    print(f"[done] SQLite history   : {db_path}")
    if changes:
        print("-" * 60)
        for c in changes[:10]:
            print(f"  {c['direction']:4} {c['name'][:45]:45} "
                  f"{c['old_price']} -> {c['new_price']} ({c['pct_change']}%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
