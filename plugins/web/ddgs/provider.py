"""DuckDuckGo search — plugin form (via the ``ddgs`` package).

Subclasses the plugin-facing :class:`agent.web_search_provider.WebSearchProvider`.
The legacy in-tree module ``tools.web_providers.ddgs`` was removed in the
same commit that moved this code under ``plugins/``; this file is now the
canonical implementation.

The ``ddgs`` package is an optional dependency. ``is_available()`` reflects
whether the package is importable; the plugin still registers either way so
``anthos tools`` can prompt the user to install it.
"""

from __future__ import annotations

import logging
from typing import Any, Dict

from agent.web_search_provider import WebSearchProvider

logger = logging.getLogger(__name__)


class DDGSWebSearchProvider(WebSearchProvider):
    """DuckDuckGo HTML-scrape search provider.

    No API key needed. Rate limits are enforced server-side by DuckDuckGo;
    the provider surfaces ``DuckDuckGoSearchException`` and other ddgs errors
    as ``{"success": False, "error": ...}`` rather than raising.
    """

    @property
    def name(self) -> str:
        return "ddgs"

    @property
    def display_name(self) -> str:
        return "DuckDuckGo (ddgs)"

    def is_available(self) -> bool:
        """Return True when the ``ddgs`` package is importable.

        Probes the import once; cheap because Python caches the import. Must
        NOT perform network I/O — runs at tool-registration time and on every
        ``anthos tools`` paint.
        """
        try:
            import ddgs  # noqa: F401

            return True
        except ImportError:
            return False

    def supports_search(self) -> bool:
        return True

    def supports_extract(self) -> bool:
        return False

    def search(self, query: str, limit: int = 5) -> Dict[str, Any]:
        """Execute a DuckDuckGo search and return normalized results."""
        try:
            from ddgs import DDGS  # type: ignore
        except ImportError:
            return {
                "success": False,
                "error": "ddgs package is not installed — run `pip install ddgs`",
            }

        # DDGS().text yields at most `max_results` items; we cap defensively
        # in case the package ignores the hint.
        safe_limit = max(1, int(limit))

        web_results = []
        last_exc: Exception | None = None

        # Tier 1: DuckDuckGo Web Search
        try:
            with DDGS() as client:
                for i, hit in enumerate(client.text(query, max_results=safe_limit) or []):
                    if i >= safe_limit:
                        break
                    url = str(hit.get("href") or hit.get("url") or "")
                    web_results.append(
                        {
                            "title": str(hit.get("title", "")),
                            "url": url,
                            "description": str(hit.get("body", "")),
                            "position": i + 1,
                        }
                    )
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            logger.warning("DDGS text search error: %s", exc)

        # Tier 2: DuckDuckGo News fallback when web search is empty/rate-limited
        if not web_results:
            try:
                with DDGS() as client:
                    for i, hit in enumerate(client.news(query, max_results=safe_limit) or []):
                        if i >= safe_limit:
                            break
                        url = str(hit.get("url") or hit.get("href") or "")
                        date_str = str(hit.get("date") or "").strip()
                        body = str(hit.get("body") or "")
                        desc = f"[{date_str}] {body}".strip() if date_str else body
                        web_results.append(
                            {
                                "title": str(hit.get("title", "")),
                                "url": url,
                                "description": desc,
                                "position": i + 1,
                            }
                        )
            except Exception as exc:  # noqa: BLE001
                if last_exc is None:
                    last_exc = exc
                logger.warning("DDGS news fallback error: %s", exc)

        # Tier 3: Free Google News RSS fallback (zero API key, reliable for news/live queries)
        if not web_results:
            try:
                import urllib.parse
                import urllib.request
                import xml.etree.ElementTree as ET

                rss_url = (
                    "https://news.google.com/rss/search?q="
                    + urllib.parse.quote_plus(query)
                    + "&hl=en-US&gl=US&ceid=US:en"
                )
                req = urllib.request.Request(rss_url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=10) as resp:
                    root = ET.fromstring(resp.read())
                for i, item in enumerate(root.findall(".//item")[:safe_limit]):
                    title = (item.findtext("title") or "").strip()
                    link = (item.findtext("link") or "").strip()
                    pub = (item.findtext("pubDate") or "").strip()
                    web_results.append(
                        {
                            "title": title,
                            "url": link,
                            "description": f"Published: {pub}" if pub else title,
                            "position": i + 1,
                        }
                    )
            except Exception as exc:  # noqa: BLE001
                if last_exc is None:
                    last_exc = exc
                logger.warning("Google News RSS fallback error: %s", exc)

        if not web_results and last_exc is not None:
            return {"success": False, "error": f"DuckDuckGo search failed: {last_exc}"}

        logger.info("DDGS search '%s': %d results (limit %d)", query, len(web_results), limit)
        return {"success": True, "data": {"web": web_results}}

    def get_setup_schema(self) -> Dict[str, Any]:
        return {
            "name": "DuckDuckGo (ddgs)",
            "badge": "free · no key · search only",
            "tag": "Search via the ddgs Python package — no API key (pair with any extract provider)",
            "env_vars": [],
            # Trigger `_run_post_setup("ddgs")` after the user picks this row
            # so the ddgs Python package gets pip-installed on first selection.
            "post_setup": "ddgs",
        }
