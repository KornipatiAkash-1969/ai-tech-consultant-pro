from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag


@dataclass
class ParsedImage:
    image_url: str
    alt_text: str
    nearby_text: str
    section_heading: str


@dataclass
class ParsedArticle:
    url: str
    title: str
    category: str
    body_markdown: str
    headings: list[str] = field(default_factory=list)
    tables: list[dict] = field(default_factory=list)
    images: list[ParsedImage] = field(default_factory=list)
    content_hash: str = ""


NOISE_TAGS = {"nav", "header", "footer", "aside", "script", "style", "noscript", "svg", "form"}
NOISE_CLASS_RE = re.compile(
    r"(breadcrumb|sidebar|cookie|banner|promo|related-articles|share-buttons|footer|navbar|menu)",
    re.IGNORECASE,
)


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _infer_category(soup: BeautifulSoup, url: str) -> str:
    meta_cat = soup.find("meta", attrs={"name": "category"})
    if meta_cat and meta_cat.get("content"):
        return _clean_text(str(meta_cat["content"]))
    for crumb in soup.select(".breadcrumb a, .breadcrumbs a"):
        txt = _clean_text(crumb.get_text(" "))
        if txt and txt.lower() not in {"home", "support", "knowledge base", "solutions"}:
            return txt
    parts = [p for p in url.split("/") if p and not p.startswith("http")]
    if len(parts) >= 2:
        return parts[-2].replace("-", " ").title()
    return "General"


def _extract_table(table_tag: Tag) -> dict:
    headers: list[str] = []
    rows: list[list[str]] = []
    thead = table_tag.find("thead")
    if thead:
        headers = [_clean_text(th.get_text(" ")) for th in thead.find_all(["th", "td"])]
    for tr in table_tag.find_all("tr"):
        cells = [_clean_text(c.get_text(" ")) for c in tr.find_all(["th", "td"])]
        if not cells:
            continue
        if not headers and tr.find("th"):
            headers = cells
            continue
        rows.append(cells)
    return {"headers": headers, "rows": rows}


def parse_article_html(html: str, url: str) -> ParsedArticle:
    """Extract clean article structure, tables, and image context from HTML."""
    soup = BeautifulSoup(html, "lxml")
    category = _infer_category(soup, url)

    for tag in list(soup.find_all(NOISE_TAGS)):
        tag.decompose()
    for tag in list(soup.find_all(True)):
        if getattr(tag, "attrs", None) is None:
            continue
        cls_str = " ".join(tag.get("class", []) or [])
        id_str = str(tag.get("id", "") or "")
        if NOISE_CLASS_RE.search(cls_str) or NOISE_CLASS_RE.search(id_str):
            tag.decompose()

    title_tag = soup.find("h1") or soup.find("title")
    title = _clean_text(title_tag.get_text(" ")) if title_tag else url.rsplit("/", 1)[-1]

    main_container = (
        soup.find("article")
        or soup.find("main")
        or soup.select_one(".article-body, .solution-article, #article-content, .content")
        or soup.body
        or soup
    )

    headings: list[str] = []
    tables: list[dict] = []
    images: list[ParsedImage] = []
    md_lines: list[str] = [f"# {title}"]
    current_heading = title
    last_paragraph = ""

    for elem in main_container.descendants:
        if not isinstance(elem, Tag):
            continue
        name = elem.name.lower()
        if name in {"h1", "h2", "h3", "h4"}:
            txt = _clean_text(elem.get_text(" "))
            if txt and txt != title:
                level = int(name[1])
                headings.append(txt)
                current_heading = txt
                md_lines.append(f"\n{'#' * level} {txt}")
        elif name == "p":
            txt = _clean_text(elem.get_text(" "))
            if txt:
                last_paragraph = txt
                md_lines.append(txt)
        elif name in {"ul", "ol"} and elem.parent.name not in {"li"}:
            for idx, li in enumerate(elem.find_all("li", recursive=False), start=1):
                txt = _clean_text(li.get_text(" "))
                if txt:
                    prefix = f"{idx}." if name == "ol" else "-"
                    md_lines.append(f"{prefix} {txt}")
        elif name == "table":
            tbl = _extract_table(elem)
            if tbl["headers"] or tbl["rows"]:
                tables.append(tbl)
                if tbl["headers"]:
                    md_lines.append("| " + " | ".join(tbl["headers"]) + " |")
                    md_lines.append("| " + " | ".join(["---"] * len(tbl["headers"])) + " |")
                for row in tbl["rows"]:
                    md_lines.append("| " + " | ".join(row) + " |")
        elif name == "img":
            src = elem.get("src") or elem.get("data-src") or ""
            if not src:
                continue
            abs_src = urljoin(url, str(src))
            alt = _clean_text(str(elem.get("alt") or ""))
            parent_txt = _clean_text(elem.parent.get_text(" ")) if elem.parent else ""
            nearby = parent_txt if len(parent_txt) > len(alt) + 10 else last_paragraph
            images.append(
                ParsedImage(
                    image_url=abs_src,
                    alt_text=alt,
                    nearby_text=nearby[:500],
                    section_heading=current_heading,
                )
            )
            md_lines.append(f"[Screenshot: {alt or abs_src}]")

    body_markdown = "\n".join(md_lines).strip()
    content_hash = hashlib.sha256(
        f"{title}\n{body_markdown}\n{len(images)}".encode("utf-8")
    ).hexdigest()

    return ParsedArticle(
        url=url,
        title=title,
        category=category,
        body_markdown=body_markdown,
        headings=headings,
        tables=tables,
        images=images,
        content_hash=content_hash,
    )
