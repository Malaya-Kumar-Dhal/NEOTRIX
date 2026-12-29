"""Named public connectors with bounded responses and normalized provenance."""
from __future__ import annotations

import json
import re
from hashlib import sha256
from urllib.parse import urlencode

from .perception import download_public, ingest_bytes
from .storage import Store

PROVIDERS = {"arxiv", "openalex", "crossref", "hackernews", "github", "github_releases", "gdelt"}


def _url(provider: str, query: str, limit: int) -> str:
    if provider == "arxiv":
        return "https://export.arxiv.org/api/query?" + urlencode({"search_query": f"all:{query}",
                                                                     "max_results": limit})
    if provider == "openalex":
        return "https://api.openalex.org/works?" + urlencode({"search": query, "per-page": limit})
    if provider == "crossref":
        return "https://api.crossref.org/works?" + urlencode({"query": query, "rows": limit})
    if provider == "hackernews":
        return "https://hn.algolia.com/api/v1/search?" + urlencode({"query": query, "hitsPerPage": limit})
    if provider == "github":
        return "https://api.github.com/search/repositories?" + urlencode({"q": query, "per_page": limit})
    if provider == "github_releases":
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", query):
            raise ValueError("GitHub releases require owner/repository")
        return f"https://api.github.com/repos/{query}/releases?" + urlencode({"per_page": limit})
    if provider == "gdelt":
        return "https://api.gdeltproject.org/api/v2/doc/doc?" + urlencode({"query": query,
                 "mode": "ArtList", "format": "json", "maxrecords": limit})
    raise ValueError(f"Unknown connector: {provider}")


def normalize(provider: str, payload: dict) -> list[dict]:
    if provider == "openalex":
        return [{"title": x.get("title"), "text": x.get("title") or "",
                 "published_at": x.get("publication_date"), "url": x.get("doi") or x.get("id")}
                for x in payload.get("results", [])]
    if provider == "crossref":
        return [{"title": (x.get("title") or ["Untitled"])[0],
                 "text": x.get("abstract") or (x.get("title") or [""])[0],
                 "published_at": (x.get("published") or {}).get("date-time"),
                 "url": x.get("URL")}
                for x in payload.get("message", {}).get("items", [])]
    if provider == "hackernews":
        return [{"title": x.get("title") or x.get("story_title"),
                 "text": x.get("story_text") or x.get("comment_text") or x.get("title") or "",
                 "published_at": x.get("created_at"), "url": x.get("url") or x.get("story_url")}
                for x in payload.get("hits", [])]
    if provider == "github":
        return [{"title": x.get("full_name"), "text": x.get("description") or x.get("full_name") or "",
                 "published_at": x.get("created_at"), "url": x.get("html_url")}
                for x in payload.get("items", [])]
    if provider == "github_releases":
        return [{"title": x.get("name") or x.get("tag_name"),
                 "text": x.get("body") or x.get("name") or x.get("tag_name") or "",
                 "published_at": x.get("published_at"), "url": x.get("html_url")}
                for x in payload if isinstance(x, dict)]
    if provider == "gdelt":
        return [{"title": x.get("title"), "text": x.get("title") or "",
                 "published_at": x.get("seendate"), "url": x.get("url")}
                for x in payload.get("articles", [])]
    raise ValueError(f"Unknown JSON connector: {provider}")


async def ingest_connector(store: Store, provider: str, query: str, limit: int = 20) -> list[dict]:
    if provider not in PROVIDERS or not 1 <= limit <= 100 or not query.strip() or len(query) > 200:
        raise ValueError("Invalid connector, query, or result limit")
    url = _url(provider, query, limit)
    data, _ = await download_public(url)
    store.add_raw(url, sha256(data).hexdigest(), data)
    if provider == "arxiv":
        return ingest_bytes(store, "arxiv.atom", data, source=f"arxiv:{query}")
    rows = normalize(provider, json.loads(data))
    return ingest_bytes(store, f"{provider}.json", json.dumps(rows).encode(), source=f"{provider}:{query}")
