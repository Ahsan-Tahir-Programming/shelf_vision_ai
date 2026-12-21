# app/core/analyzer.py
import io
import json
import os
from typing import Optional
import google.genai as genai
from google.genai import types
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from app.core.config import GEMINI_API_KEY, GEMINI_MODEL
from app.core.planogram import resolve_planogram_rules
from app.models.schemas import (
    RuleCheckResult,
    ShelfAnalysis,
    ShelfAnnotation,
    ZoneAnalysis,
)

_client: Optional[genai.Client] = None

ANALYSIS_SYSTEM_PROMPT = """You are a senior retail planogram & merchandising compliance analyst.
Evaluate shelf photos strictly against the provided planogram rules across the four shelf zones
(eye_level, golden_zone, top_shelf, bottom_shelf) and return structured JSON with visual annotations."""

_FORMAT_TO_MIME = {
    "JPEG": ("JPEG", "image/jpeg"),
    "JPG": ("JPEG", "image/jpeg"),
    "PNG": ("PNG", "image/png"),
    "WEBP": ("WEBP", "image/webp"),
}


class _GeminiShelfZones(BaseModel):
    """Explicit zone fields so Gemini response_schema has concrete properties."""

    eye_level: ZoneAnalysis
    golden_zone: ZoneAnalysis
    top_shelf: ZoneAnalysis
    bottom_shelf: ZoneAnalysis


class _GeminiShelfAnalysis(BaseModel):
    """Schema passed directly to Gemini structured output."""

    compliance_score: int = Field(description="Overall score from 0 to 100")
    summary: str = Field(description="One sentence summary of overall shelf condition")
    zones: _GeminiShelfZones
    rule_checks: list[RuleCheckResult] = Field(
        description="Pass/fail/warning verdict for each planogram rule"
    )
    annotations: list[ShelfAnnotation] = Field(
        description="4 to 8 localized bounding boxes [ymin, xmin, ymax, xmax] on 0-1000 scale"
    )
    violations: list[str] = Field(description="List of specific violations found")
    positive_observations: list[str] = Field(description="List of things done well")
    recommendations: list[str] = Field(description="Top 3 prioritized recommendations")
    brands_detected: list[str] = Field(description="All brand names detected on shelf")


def get_genai_client() -> genai.Client:
    """Return a lazily initialized Gemini client."""
    global _client
    api_key = GEMINI_API_KEY or os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")
    if _client is None:
        _client = genai.Client(api_key=api_key)
    return _client


def _prepare_image_bytes(image_path: str) -> tuple[bytes, str]:
    """Load, EXIF-orient, and serialize an image with an accurate MIME type."""
    with Image.open(image_path) as raw_img:
        orig_format = (raw_img.format or "JPEG").upper()
        img = ImageOps.exif_transpose(raw_img)
        img.thumbnail((1600, 1600))

        save_format, mime_type = _FORMAT_TO_MIME.get(
            orig_format, ("JPEG", "image/jpeg")
        )
        if save_format == "JPEG" and img.mode not in ("RGB", "L"):
            img = img.convert("RGB")

        buffer = io.BytesIO()
        img.save(buffer, format=save_format)
        return buffer.getvalue(), mime_type


def _strip_markdown_fences(raw_text: str) -> str:
    """Remove optional markdown code fences from raw model text."""
    text = raw_text.strip()
    if text.startswith("```"):
        parts = text.split("```")
        if len(parts) >= 2:
            text = parts[1].strip()
            if text.startswith("json"):
                text = text[4:].strip()
    return text


def _build_analysis_prompt(rules_text: str) -> str:
    return f"""
Analyze this retail shelf image for planogram and merchandising compliance.

PLANOGRAM RULES TO AUDIT AGAINST:
{rules_text}

EVALUATE ALL FOUR SHELF ZONES:
- top_shelf: Highest shelf tier
- eye_level: Upper-middle shelves at adult eye height
- golden_zone: Prime waist-to-chest reach area
- bottom_shelf: Lowest shelf tier

TASKS:
1. Inspect every shelf tier carefully for out-of-stock empty spaces, sideways/tilted boxes, back-turned nutrition labels, misplaced single items, and promo tag alignment.
2. Evaluate each planogram rule in `rule_checks` with concrete visual evidence.
3. Score `compliance_score` from 0 to 100 grounded in the rule checks and zone health.
4. Produce 5 to 10 tight, accurate visual `annotations` with normalized bounding boxes `box_2d: [ymin, xmin, ymax, xmax]` (integers 0-1000 relative to the exact image bounds):
   - Mark EVERY visible empty out-of-stock shelf gap as category='gap' tightly around the empty void (e.g., if both golden_zone and bottom_shelf have empty gaps, mark BOTH separately).
   - Mark EVERY sideways, tilted, back-turned, or misplaced product as category='violation' tightly around that item.
   - Mark key compliant brand clusters as category='compliant' tightly around the products (never extending outside the products or into empty borders).
   - Mark notable promo strips as category='zone' if applicable.
5. List specific brands, concrete violations, positive observations, and top 3 prioritized recommendations.
""".strip()


def analyze_shelf_image(
    image_path: str,
    planogram_preset: str = "general",
    planogram_rules: str = "",
) -> ShelfAnalysis:
    """Analyze a shelf image against planogram rules and return ShelfAnalysis."""
    preset_id, effective_rules = resolve_planogram_rules(
        preset=planogram_preset,
        custom_rules=planogram_rules,
    )
    img_bytes, mime_type = _prepare_image_bytes(image_path)
    client = get_genai_client()

    response = client.models.generate_content(
        model=GEMINI_MODEL,
        config=types.GenerateContentConfig(
            system_instruction=ANALYSIS_SYSTEM_PROMPT,
            temperature=0.1,
            response_mime_type="application/json",
            response_schema=_GeminiShelfAnalysis,
        ),
        contents=[
            types.Part.from_bytes(data=img_bytes, mime_type=mime_type),
            _build_analysis_prompt(effective_rules),
        ],
    )

    if getattr(response, "parsed", None) is not None:
        parsed_obj = response.parsed
        payload = (
            parsed_obj.model_dump()
            if isinstance(parsed_obj, BaseModel)
            else dict(parsed_obj)
        )
    else:
        raw_text = _strip_markdown_fences(response.text or "")
        payload = json.loads(raw_text)

    payload.setdefault("planogram_preset", preset_id)
    payload.setdefault("planogram_rules", effective_rules)
    return ShelfAnalysis(**payload)
