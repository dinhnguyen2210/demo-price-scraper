# Ethical & Legal Scraping Policy

Read this before scraping any real client site. Following these rules keeps you
out of legal trouble, keeps clients happy, and is a **selling point** you can put
in your proposals ("I scrape ethically and only public data").

## The non-negotiable rules

1. **No PII.** Never collect personal data — names of individuals, emails, phone
   numbers, addresses, profile data. Price/catalog/product data only. PII
   triggers GDPR/CCPA and most platform bans.
2. **Respect `robots.txt`.** Check `https://TARGET/robots.txt` first. If a path is
   `Disallow`ed for your user-agent, don't scrape it. Document this for the client.
3. **Respect Terms of Service.** Some sites explicitly forbid automated access.
   If the client wants a site whose ToS forbids scraping, tell them in writing
   and let them decide — do not hide it.
4. **Only public data.** Nothing behind a login, paywall, or CAPTCHA that you'd
   have to defeat. Logging in to scrape is a ToS violation on most platforms.
5. **Rate-limit politely.** Add delays between requests (this kit uses
   `delay_between_pages_sec`). Don't hammer a server — it's rude and gets you
   blocked. Scrape during off-peak hours for big jobs.
6. **Identify honestly where appropriate.** Use a real, descriptive user-agent
   for cooperative sites. Don't impersonate Googlebot.
7. **Prefer official APIs.** If the target has a public API (many marketplaces
   do), use it instead of scraping. It's more stable and usually allowed.

## Legal reality (not legal advice)

- Scraping **public** data is broadly defensible in several jurisdictions
  (e.g. the *hiQ v. LinkedIn* line of cases in the US on public data), **but**
  this is unsettled and jurisdiction-dependent. ToS breach, copyright, and
  database rights can still apply.
- **You are in Vietnam serving global clients** — the client's jurisdiction and
  the target site's jurisdiction both matter. When in doubt, keep scope to
  public product/price data and document your diligence.
- **I am not a lawyer and this is not legal advice.** For high-stakes or
  large-scale projects, the client should get their own legal sign-off.

## Red-flag requests to decline (or push back on)

| Request | Why it's a problem |
|---|---|
| "Scrape all user emails/phone numbers" | PII — GDPR/CCPA risk, platform ban |
| "Log into this account and pull data" | ToS violation, possible CFAA-type exposure |
| "Bypass their CAPTCHA / anti-bot at scale" | Adversarial; signals they're ignoring ToS |
| "Copy their whole product database to resell" | Copyright / database-rights risk |
| "Scrape but don't tell them" | If it needs hiding, that's the answer |

Declining these **builds trust** and filters out clients who'll get you banned.

## How to document diligence for a client

For each project, give the client a short note:

```
Target: example-shop.com
robots.txt checked: YES — /products/ is allowed, /account/ is disallowed (not scraped)
ToS reviewed: YES — no explicit anti-scraping clause found (link, date)
Data scope: public product name + price + URL only. No PII.
Rate limit: 1 request / 2s, off-peak.
```

This takes 10 minutes and makes you look like a professional, not a cowboy.

## In this kit

- The demo targets (`books.toscrape.com`, `webscraper.io/test-sites`) are
  **explicitly built for scraping practice** — safe and legal to use as portfolio
  demos.
- `config.yaml` ships with a polite delay and a descriptive user-agent.
- The scraper **never fabricates missing data** — a missing price is recorded as
  empty/NULL, not guessed.
