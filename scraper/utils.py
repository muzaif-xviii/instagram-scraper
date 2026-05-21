"""
utils.py
────────
Shared helpers: random delays, user-agent rotation, and error logging.
"""

import asyncio
import os
import random
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

# ── Configurable delays ────────────────────────────────────────────────────────
MIN_DELAY = float(os.getenv("MIN_DELAY", "4"))
MAX_DELAY = float(os.getenv("MAX_DELAY", "12"))
MIN_NAV_DELAY = float(os.getenv("MIN_NAV_DELAY", "1"))
MAX_NAV_DELAY = float(os.getenv("MAX_NAV_DELAY", "3"))
ERROR_LOG = Path(os.getenv("ERROR_LOG", "logs/errors.txt"))

# ── User-Agent pool ────────────────────────────────────────────────────────────
USER_AGENTS = [
    # Chrome 124 – Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    # Chrome 124 – macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    # Firefox 125 – Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) "
    "Gecko/20100101 Firefox/125.0",
    # Firefox 125 – macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14.4; rv:125.0) "
    "Gecko/20100101 Firefox/125.0",
    # Edge 124 – Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0",
    # Safari 17 – macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
]


def random_user_agent() -> str:
    """Return a random user-agent string from the pool."""
    return random.choice(USER_AGENTS)


async def random_delay(min_s: Optional[float] = None, max_s: Optional[float] = None) -> None:
    """Async sleep for a random duration to mimic human pacing."""
    lo = min_s if min_s is not None else MIN_DELAY
    hi = max_s if max_s is not None else MAX_DELAY
    await asyncio.sleep(random.uniform(lo, hi))


async def nav_delay() -> None:
    """Short delay used between page navigations within the same site."""
    await asyncio.sleep(random.uniform(MIN_NAV_DELAY, MAX_NAV_DELAY))


def log_error(username: str, message: str) -> None:
    """Append a timestamped error entry to the error log file."""
    ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    entry = f"[{timestamp}] username={username!r} | {message}\n"
    with ERROR_LOG.open("a", encoding="utf-8") as fh:
        fh.write(entry)
    print(f"  ⚠️  Error logged: {message}")
