"""Safe browser search helper & feature-flagged Playwright adapter guard."""

from __future__ import annotations

import urllib.parse
import webbrowser


def build_safe_search_url(query: str, *, engine: str = "duckduckgo") -> str:
    """Build an HTTPS search URL with strict query escaping."""
    clean = query.strip()
    if not clean:
        raise ValueError("Search query cannot be empty.")
    encoded = urllib.parse.quote_plus(clean)
    if engine == "bing":
        return f"https://www.bing.com/search?q={encoded}"
    return f"https://duckduckgo.com/?q={encoded}"


def open_safe_url(url: str) -> bool:
    """Open strictly http(s) URLs in the user's default browser."""
    low = url.strip().lower()
    if not low.startswith(("https://", "http://")):
        raise ValueError(f"Blocked non-HTTP(S) URL scheme: {url!r}")
    return bool(webbrowser.open(url, new=2))


class OptionalPlaywrightAdapter:
    """Placeholder guard for optional .[browser] extra (deferred per approved defaults)."""

    @staticmethod
    def is_installed() -> bool:
        import importlib.util

        return importlib.util.find_spec("playwright") is not None

    def open_page(self, url: str) -> str:
        raise RuntimeError(
            "Playwright browser automation is disabled under approved v1.0 defaults. "
            "Use default browser launch + UIA/OCR, or enable .[browser] explicitly."
        )
