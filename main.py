"""
main.py
───────
Entry point for the Instagram profile enrichment pipeline.

Usage
─────
  # First time — open browser, log in manually, save session, then EXIT:
  python main.py --login

  # All subsequent runs — fully headless automation:
  python main.py

Key design decisions (fixes)
────────────────────────────
1. Login and automation are FULLY DECOUPLED via two separate async functions
   (do_login / do_scrape).  --login NEVER touches the processing loop, so
   the browser profile directory is never opened twice, preventing
   ProcessSingleton / SingletonLock crashes.

2. Domain safety filter: profile["website"] is only visited if it is
   non-empty AND contains neither "instagram.com" nor "meta.com".
   This prevents the meta-redirect link trap from polluting results.
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set

import pandas as pd
from dotenv import load_dotenv

load_dotenv()

from scraper.extractors import extract_emails, extract_phones
from scraper.instagram_scraper import InstagramScraper
from scraper.utils import log_error, random_delay
from scraper.website_scraper import scrape_website

# ── Config ─────────────────────────────────────────────────────────────────────
INPUT_FILE = Path(os.getenv("INPUT_FILE", "data/input.xlsx"))
OUTPUT_FILE = Path(os.getenv("OUTPUT_FILE", "data/output.xlsx"))
CHECKPOINT_EVERY = int(os.getenv("CHECKPOINT_EVERY", "3"))

OUTPUT_COLUMNS = [
    "username",
    "profile_link",
    "firstname",
    "followers_count",
    "email",
    "phonenumber",
]

# Domains that must never be visited as "external websites" — they are
# Instagram/Meta infrastructure pages, not user-owned sites.
_BLOCKED_WEBSITE_DOMAINS = ("instagram.com", "meta.com")


# ── Checkpoint helpers ─────────────────────────────────────────────────────────
def load_processed_usernames() -> Set[str]:
    """Return the set of usernames already present in output.xlsx."""
    if not OUTPUT_FILE.exists():
        return set()
    try:
        df = pd.read_excel(OUTPUT_FILE, dtype=str)
        if "username" in df.columns:
            return set(df["username"].dropna().str.strip().str.lower())
    except Exception:
        pass
    return set()


def load_existing_output() -> pd.DataFrame:
    """Load existing output rows, or return an empty DataFrame with correct columns."""
    if OUTPUT_FILE.exists():
        try:
            return pd.read_excel(OUTPUT_FILE, dtype=str)
        except Exception:
            pass
    return pd.DataFrame(columns=OUTPUT_COLUMNS)


def save_output(df: pd.DataFrame) -> None:
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(OUTPUT_FILE, index=False)


def _is_safe_website(url: str) -> bool:
    """
    Return True only when *url* is non-empty and does not belong to a
    blocked domain (instagram.com, meta.com).

    These domains appear in the HTML of Instagram's login-wall / error pages
    via <meta> redirect tags and must never be visited as a user's website.
    """
    if not url or not url.startswith("http"):
        return False
    url_lower = url.lower()
    return not any(domain in url_lower for domain in _BLOCKED_WEBSITE_DOMAINS)


# ── Core per-username processing ───────────────────────────────────────────────
async def process_username(
    username: str,
    scraper: InstagramScraper,
) -> Optional[Dict[str, str]]:
    """
    Scrape one Instagram profile, optionally visit its external website,
    and extract emails + phone numbers from combined text.

    Returns a dict with OUTPUT_COLUMNS keys, or None on unrecoverable error.
    """
    print(f"\n  ➜  Scraping @{username} …")

    # 1. Fetch Instagram JSON data layer
    profile = await scraper.scrape_profile(username)

    # 2. Visit external website only if it passes the domain safety check
    raw_text = ""
    website = profile.get("website", "")
    if _is_safe_website(website):
        print(f"     🌐  Visiting website: {website}")
        page = await scraper._context.new_page()
        try:
            raw_text = await scrape_website(page, website, username)
        finally:
            await page.close()
    elif website:
        # URL present but blocked — log so the operator can review
        print(f"     ⛔  Skipping blocked/internal domain: {website}")

    # 3. Combine bio text + website text for extraction
    combined_text = " ".join(filter(None, [profile.get("bio", ""), raw_text]))

    # 4. Run regex extractors
    emails = extract_emails(combined_text)
    phones = extract_phones(combined_text)

    row: Dict[str, str] = {
        "username": username,
        "profile_link": profile.get("profile_link", f"https://www.instagram.com/{username}/"),
        "firstname": profile.get("firstname", ""),
        "followers_count": profile.get("followers_count", ""),
        "email": "; ".join(emails),
        "phonenumber": "; ".join(phones),
    }

    print(
        f"     ✔  name={row['firstname']!r}  "
        f"followers={row['followers_count']!r}  "
        f"emails={emails}  phones={phones}"
    )
    return row


# ── Login mode ─────────────────────────────────────────────────────────────────
async def do_login() -> None:
    """
    Open a VISIBLE browser, navigate to the Instagram login page, wait for
    the user to complete login manually, save the session, and exit cleanly.

    This function never touches the scraping loop — it is the only thing
    that runs when `python main.py --login` is invoked.
    """
    scraper = InstagramScraper()
    await scraper.start(headless=False)   # visible window for manual login
    try:
        await scraper.login_and_save()
    finally:
        await scraper.stop()
    # Explicit exit: guarantees we never fall into do_scrape() accidentally
    sys.exit(0)


# ── Automation / scraping mode ─────────────────────────────────────────────────
async def do_scrape() -> None:
    """
    Load the saved browser session (headless) and sequentially process all
    usernames from input.xlsx that have not yet been written to output.xlsx.
    """
    # ── Read input ─────────────────────────────────────────────────────────────
    if not INPUT_FILE.exists():
        print(f"❌  Input file not found: {INPUT_FILE}")
        sys.exit(1)

    input_df = pd.read_excel(INPUT_FILE, dtype=str)
    username_col = input_df.columns[0]
    all_usernames: List[str] = (
        input_df[username_col].dropna().str.strip().str.lstrip("@").tolist()
    )
    print(f"📋  Loaded {len(all_usernames)} usernames from {INPUT_FILE}")

    # ── Checkpoint resume ──────────────────────────────────────────────────────
    processed = load_processed_usernames()
    remaining = [u for u in all_usernames if u.lower() not in processed]
    print(f"✅  Already processed: {len(processed)}  |  Remaining: {len(remaining)}")

    if not remaining:
        print("🎉  All usernames already processed. Nothing to do.")
        return

    output_df = load_existing_output()
    pending_rows: List[Dict[str, str]] = []

    # ── Launch headless browser with saved session ─────────────────────────────
    scraper = InstagramScraper()
    await scraper.start(headless=True)

    try:
        for idx, username in enumerate(remaining, start=1):
            print(f"\n[{idx}/{len(remaining)}]", end="")
            try:
                row = await process_username(username, scraper)
                if row:
                    pending_rows.append(row)
            except Exception as exc:
                log_error(username, f"Unhandled exception in main loop: {exc}")

            # ── Checkpoint save ────────────────────────────────────────────────
            if len(pending_rows) >= CHECKPOINT_EVERY:
                output_df = pd.concat(
                    [output_df, pd.DataFrame(pending_rows, columns=OUTPUT_COLUMNS)],
                    ignore_index=True,
                )
                save_output(output_df)
                print(f"\n  💾  Checkpoint saved ({len(output_df)} rows total in {OUTPUT_FILE})")
                pending_rows.clear()

            # ── Anti-ban delay (skip after the very last item) ─────────────────
            if idx < len(remaining):
                await random_delay()

        # ── Final save for any remaining pending rows ──────────────────────────
        if pending_rows:
            output_df = pd.concat(
                [output_df, pd.DataFrame(pending_rows, columns=OUTPUT_COLUMNS)],
                ignore_index=True,
            )
            save_output(output_df)

        print(f"\n\n🎉  Done! Results saved to {OUTPUT_FILE}  ({len(output_df)} rows)")

    finally:
        await scraper.stop()


# ── CLI entry point ────────────────────────────────────────────────────────────
def main() -> None:
    parser = argparse.ArgumentParser(
        description="Instagram profile data enrichment scraper"
    )
    parser.add_argument(
        "--login",
        action="store_true",
        help=(
            "Open a visible browser window so you can log in to Instagram manually. "
            "Saves the session and exits — does NOT start scraping."
        ),
    )
    args = parser.parse_args()

    # Route to the correct coroutine — login and scrape are NEVER mixed
    if args.login:
        asyncio.run(do_login())
    else:
        asyncio.run(do_scrape())


if __name__ == "__main__":
    main()
