"""Shared helpers for free-stock source adapters.

Every adapter exposes:

    NAME        unique id, used in filenames and provenance
    TYPES       tuple of supported asset types: "image" / "video" / "music"
    search(keyword, limit, asset_type) -> list[dict]

A result dict always carries: source / type / url / title / page / author /
license, plus optional width / height / ext.  Keep this shape stable — the
main script and provenance writer depend on it.
"""

from __future__ import annotations

import gzip
import html
import json
import re
import time
import urllib.error
import urllib.request

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# Wikimedia APIs reject generic browser UAs from scripts; they want a
# descriptive one with a contact-ish token.
BOT_UA = "FreeStockDownloader/1.0 (TRAE skill script) python-urllib/3.12"


class SourceError(Exception):
    """Raised when a source cannot be queried."""


def http_get(url: str, headers: dict | None = None, timeout: int = 25,
             retries: int = 1) -> bytes:
    hdrs = {"User-Agent": BROWSER_UA, "Accept": "*/*"}
    if headers:
        hdrs.update(headers)
    last_error = "unknown error"
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                return raw
        except urllib.error.HTTPError as exc:
            last_error = f"HTTP {exc.code} {exc.reason}"
            # Retrying a 4xx never helps for these endpoints.
            if 400 <= exc.code < 500:
                break
        except Exception as exc:  # noqa: BLE001 - network layer, report as text
            last_error = f"{type(exc).__name__}: {exc}"
        if attempt < retries:
            time.sleep(1.5)
    raise SourceError(f"{last_error} <- {url}")


def http_json(url: str, headers: dict | None = None, timeout: int = 25,
              retries: int = 1):
    return json.loads(http_get(url, headers, timeout, retries).decode("utf-8", "replace"))


def http_text(url: str, headers: dict | None = None, timeout: int = 25,
              retries: int = 1) -> str:
    return http_get(url, headers, timeout, retries).decode("utf-8", "replace")


_TAG_RE = re.compile(r"<[^>]+>")


def strip_html(value: str, limit: int = 120) -> str:
    """Turn a metadata HTML fragment (Commons Artist field) into plain text."""
    if not value:
        return ""
    text = html.unescape(_TAG_RE.sub(" ", value))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def has_cjk(text: str) -> bool:
    """True when the keyword carries Chinese characters."""
    return bool(_CJK_RE.search(text or ""))


_LATIN_TOKEN_RE = re.compile(r"[0-9a-zA-Z]{3,}")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]{2,}")


def keyword_tokens(keyword: str) -> tuple[list[str], list[str]]:
    """Split a keyword into latin words and CJK bigrams for relevance checks.

    Chinese has no word delimiters, so bigrams ("平天", "天湖") catch titles that
    the full phrase would miss.
    """
    latin = [t.lower() for t in _LATIN_TOKEN_RE.findall(keyword or "")]
    cjk: list[str] = []
    for run in _CJK_RUN_RE.findall(keyword or ""):
        cjk.extend(run[i:i + 2] for i in range(len(run) - 1))
    return latin, cjk


def is_relevant(title: str, tokens: tuple[list[str], list[str]]) -> bool:
    """Lexical relevance test for search-index sources (Bing / 360).

    Drops results whose title contains none of the keyword words/bigrams.
    Deliberately loose — it cannot judge meaning, only obvious misses.
    """
    latin, cjk = tokens
    if not latin and not cjk:
        return True
    text = (title or "").lower()
    if latin and any(token in text for token in latin):
        return True
    if cjk and any(token in text for token in cjk):
        return True
    return False


def result(source: str, asset_type: str, url: str, title: str = "",
           page: str = "", author: str = "", license: str = "",
           width: int | None = None, height: int | None = None,
           ext: str | None = None) -> dict:
    return {
        "source": source,
        "type": asset_type,
        "url": url,
        "title": title or "",
        "page": page or "",
        "author": author or "",
        "license": license or "unknown",
        "width": width,
        "height": height,
        "ext": ext,
    }
