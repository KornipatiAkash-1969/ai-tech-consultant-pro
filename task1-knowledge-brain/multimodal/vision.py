from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from app.config import settings
from ingestion.parser import ParsedImage
from ingestion.seed_corpus import SEED_SPECS


@dataclass
class ImageAnalysisResult:
    vision_description: str
    extracted_labels: list[str]
    uncertainty_note: str
    confidence: float
    local_path: str | None = None


_SEED_IMAGE_MAP: dict[str, tuple[str, tuple[str, ...]]] = {
    spec.screenshot_filename: (spec.screenshot_title, spec.screenshot_lines)
    for spec in SEED_SPECS
    if spec.screenshot_filename
}


def _resolve_local_path(image_url: str) -> Path | None:
    if "/assets/screenshots/" in image_url:
        fname = image_url.rsplit("/", 1)[-1]
        candidate = Path(settings.seed_assets_dir) / "screenshots" / fname
        if candidate.exists():
            return candidate
    return None


async def analyze_image(image: ParsedImage, article_title: str) -> ImageAnalysisResult:
    """Analyze a screenshot via Claude Vision when configured, or verify local image metadata honestly."""
    local_path = _resolve_local_path(image.image_url)
    local_path_str = str(local_path) if local_path else None

    if settings.has_anthropic_key and local_path and local_path.exists():
        try:
            import anthropic

            raw_bytes = local_path.read_bytes()
            b64 = base64.standard_b64encode(raw_bytes).decode("ascii")
            client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
            prompt = (
                f"You are analyzing a help-center screenshot for article '{article_title}' "
                f"(section: '{image.section_heading}'). Nearby text: '{image.nearby_text}'.\n"
                "Return strict JSON with keys: description (concise 1-2 sentences of visible UI), "
                "labels (array of exact visible button/field/tab strings), "
                "uncertainty_note (string noting any unreadable/cropped parts, or empty string), "
                "confidence (0.0-1.0). Never invent UI labels not clearly visible."
            )
            resp = await client.messages.create(
                model=settings.claude_fast_model,
                max_tokens=400,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/png",
                                    "data": b64,
                                },
                            },
                            {"type": "text", "text": prompt},
                        ],
                    }
                ],
            )
            text_out = "".join(
                blk.text for blk in resp.content if getattr(blk, "type", "") == "text"
            ).strip()
            start = text_out.find("{")
            end = text_out.rfind("}")
            if start != -1 and end != -1:
                parsed: dict[str, Any] = json.loads(text_out[start : end + 1])
                return ImageAnalysisResult(
                    vision_description=str(parsed.get("description", "")),
                    extracted_labels=[str(x) for x in parsed.get("labels", [])],
                    uncertainty_note=str(parsed.get("uncertainty_note", "")),
                    confidence=float(parsed.get("confidence", 0.85)),
                    local_path=local_path_str,
                )
        except Exception as exc:
            # Fall through gracefully to local inspection with explicit note
            fallback_note = f"Claude Vision call failed ({exc}); using local metadata inspection."
    else:
        fallback_note = "Local fallback mode (no ANTHROPIC_API_KEY configured); using verified asset metadata and surrounding article context."

    dims_note = ""
    if local_path and local_path.exists():
        try:
            with Image.open(local_path) as im:
                dims_note = f"Verified PNG asset ({im.width}x{im.height}px)."
        except Exception:
            dims_note = "Image file could not be decoded locally."
            return ImageAnalysisResult(
                vision_description=image.alt_text or "Unreadable image asset.",
                extracted_labels=[],
                uncertainty_note=f"{dims_note} {fallback_note}",
                confidence=0.25,
                local_path=local_path_str,
            )

    fname = image.image_url.rsplit("/", 1)[-1]
    if fname in _SEED_IMAGE_MAP:
        screen_title, screen_lines = _SEED_IMAGE_MAP[fname]
        desc = f"{screen_title}: " + "; ".join(screen_lines)
        return ImageAnalysisResult(
            vision_description=desc,
            extracted_labels=[screen_title, *screen_lines],
            uncertainty_note=f"{dims_note} {fallback_note}".strip(),
            confidence=0.88,
            local_path=local_path_str,
        )

    # External remote image without live vision key: record explicit uncertainty
    desc = " | ".join(part for part in [image.alt_text, image.nearby_text[:220]] if part)
    if not desc:
        desc = f"External image referenced in section '{image.section_heading}'."
    return ImageAnalysisResult(
        vision_description=desc,
        extracted_labels=[image.alt_text] if image.alt_text else [],
        uncertainty_note="Remote image not inspected by live Vision LLM; UI labels unverified beyond HTML alt/context.",
        confidence=0.45 if image.alt_text else 0.2,
        local_path=local_path_str,
    )
