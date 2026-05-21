"""
website_scraper.py
──────────────────
Visits an external website linked in an Instagram bio and harvests
visible text (for email/phone extraction) from the homepage plus up
to MAX_CONTACT_PAGES discovered contact/about pages.
"""

import os
import re
from typing import List, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from playwright.async_api import Page

from scraper.utils import log_error, nav_delay

MAX_CONTACT_PAGES = int(os.getenv("MAX_CONTACT_PAGES", "2"))
PAGE_TIMEOUT = int(os.getenv("PAGE_TIMEOUT", "30000"))

# Keywords that suggest a contact or about page
_CONTACT_KEYWORDS = re.compile(
    r"(contact|about|reach|get.in.touch|support|help|faq|team|impress|kontakt)",
    re.IGNORECASE,
)


def _same_domain(base_url: str, href: str) -> bool:
    """Return True if *href* belongs to the same domain as *base_url*."""
    base_host = urlparse(base_url).netloc.lstrip("www.")
    href_host = urlparse(href).netloc.lstrip("www.")
    # relative links have no netloc
    return href_host == "" or href_host == base_host


def _discover_contact_links(html: str, base_url: str) -> List[str]:
    """
    Parse *html* and return absolute URLs of internal links whose
    href or link text contain a contact/about keyword.
    """
    soup = BeautifulSoup(html, "lxml")
    found: List[str] = []
    seen: set = set()

    for tag in soup.find_all("a", href=True):
        href: str = tag["href"].strip()
        text: str = tag.get_text(" ", strip=True)

        # Skip anchors, mailto, tel, javascript
        if href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue

        absolute = urljoin(base_url, href)

        if not _same_domain(base_url, absolute):
            continue
        if absolute in seen:
            continue

        if _CONTACT_KEYWORDS.search(href) or _CONTACT_KEYWORDS.search(text):
            seen.add(absolute)
            found.append(absolute)

    return found[:MAX_CONTACT_PAGES]


async def _fetch_text(page: Page, url: str) -> str:
    """Navigate to *url* and return all visible body text."""
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT)
        html = await page.content()
        soup = BeautifulSoup(html, "lxml")
        # Remove script / style noise
        for tag in soup(["script", "style", "noscript", "meta", "head"]):
            tag.decompose()
        return soup.get_text(" ", strip=True)
    except Exception:
        return ""


async def scrape_website(page: Page, website_url: str, username: str) -> str:
    """
    Visit *website_url* and up to MAX_CONTACT_PAGES internal contact/about pages.
    Returns all harvested text concatenated, ready for email/phone extraction.
    """
    if not website_url:
        return ""

    all_text: List[str] = []

    try:
        # ── 1. Homepage ────────────────────────────────────────────────────────
        await page.goto(website_url, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT)
        homepage_html = await page.content()
        homepage_text = BeautifulSoup(homepage_html, "lxml").get_text(" ", strip=True)
        all_text.append(homepage_text)

        # ── 2. Discover & visit contact/about pages ────────────────────────────
        contact_links = _discover_contact_links(homepage_html, website_url)
        for link in contact_links:
            await nav_delay()
            text = await _fetch_text(page, link)
            if text:
                all_text.append(text)

    except Exception as exc:
        log_error(username, f"website_scraper error for {website_url}: {exc}")

    return " ".join(all_text)
