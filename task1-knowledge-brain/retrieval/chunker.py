from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class TextChunk:
    chunk_index: int
    section_heading: str
    content: str
    image_refs: list[dict] = field(default_factory=list)
    token_estimate: int = 0


def _split_large_section(text: str, max_chars: int = 1200, overlap: int = 160) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    pieces: list[str] = []
    buf = ""
    for para in paragraphs:
        if len(buf) + len(para) + 1 <= max_chars:
            buf = f"{buf}\n{para}".strip()
        else:
            if buf:
                pieces.append(buf)
                tail = buf[-overlap:] if len(buf) > overlap else buf
                buf = f"{tail}\n{para}".strip()
            else:
                # Single very long paragraph
                for start in range(0, len(para), max_chars - overlap):
                    pieces.append(para[start : start + max_chars])
                buf = ""
    if buf:
        pieces.append(buf)
    return pieces


def chunk_article(
    title: str,
    body_markdown: str,
    images_with_analysis: list[dict],
    max_chars: int = 1200,
) -> list[TextChunk]:
    """Split markdown into heading-aligned chunks and attach matching screenshot descriptions."""
    lines = body_markdown.splitlines()
    sections: list[tuple[str, list[str]]] = []
    current_heading = title
    current_lines: list[str] = []

    for line in lines:
        m = re.match(r"^(#{1,4})\s+(.*)$", line.strip())
        if m:
            if current_lines:
                sections.append((current_heading, current_lines))
            current_heading = m.group(2).strip()
            current_lines = [line]
        else:
            current_lines.append(line)
    if current_lines:
        sections.append((current_heading, current_lines))

    # Map images to section headings
    imgs_by_heading: dict[str, list[dict]] = {}
    for img in images_with_analysis:
        sec = img.get("section_heading") or title
        imgs_by_heading.setdefault(sec.lower(), []).append(img)

    chunks: list[TextChunk] = []
    idx = 0
    for sec_heading, sec_lines in sections:
        sec_text = "\n".join(sec_lines).strip()
        matched_imgs = imgs_by_heading.get(sec_heading.lower(), [])
        if matched_imgs:
            img_notes = "\n".join(
                f"[Screenshot Evidence — {im.get('section_heading', '')}]: {im.get('vision_description', '')}"
                for im in matched_imgs
                if im.get("vision_description")
            )
            if img_notes:
                sec_text = f"{sec_text}\n{img_notes}".strip()

        for part in _split_large_section(sec_text, max_chars=max_chars):
            if not part.strip():
                continue
            chunks.append(
                TextChunk(
                    chunk_index=idx,
                    section_heading=sec_heading,
                    content=part,
                    image_refs=[
                        {
                            "image_url": im["image_url"],
                            "alt_text": im.get("alt_text", ""),
                            "vision_description": im.get("vision_description", ""),
                            "confidence": im.get("confidence", 0.0),
                        }
                        for im in matched_imgs
                    ],
                    token_estimate=max(1, len(part) // 4),
                )
            )
            idx += 1

    return chunks
