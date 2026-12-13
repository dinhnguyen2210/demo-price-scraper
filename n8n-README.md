# n8n Price-Alert Workflow — Setup Guide

This guide explains how to import and run `n8n-price-alert-workflow.json`, an
automation that **runs the Python scraper on a schedule, detects price
changes, and sends a Telegram and/or email alert** when something moves.

> **Test status (2026-12-13, n8n 2.50.9):** the chain from *Run Scraper*
> through *Pick Message* was run locally with a forced price change, and
> worked. The LLM step was run **without** an API key, so only its fallback
> path (raw change table) has been tested. **Telegram Alert** was run end to end
> on the same day and delivered a real message to Telegram (screenshot:
> `docs/telegram_alert.png`). **Send Email** has not been run yet: it needs SMTP credentials.
>
> Fixes made during that test: *Read Changes CSV* now uses the current
> "Read/Write Files from Disk" node; *Parse CSV* uses the `csv` operation; and
> *Summarize Changes* strips the UTF-8 BOM from the CSV header (without that, the
> first column is read as `\uFEFFname`, every row is skipped, and no alert is
> ever sent).

---

## What the workflow does

```
Schedule Trigger        every 6 hours (configurable)
      │
      ▼
Run Scraper             Execute Command:
      │                 cd /data/demo-price-scraper && python scraper.py
      ▼
Read Changes CSV        reads data/price_changes.csv (written by the scraper)
      │
      ▼
Parse CSV               CSV → JSON rows
      │
      ▼
Summarize Changes       Code node: builds one human-readable summary string
      │
      ▼
Any Changes?            IF count > 0
      │ true
      ├──────────────► Telegram Alert   (send summary)
      └──────────────► Send Email       (send summary)
                       (false branch = do nothing)
```

**Why it reads a CSV instead of the script's stdout:** `scraper.py` prints
human-readable progress logs to stdout, *not* clean JSON. So the reliable
contract between the two tools is the **`data/price_changes.csv`** file the
scraper writes every run. The workflow runs the scraper, then reads that file.
This is more robust than parsing stdout.

---

## Prerequisites

1. **n8n** running (self-hosted via Docker recommended, or n8n Desktop).
2. **Python + the scraper** installed and runnable *inside the same
   environment n8n executes commands in*. This is the part people miss:
   - If n8n runs in Docker, Python and the scraper must be available **inside
     that container** (or a sidecar), and `/data/demo-price-scraper` must be
     mounted there.
   - The default n8n Docker image does **not** include Python or Chromium.
     See the Docker section below.
3. A **Telegram bot** and/or **SMTP email** credentials if you want alerts.

---

## Quick start: n8n on this machine, no Docker

This is the setup that was tested. Running n8n directly on the host avoids the
Python/Chromium-in-Docker problem below, because *Run Scraper* can call the
scraper's own `.venv`.

1. Requirements: Node.js 24+ (n8n 2.x refuses older versions) and n8n
   (`npm install -g n8n`). The scraper must already run on its own, from a
   `.venv` in this folder (see `README.md`).
2. Start n8n from this folder:
   ```bash
   export N8N_LISTEN_ADDRESS=127.0.0.1               # only reachable from this machine
   export NODES_EXCLUDE='[]'                          # n8n 2.x disables Execute Command by default
   export N8N_RESTRICT_FILE_ACCESS_TO="$PWD/data"     # file nodes may only read here
   export N8N_BLOCK_ENV_ACCESS_IN_NODE=false          # the workflow reads $env.TELEGRAM_CHAT_ID
   export TELEGRAM_CHAT_ID=123456789                  # your chat id, for Telegram alerts
   n8n start
   ```
   Then open http://localhost:5678.
3. Import `n8n-price-alert-workflow.json` and change two paths to this folder:
   - **Run Scraper** → `cd /path/to/demo-price-scraper && .venv/bin/python scraper.py --config config.yaml`
   - **Read Changes CSV** → `/path/to/demo-price-scraper/data/price_changes.csv`
4. Continue at Step 3. Steps 1–2 are only for the Docker setup.

## Step 1 — Make Python + the scraper reachable by n8n

The cleanest approach is a custom image or a mounted volume. Minimal example
`docker-compose.yml`:

```yaml
services:
  n8n:
    image: n8nio/n8n:latest
    ports:
      - "5678:5678"
    environment:
      - N8N_SECURE_COOKIE=false
      - TELEGRAM_CHAT_ID=${TELEGRAM_CHAT_ID}
    volumes:
      - ./n8n-data:/home/node/.n8n
      # mount your scraper so the Execute Command node can run it:
      - ./demo-price-scraper:/data/demo-price-scraper
```

> The stock `n8nio/n8n` image is Alpine-based and has **no Python/Chromium**.
> Two options:
> - **(A) Recommended:** run the scraper in its **own** container on a schedule
>   (cron) and have n8n only read the resulting `price_changes.csv` — skip the
>   "Run Scraper" node. Simplest and most reliable.
> - **(B)** Build a custom image `FROM n8nio/n8n` that installs Python +
>   Playwright + Chromium. Heavier; Chromium in Alpine needs extra packages.
>
> Pick (A) if you just want alerts working fast. The import still works either
> way — just disable/delete the "Run Scraper" node for option (A).

Confirm the scraper runs on its own first:

```bash
cd demo-price-scraper
python scraper.py --config config.yaml
# must produce data/price_changes.csv
```

---

## Step 2 — Import the workflow

1. Open n8n → top-right **⋮** → **Import from File**.
2. Select `n8n-price-alert-workflow.json`.
3. The 10 nodes appear, already wired together.

---

## Step 3 — Set credentials & variables

The JSON uses placeholders you must replace:

| Node | Field | Replace with |
|---|---|---|
| **Run Scraper** | command path | your real path to `demo-price-scraper` |
| **Read Changes CSV** | filePath | your real path to `data/price_changes.csv` |
| **Telegram Alert** | credential | create a **Telegram** credential (bot token from @BotFather) |
| **Telegram Alert** | chatId | set env var `TELEGRAM_CHAT_ID`, or hard-code your chat id |
| **Send Email** | credential | create an **SMTP** credential |
| **Send Email** | fromEmail / toEmail | your real addresses |

**Getting a Telegram chat id:** message your bot once, then open
`https://api.telegram.org/bot<TOKEN>/getUpdates` and read `chat.id`.

> You can keep **only** Telegram **or** only Email — just delete the node you
> don't want. Both are wired to the IF-true branch.

---

## Step 4 — Test before scheduling

1. Open the **Schedule Trigger** → **Execute Node** won't fire downstream on its
   own, so instead click **Test workflow** (bottom bar) to run the whole chain
   once manually.
2. Watch each node go green. If **Any Changes?** sends you down the false branch,
   that just means no price changed since the last run — expected on a first or
   unchanged run.
3. To force an alert for testing, change a stored price so the next run detects
   a diff (see `README.md` → "Testing change detection").

---

## Step 5 — Activate

Toggle the workflow **Active** (top-right). The Schedule Trigger now fires every
6 hours. Adjust the interval in the Schedule Trigger node (e.g. hourly, or a
fixed cron expression).

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| "command not found: python" | n8n container has no Python | use option (A), or build custom image |
| Read Changes CSV fails | wrong path / scraper didn't write file | run scraper manually first; fix `filePath` |
| Run Scraper fails, exit code 2 | a page still failed to load after `max_retries` retries (network down, site down) | check the error in the node's stderr; nothing was saved, so the next run compares against the last complete run |
| Telegram node red | missing/invalid bot credential | recreate Telegram credential, check token |
| No alert but prices changed | IF condition / empty CSV | open Parse CSV output, check rows exist |
| Node shows "unknown type" | n8n version mismatch | update n8n, or re-add that node manually |

---

## Security notes

- Never commit your Telegram bot token or SMTP password — use n8n credentials
  or environment variables (`TELEGRAM_CHAT_ID` is referenced via `$env`).
- If exposing n8n to the internet, put it behind HTTPS + auth.

---

## LLM summary (Anthropic)

Between **Any Changes?** (true branch) and the Telegram/Email nodes there are now
two extra nodes:

```
Any Changes? ──true──► Anthropic Summary (LLM) ──► Pick Message ──► Telegram Alert
                                                              └────► Send Email
```

- **Anthropic Summary (LLM)** — an HTTP Request node that POSTs the raw change
  list to `https://api.anthropic.com/v1/messages` and asks Claude to write a
  short summary. The summary is in **English** by default; to change it, set an
  n8n variable `SUMMARY_LANGUAGE` (e.g. `Vietnamese`, `German`). If your n8n plan
  has no Variables, edit the language directly in the node's JSON body.
- **Pick Message** — a Code node that uses the LLM text if the call succeeded,
  or **falls back to the raw change table** if the call failed/returned nothing.

### 1. Create the Header Auth credential

1. n8n → **Credentials** → **New** → search **"Header Auth"**.
2. Fill:
   - **Name (header name):** `x-api-key`
   - **Value:** your Anthropic API key (`sk-ant-...`)
3. Save (e.g. name it "Anthropic x-api-key").

> The `anthropic-version: 2023-06-01` and `content-type: application/json`
> headers are already set inside the node, so the credential only needs to
> carry the `x-api-key` header.

### 2. Attach the credential to the node

1. Open the **Anthropic Summary (LLM)** node.
2. Under **Authentication** it is set to *Generic Credential Type → Header Auth*.
3. In **Header Auth** pick the credential you just created
   (replace the `REPLACE_WITH_ANTHROPIC_HEADER_AUTH_CRED_ID` placeholder).

### 3. Change the model

The model is read from an n8n variable with a safe default:

```
$vars.ANTHROPIC_MODEL || 'claude-haiku-5-5'
```

Either set a variable **ANTHROPIC_MODEL** (Settings → Variables) or edit the
`model` value directly in the node's JSON body. Any current Claude model id
works (e.g. a Sonnet id for higher quality at higher cost).

> ℹ️ Model ids change over time — **verify the exact current id in the official
> Anthropic docs** before relying on it.

### 4. Fallback behaviour when the LLM fails

The **Anthropic Summary (LLM)** node has `onError: continueRegularOutput`
(the n8n "Continue (using error output)" / continueOnFail behaviour). So if the
API is down, the key is wrong, or you hit a rate limit, the workflow **does not
stop** — it passes the (error) item on to **Pick Message**, which detects that
there is no usable `content[0].text` (or an `error` field) and sends the
**raw deterministic change table** built by *Summarize Changes* instead.

Result: you always get an alert. Only the *wording* degrades (plain table
instead of a polished summary) — no change is ever lost and no
number is fabricated.

### 5. Switch to OpenAI instead of Anthropic

If you prefer OpenAI, change the **Anthropic Summary (LLM)** node:

1. **URL:** `https://api.openai.com/v1/chat/completions`
2. **Credential (Header Auth):**
   - **Name:** `Authorization`
   - **Value:** `Bearer YOUR_OPENAI_API_KEY`
   - Remove the `anthropic-version` header (harmless if left, but unused).
3. **JSON body** — use the OpenAI chat shape:
   ```json
   {
     "model": "gpt-4o-mini",
     "max_tokens": 400,
     "messages": [
       { "role": "system", "content": "You write short price-change alerts in English. Be concise, use bullet points. Do not invent numbers." },
       { "role": "user", "content": "Summarize the following price changes in English:\n\n{{ $json.summary }}" }
     ]
   }
   ```
4. **Pick Message** — OpenAI returns the text at a different path. Change the
   extraction line from the Anthropic shape:
   ```js
   // Anthropic:
   llmText = (item.content[0].text || '').trim();
   ```
   to the OpenAI shape:
   ```js
   // OpenAI:
   llmText = (item.choices[0].message.content || '').trim();
   ```
   The fallback logic stays the same — if `llmText` is empty or there is an
   `error`, it sends the raw table.

> Both providers use the same **Header Auth** credential mechanism; only the
> header name/value, the URL, the body shape, and the one response-path line in
> *Pick Message* differ.
