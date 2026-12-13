# Scraping Policy

These are the rules I follow on every scraping project, including this demo.
If a project would require breaking one of them, I will tell you before
starting and suggest an alternative.

## What I collect

- **Public product data only:** names, prices, stock status, URLs, and similar
  catalog information.
- **No personal data (PII).** I do not collect names of individuals, emails,
  phone numbers, addresses, or user profiles.
- **Nothing behind a login, paywall, or CAPTCHA.** I do not log in to accounts
  or defeat access controls to reach data.

## How I collect it

- **I check `robots.txt` first.** Paths disallowed for crawlers are not scraped.
- **I review the site's Terms of Service.** If they prohibit automated access,
  I tell you in writing before any work begins, and the decision is yours.
- **I rate-limit requests.** Scrapers use delays between requests (this demo
  uses `delay_between_pages_sec`), and large jobs run during off-peak hours.
- **I use an official API when one exists.** It is usually more stable and
  clearly permitted.
- **I do not impersonate search-engine crawlers** such as Googlebot.

## Data quality

- **No fabricated values.** If a price cannot be read, it is stored as empty,
  never guessed. Missing data is reported, not hidden.

## What you receive

Each project comes with a short compliance note, for example:

```
Target: example-shop.com
robots.txt checked: YES. /products/ allowed; /account/ disallowed (not scraped)
Terms of Service reviewed: YES. No anti-scraping clause found (link, date)
Data scope: public product name, price, URL only. No personal data.
Rate limit: 1 request every 2 seconds, off-peak.
```

## Requests I decline

- Collecting emails, phone numbers, or other personal data
- Logging into accounts to extract data
- Bypassing CAPTCHAs or anti-bot protections
- Copying an entire product database for resale
- Any project that has to be hidden from the target site

## About this demo

The demo targets `books.toscrape.com` and `webscraper.io/test-sites`. Both sites
were built for scraping practice.

## Legal note

I am not a lawyer, and this policy is not legal advice. The rules on scraping
depend on the country and the site. For large or high-stakes projects, please
get your own legal review.
