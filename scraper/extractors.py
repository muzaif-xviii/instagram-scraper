"""
extractors.py
─────────────
Regex-based extraction of emails and phone numbers from raw text.
"""

import re
from typing import List

# ── Email ──────────────────────────────────────────────────────────────────────
_EMAIL_RE = re.compile(
    r"""(?:[a-zA-Z0-9!#$%&'*+/=?^_`{|}~-]+
         (?:\.[a-zA-Z0-9!#$%&'*+/=?^_`{|}~-]+)*
         |"(?:[\x01-\x08\x0b\x0c\x0e-\x1f\x21\x23-\x5b\x5d-\x7f]
              |\\[\x01-\x09\x0b\x0c\x0e-\x7f])*")
        @
        (?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+
        [a-zA-Z]{2,}""",
    re.VERBOSE,
)

# Common obfuscation replacements used in bios
_OBFUSCATION_MAP = {
    " [at] ": "@", "[at]": "@", " at ": "@",
    " [dot] ": ".", "[dot]": ".", " dot ": ".",
    "(at)": "@", "(dot)": ".",
}

# ── Phone ──────────────────────────────────────────────────────────────────────
# Matches numbers with optional country code, spaces, dashes, dots, parentheses.
# Requires at least 7 digits to avoid false positives.
_PHONE_RE = re.compile(
    r"""(?:
        (?:\+?\d{1,3}[\s.\-])?   # Fixed dash range: [\s.\-]
        (?:(?:\(\d{2,4}\)|\d{2,4})[\s.\-])? # Fixed parenthesis layout and dash range
        \d{3,4}[\s.\-]\d{3,4}   # Fixed dash range
    )""",
    re.VERBOSE,
)

# Exclude strings that are clearly not phone numbers (zip codes, years, etc.)
_MIN_DIGITS = 10


def _deobfuscate(text: str) -> str:
    """Replace common email obfuscation patterns with actual characters."""
    for pattern, replacement in _OBFUSCATION_MAP.items():
        text = text.replace(pattern, replacement)
    return text


def extract_emails(text: str) -> List[str]:
    """Return a deduplicated list of email addresses found in *text*."""
    if not text:
        return []
    cleaned = _deobfuscate(text)
    found = _EMAIL_RE.findall(cleaned)
    # Lowercase and deduplicate while preserving order
    seen: set = set()
    result: List[str] = []
    for email in found:
        key = email.lower()
        if key not in seen:
            seen.add(key)
            result.append(email.lower())
    return result


def _digit_count(s: str) -> int:
    return sum(c.isdigit() for c in s)


def extract_phones(text: str) -> List[str]:
    """Return a deduplicated list of phone numbers found in *text*."""
    if not text:
        return []
    found = _PHONE_RE.findall(text)
    seen: set = set()
    result: List[str] = []
    for raw in found:
        stripped = raw.strip()
        if _digit_count(stripped) < _MIN_DIGITS:
            continue
        # Normalise to a canonical key (digits only) for dedup
        digits_key = re.sub(r"\D", "", stripped)
        if digits_key not in seen:
            seen.add(digits_key)
            result.append(stripped)
    return result
