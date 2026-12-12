from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx


@dataclass(frozen=True)
class SitemapEntry:
    url: str
    lastmod: str | None = None


def is_valid_http_url(url: str) -> bool:
    parsed = urlparse(url.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def parse_sitemap_xml(xml_text: str) -> tuple[list[SitemapEntry], list[str]]:
    """Parse standard <urlset> or <sitemapindex> XML into entries and child sitemap URLs."""
    root = ET.fromstring(xml_text)
    tag_name = root.tag.split("}")[-1].lower()

    entries: list[SitemapEntry] = []
    child_sitemaps: list[str] = []
    seen: set[str] = set()

    if tag_name == "sitemapindex":
        for node in root:
            if node.tag.split("}")[-1].lower() != "sitemap":
                continue
            loc = None
            for child in node:
                if child.tag.split("}")[-1].lower() == "loc" and child.text:
                    loc = child.text.strip()
            if loc and is_valid_http_url(loc) and loc not in seen:
                seen.add(loc)
                child_sitemaps.append(loc)
    elif tag_name == "urlset":
        for node in root:
            if node.tag.split("}")[-1].lower() != "url":
                continue
            loc = None
            lastmod = None
            for child in node:
                cname = child.tag.split("}")[-1].lower()
                if cname == "loc" and child.text:
                    loc = child.text.strip()
                elif cname == "lastmod" and child.text:
                    lastmod = child.text.strip()
            if loc and is_valid_http_url(loc) and loc not in seen:
                seen.add(loc)
                entries.append(SitemapEntry(url=loc, lastmod=lastmod))

    return entries, child_sitemaps


async def fetch_sitemap_entries(
    sitemap_url: str,
    max_entries: int | None = None,
    timeout_seconds: float = 15.0,
) -> list[SitemapEntry]:
    """Fetch and recursively expand a sitemap or sitemap index, deduplicating URLs."""
    visited_sitemaps: set[str] = set()
    collected: list[SitemapEntry] = []
    seen_urls: set[str] = set()
    queue: list[str] = [sitemap_url]

    headers = {
        "User-Agent": "AI-Tech-Consultant-KnowledgeBrain/1.0 (+polite-crawler)"
    }
    async with httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=True, headers=headers) as client:
        while queue:
            current = queue.pop(0)
            if current in visited_sitemaps:
                continue
            visited_sitemaps.add(current)

            resp = await client.get(current)
            resp.raise_for_status()
            entries, children = parse_sitemap_xml(resp.text)
            for child in children:
                if child not in visited_sitemaps:
                    queue.append(child)
            for entry in entries:
                if entry.url not in seen_urls:
                    seen_urls.add(entry.url)
                    collected.append(entry)
                    if max_entries and len(collected) >= max_entries:
                        return collected
    return collected


def diff_manifest(
    entries: list[SitemapEntry],
    existing_manifest: dict[str, dict],
) -> dict[str, list[SitemapEntry] | list[str]]:
    """Classify sitemap URLs into new, changed, unchanged, and removed."""
    new_entries: list[SitemapEntry] = []
    changed_entries: list[SitemapEntry] = []
    unchanged_entries: list[SitemapEntry] = []
    current_urls: set[str] = set()

    for entry in entries:
        current_urls.add(entry.url)
        prev = existing_manifest.get(entry.url)
        if prev is None:
            new_entries.append(entry)
        elif prev.get("status") == "failed" or not prev.get("is_active", 1):
            changed_entries.append(entry)
        elif entry.lastmod and prev.get("lastmod") and entry.lastmod != prev.get("lastmod"):
            changed_entries.append(entry)
        else:
            unchanged_entries.append(entry)

    removed_urls = [
        url
        for url, row in existing_manifest.items()
        if url not in current_urls and row.get("is_active", 1)
    ]
    return {
        "new": new_entries,
        "changed": changed_entries,
        "unchanged": unchanged_entries,
        "removed": removed_urls,
    }
