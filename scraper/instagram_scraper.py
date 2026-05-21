"""
instagram_scraper.py
────────────────────
Uses a persistent Playwright browser context so your session survives
between runs.

Data extraction strategy
────────────────────────
Scrapes the Instagram profile directly from the rendered DOM using UI locators
and page evaluation after ensuring the elements have hydrated.

Login vs automation modes
─────────────────────────
The two execution modes are fully decoupled:
  --login  → headless=False, opens ONE page, waits for ENTER, then returns.
             The caller (main.py) exits immediately after; the scraping loop
             is NEVER entered, preventing the SingletonLock / multi-window crash.
  (normal) → headless=True, loads saved session, runs the sequential loop.
"""

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from playwright.async_api import BrowserContext, Page, Playwright, async_playwright

from scraper.utils import log_error, random_user_agent

USER_DATA_DIR = os.getenv("USER_DATA_DIR", "session/browser_profile")
BROWSER_EXECUTABLE_PATH = os.getenv("BROWSER_EXECUTABLE_PATH") or None
_PAGE_TIMEOUT = int(os.getenv("PAGE_TIMEOUT", "30000"))


class InstagramScraper:
    """Manages a persistent Playwright browser context for Instagram scraping."""

    def __init__(self) -> None:
        self._playwright: Optional[Playwright] = None
        self._context: Optional[BrowserContext] = None

    # ── Lifecycle ──────────────────────────────────────────────────────────────

    async def start(self, headless: bool = True) -> None:
        """
        Launch a persistent browser context.

        Parameters
        ----------
        headless : bool
            False → visible window (used for the manual login step).
            True  → background/headless mode (used for automation runs).
        """
        Path(USER_DATA_DIR).mkdir(parents=True, exist_ok=True)
        self._playwright = await async_playwright().start()

        launch_kwargs: Dict[str, Any] = {
            "user_data_dir": USER_DATA_DIR,
            "headless": headless,
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ],
            "user_agent": random_user_agent(),
        }
        if BROWSER_EXECUTABLE_PATH:
            launch_kwargs["executable_path"] = BROWSER_EXECUTABLE_PATH

        self._context = await self._playwright.chromium.launch_persistent_context(
            **launch_kwargs
        )
        # Mask the webdriver flag to reduce bot fingerprinting
        await self._context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )

    async def stop(self) -> None:
        """Close the browser context and stop Playwright."""
        if self._context:
            await self._context.close()
        if self._playwright:
            await self._playwright.stop()

    # ── Login flow (--login mode only) ────────────────────────────────────────

    async def login_and_save(self) -> None:
        """
        Open instagram.com in a visible window and wait for the user to log
        in manually. The session cookies are automatically persisted in
        USER_DATA_DIR by the persistent context; no explicit export needed.

        This method is ONLY called when the user runs `python main.py --login`.
        It opens exactly ONE page, waits for ENTER, closes cleanly, and
        returns — the caller is responsible for then calling stop() and exiting.
        """
        page: Page = await self._context.new_page()
        await page.goto(
            "https://www.instagram.com/accounts/login/",
            timeout=_PAGE_TIMEOUT,
        )
        print("\n🔐  Please log in to Instagram in the browser window.")
        print("    Complete any 2FA prompts too.")
        print("    Once you can see your Instagram home feed,")
        print("    return here and press ENTER…", end=" ", flush=True)
        input()
        await page.close()
        print("✅  Session saved to:", USER_DATA_DIR)
        print("    You can now run the scraper with:  python main.py\n")

    # ── Profile scraping ───────────────────────────────────────────────────────

    async def scrape_profile(self, username: str) -> Dict[str, Any]:
        """
        Scrape Instagram profile directly from rendered DOM.
        """
        profile: Dict[str, Any] = {
            "username": username,
            "profile_link": f"https://www.instagram.com/{username}/",
            "firstname": "",
            "followers_count": "",
            "bio": "",
            "website": "",
        }

        page: Page = await self._context.new_page()

        try:
            profile_url = f"https://www.instagram.com/{username}/"

            await page.goto(
                profile_url,
                wait_until="domcontentloaded",
                timeout=_PAGE_TIMEOUT,
            )

            # VERY IMPORTANT
            await page.wait_for_timeout(5000)
            print(await page.locator("header").inner_text())

            # Check login redirect
            current_url = page.url.lower()

            if "login" in current_url:
                log_error(username, "Redirected to login page")
                return profile

            # ── Extract full name ───────────────────────────
            try:
                name_locator = page.locator("header h2")

                if await name_locator.count() > 0:
                    full_name = await name_locator.first.inner_text()

                    if full_name:
                        profile["firstname"] = full_name.strip()

            except:
                pass

            # ── Extract bio ─────────────────────────────────
            try:
                bio_locator = page.locator("header section")

                if await bio_locator.count() > 0:
                    bio_text = await bio_locator.first.inner_text()

                    profile["bio"] = bio_text

            except:
                pass

            # ── Extract followers ───────────────────────────
            try:
                stats_text = await page.locator("header").inner_text()
                
                import re

                match = re.search(r"([\d,.]+[MK]?)\s+followers", stats_text, re.IGNORECASE)

                if match:

                    profile["followers_count"] = match.group(1)
            except:
                pass

            # ── Extract website ─────────────────────────────
            try:
                links = await page.locator("a").evaluate_all(
                    """els => els.map(el => el.href)"""
                )

                for link in links:

                    if (
                        link
                        and "instagram.com" not in link
                        and "facebook.com" not in link
                        and "threads.net" not in link
                        and "threads.com" not in link
                        and "meta.com" not in link
                        and "help.instagram.com" not in link
                        and "about.instagram.com" not in link
                    ):
                        profile["website"] = link
                        break

            except:
                pass

        except Exception as exc:
            log_error(username, f"Unexpected scrape_profile error: {exc}")

        finally:
            await page.close()

        return profile