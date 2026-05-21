# Instagram Profile Enrichment Scraper

Automatically enriches a list of Instagram usernames (from an Excel sheet) with
publicly available data: full name, follower count, email address, and phone number.

```
instagram_scraper/
├── main.py                   ← Entry point
├── requirements.txt
├── .env                      ← Configuration
├── README.md
├── scraper/
│   ├── __init__.py
│   ├── instagram_scraper.py  ← Instagram page scraper (persistent session)
│   ├── website_scraper.py    ← External website contact-page crawler
│   ├── extractors.py         ← Email & phone regex extraction
│   └── utils.py              ← Delays, user-agents, error logging
└── data/
    ├── input.xlsx            ← Your input file (username column)
    └── output.xlsx           ← Generated output (auto-created)
```

---

## 1 · Requirements

|     Dependency        |         Purpose          |
|-----------------------|--------------------------|
| Python 3.10+          | Runtime                  |
| playwright            | Async browser automation |
| pandas / openpyxl     | Excel read/write         |
| beautifulsoup4 + lxml | HTML parsing             |
| python-dotenv         | `.env` loading           |

---

## 2 · Installation

### 2.1 Create and activate a virtual environment

```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate

# Windows
python -m venv .venv
.venv\Scripts\activate
```

### 2.2 Install Python dependencies

```bash
pip install -r requirements.txt
```

### 2.3 Install Playwright's Chromium browser

```bash
playwright install chromium
```

> Only Chromium is required; you can skip the other browsers.

---

## 3 · Configuration

Open `.env` and adjust values to your needs:

```dotenv
# Input / output paths (relative to project root)
INPUT_FILE=data/input.xlsx
OUTPUT_FILE=data/output.xlsx

# Where the browser session (cookies) is stored
USER_DATA_DIR=session/browser_profile

# Random delay between profiles — increase if you get rate-limited
MIN_DELAY=4
MAX_DELAY=12

# How often to write a checkpoint to output.xlsx
CHECKPOINT_EVERY=3
```

---

## 4 · Prepare your input file

Place your Excel file at `data/input.xlsx`.
The **first column** must contain Instagram usernames (with or without `@`).

|   username   |
|--------------|
| cristiano    |
| @kyliejenner |
| leomessi     |

To generate a small sample file for testing:

```bash
python create_sample_input.py
```

---

## 5 · First run — Log in to Instagram manually

Because Instagram aggressively blocks headless browsers that are not logged in,
you must log in **once** with a real account. The session is then saved locally
and reused on every subsequent automated run.

```bash
python main.py --login
```

1. A visible Chrome/Chromium window opens.
2. Log in to Instagram normally (handle any 2FA prompts too).
3. Once you are on the Instagram home feed, **return to your terminal** and press **Enter**.
4. The session is saved to `session/browser_profile/`.

> **Security note**: Never share the `session/browser_profile/` directory — it contains
> your authentication cookies.

---

## 6 · Automation run

After saving the session, run the scraper headlessly:

```bash
python main.py
```

Progress is printed to the terminal:

```
📋  Loaded 1000 usernames from data/input.xlsx
✅  Already processed: 0  |  Remaining: 1000

[1/1000] ➜  Scraping @cristiano …
     🌐  Visiting website: https://www.cristianoronaldo.com
     ✔  name='Cristiano'  followers='638000000'  emails=[]  phones=[]

  💾  Checkpoint saved (3 rows total in data/output.xlsx)
…
🎉  Done! Results saved to data/output.xlsx  (1000 rows)
```

### Resume after interruption

If the script stops (network error, power cut, etc.) just run it again.
It reads `data/output.xlsx`, detects which usernames are already done,
and continues from where it left off — **no duplicate work**.

---

## 7 · Output format

`data/output.xlsx` contains one row per username:

| username  |           profile_link               | firstname | followers_count | email | phonenumber |
|-----------|--------------------------------------|-----------|-----------------|-------|-------------|
| cristiano | https://www.instagram.com/cristiano/ | Cristiano | 638M            |       |             |
| johndoe   | https://www.instagram.com/johndoe/   | John      | 4.2k            |       |             |

When multiple emails or phone numbers are found, they are separated by `; `.

---

## 8 · Error handling

- If a profile fails for any reason the error is logged to `logs/errors.txt`
  and the script moves on to the next username without stopping.
- Errors are timestamped and include the username and exception message.

---

## 9 · Best practices to avoid Instagram rate limits

| Practice | Why it helps |
|---|---|
| Use a **real, established** Instagram account | Brand-new or empty accounts trigger suspicion faster |
| Keep `MIN_DELAY` ≥ 4 seconds | Mimics human reading speed between profiles |
| Run during off-peak hours | Less competing traffic on Instagram's servers |
| Process in batches of **200–300** per day | Stays well below observed soft limits |
| Avoid running from a **cloud VPS / datacenter IP** | Instagram recognises and blocks datacenter ranges; use a residential IP or your home connection |
| Do **not** share the session directory | One session per machine; multiple concurrent logins from the same account can trigger security locks |
| Rotate between accounts if scraping at scale | Spread the load across several accounts |

---

## 10 · Troubleshooting

| Symptom | Fix |
|---|---|
| Browser opens to the login page every time | Session was not saved — rerun `python main.py --login` |
| All profiles return empty data | Instagram changed its HTML structure; open a profile manually and inspect the page source to update selectors in `instagram_scraper.py` |
| `playwright install` fails behind a proxy | Set `HTTPS_PROXY` env var before running the install command |
| `data/input.xlsx` not found | Check the `INPUT_FILE` path in `.env`; paths are relative to the project root |
| Many `404` errors | Usernames may be misspelled, private, or the account deleted |

---

## 11 · Legal & ethical notice

This tool only accesses **publicly visible** information on Instagram profiles —
the same data any logged-in user can see in a browser. It does **not** bypass
authentication, access private profiles, or use any undocumented private API.

Use responsibly and in accordance with Instagram's Terms of Service and the
applicable laws of your jurisdiction (GDPR, CCPA, etc.).
