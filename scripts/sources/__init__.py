"""Source registry for the free-stock downloader.

Adding a source = drop a module here exposing NAME / TYPES / available() /
search(keyword, limit, asset_type), then register it in MODULES below.

Only sources that were verified to work from a plain Windows shell are kept.
Pexels/Pixabay search pages return 403 to urllib, so they are API-only; their
old HTML-scraping fallbacks were removed instead of silently failing.
耳聆网/淘声网/Chosic/Bensound/DOVA/FreeSFX and the government platforms were
dropped after testing (DNS gone, 403, or expired TLS).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from . import bing, commons, freesound, mixkit, pexels, pixabay, so360
from .base import SourceError, has_cjk, is_relevant, keyword_tokens

MODULES = {m.NAME: m for m in (pexels, pixabay, commons, freesound, so360, bing, mixkit)}

# International sources first for latin queries.
DEFAULT_ORDER = ["pexels", "pixabay", "commons", "freesound", "so360", "bing", "mixkit"]
# Chinese queries do far better on Commons + 360; Pexels/Pixabay are latin-only.
CJK_ORDER = ["commons", "so360", "bing", "pexels", "pixabay", "freesound", "mixkit"]

ALL_TYPES = ("image", "video", "music")

# Search-index sources return loosely related results; their titles get a
# relevance check (see --no-relevance-filter to turn it off).
PRONE_SOURCES = frozenset({"bing", "so360"})


def order_for(keyword: str) -> list[str]:
    return CJK_ORDER if has_cjk(keyword) else DEFAULT_ORDER


def names() -> list[str]:
    return list(DEFAULT_ORDER)


def list_sources() -> list[dict]:
    rows = []
    for name in DEFAULT_ORDER:
        mod = MODULES[name]
        rows.append({
            "name": name,
            "types": list(mod.TYPES),
            "available": mod.available(),
            "requires": getattr(mod, "KEY_ENV", ""),
            "description": getattr(mod, "DESCRIPTION", ""),
        })
    return rows


def _source_available(module, asset_type: str) -> bool:
    """Per-type availability; falls back to the module-wide check."""
    checker = getattr(module, "available_for", None)
    return checker(asset_type) if checker else module.available()


def search_all(keyword: str, asset_type: str, limit: int = 5,
               only: list[str] | None = None, relevance: bool = True,
               log=print):
    """Query every applicable source and return (results, notes).

    Sources are queried concurrently (they are independent HTTP calls), then
    merged back in priority order so `--limit` still prefers the best source.
    `only` restricts to an explicit source list; unknown names raise ValueError
    so a typo never turns into a silent empty result.
    """
    if only:
        unknown = [n for n in only if n not in MODULES]
        if unknown:
            raise ValueError(f"未知来源: {', '.join(unknown)}；可选: {', '.join(DEFAULT_ORDER)}")
    types = ALL_TYPES if asset_type == "all" else (asset_type,)
    order = order_for(keyword)
    tokens = keyword_tokens(keyword)

    jobs: list[tuple[str, str, object]] = []
    for atype in types:
        for name in order:
            if atype not in MODULES[name].TYPES:
                continue
            if only and name not in only:
                continue
            if _source_available(MODULES[name], atype):
                jobs.append((atype, name, MODULES[name]))

    def _run(job):
        atype, name, mod = job
        try:
            return job, mod.search(keyword, limit, atype), None
        except Exception as exc:  # noqa: BLE001 - reported per source below
            return job, None, exc

    outcomes: dict[tuple[str, str], tuple[list | None, Exception | None]] = {}
    if jobs:
        with ThreadPoolExecutor(max_workers=min(6, len(jobs))) as pool:
            for job, hits, error in pool.map(_run, jobs):
                outcomes[(job[0], job[1])] = (hits, error)

    results: list[dict] = []
    notes: list[dict] = []
    seen_urls: set[str] = set()
    seen_notes: set[tuple[str, str]] = set()

    for atype in types:
        log(f"\n{'─' * 58}")
        log(f"🔎 {atype}  ·  {keyword}")
        log(f"{'─' * 58}")
        for name in order:
            mod = MODULES[name]
            if atype not in mod.TYPES or (only and name not in only):
                continue
            if (atype, name) not in outcomes:
                hints = getattr(mod, "UNAVAILABLE_HINTS", {})
                reason = hints.get(atype) or getattr(mod, "UNAVAILABLE_HINT",
                                 f"未配置 {getattr(mod, 'KEY_ENV', '访问凭据')}")
                if (name, "missing_api_key") not in seen_notes:
                    seen_notes.add((name, "missing_api_key"))
                    notes.append({
                        "source": name, "status": "missing_api_key",
                        "hint": reason,
                    })
                log(f"  · {name:<8} 跳过 — {reason}")
                continue

            hits, error = outcomes[(atype, name)]
            if error is not None:
                detail = (str(error) if isinstance(error, SourceError)
                          else f"{type(error).__name__}: {error}")
                notes.append({"source": name, "type": atype, "status": "error",
                              "detail": detail})
                log(f"  · {name:<8} 失败 — {detail}")
                continue

            fresh = hits or []
            if relevance and name in PRONE_SOURCES and fresh:
                kept = [h for h in fresh if is_relevant(h.get("title", ""), tokens)]
                # Fail open: a strictly-worded title must not blank out a source.
                if kept:
                    fresh = kept
            fresh = [h for h in fresh if h["url"] not in seen_urls]
            for hit in fresh:
                seen_urls.add(hit["url"])
            results.extend(fresh)
            log(f"  · {name:<8} {len(fresh)} 条" if fresh else f"  · {name:<8} 无结果")

    return results, notes


def resolve_item(item: dict, log=print) -> dict | None:
    """Run the optional adapter `resolve()` hook on a page-URL candidate.

    Adapters that only return page links set `needs_resolve: True`; the hook
    converts them into a direct media URL. No hook means the item is already
    direct and passes through unchanged.
    """
    module = MODULES.get(item.get("source", ""))
    hook = getattr(module, "resolve", None) if module else None
    if not hook:
        return item
    try:
        patch = hook(item)
    except Exception as exc:  # noqa: BLE001 - a broken site must not kill the run
        log(f"  ⚠ resolve 失败（{item.get('source')}）: {type(exc).__name__}: {exc}")
        return None
    if not patch:
        return None
    merged = dict(item)
    merged.update(patch)
    merged["needs_resolve"] = False
    return merged


__all__ = [
    "ALL_TYPES", "MODULES", "SourceError", "has_cjk", "list_sources",
    "names", "order_for", "resolve_item", "search_all",
]
