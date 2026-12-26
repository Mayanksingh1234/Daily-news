import logging
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

from tavily import TavilyClient

from app.config import TAVILY_API_KEY

logger = logging.getLogger(__name__)


def _canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    # Drop common tracking parameters while preserving meaningful query params.
    tracking_prefixes = ("utm_",)
    tracking_names = {"fbclid", "gclid", "mc_cid", "mc_eid"}
    query = [
        (key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in tracking_names
        and not key.lower().startswith(tracking_prefixes)
    ]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), urlencode(query), ""))


class ResearchAgent:
    def __init__(self):
        self.client = TavilyClient(api_key=TAVILY_API_KEY)

    def research(self, topic: str) -> list[dict]:
        response = self.client.search(
            query=topic,
            search_depth="advanced",
            max_results=8,
            include_answer=False,
            include_raw_content=True,
        )

        sources: list[dict] = []
        seen_urls: set[str] = set()
        for result in response.get("results", []):
            raw_url = result.get("url")
            title = (result.get("title") or "").strip()
            content = (result.get("raw_content") or result.get("content") or "").strip()
            if not raw_url or not title or not content:
                continue
            if urlsplit(raw_url).scheme.lower() not in {"http", "https"}:
                continue
            canonical_url = _canonical_url(raw_url)
            if canonical_url in seen_urls:
                continue
            seen_urls.add(canonical_url)
            sources.append({
                "title": title[:500],
                "url": raw_url,
                "published_at": result.get("published_date"),
                # Bound prompt size and reduce irrelevant page boilerplate.
                "content": content[:12000],
                "score": result.get("score"),
            })
            if len(sources) == 6:
                break

        logger.info("Research returned %s unique usable sources for topic=%r", len(sources), topic)
        return sources
