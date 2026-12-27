# app/core/analyzer.py
import hashlib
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
_ANALYSIS_CACHE: dict[str, ShelfAnalysis] = {}
_MAX_CACHE_ENTRIES = 64

ANALYSIS_SYSTEM_PROMPT = """You are a senior retail planogram & merchandising compliance analyst.
Inspect every shelf tier methodically from top to bottom and left to right.
Evaluate shelf photos strictly against the provided planogram rules across the four shelf zones
(top_shelf, eye_level, golden_zone, bottom_shelf) and return structured JSON with tight visual annotations."""

VERIFICATION_SYSTEM_PROMPT = """You are a strict QA computer-vision verifier for retail shelf audits.
Verify candidate gap and violation bounding boxes against the actual photo and eliminate false positives."""

_FORMAT_TO_MIME = {
    "JPEG": ("JPEG", "image/jpeg"),
    "JPG": ("JPEG", "image/jpeg"),
    "PNG": ("PNG", "image/png"),
    "WEBP": ("WEBP", "image/webp"),
}


class GeminiServiceError(RuntimeError):
    """User-friendly wrapper for Gemini API quota, auth, or transient errors."""

    def __init__(self, message: str, status_code: int = 503):
        super().__init__(message)
        self.status_code = status_code


class _GeminiShelfZones(BaseModel):
    """Explicit zone fields so Gemini response_schema has concrete properties."""

    eye_level: ZoneAnalysis
    golden_zone: ZoneAnalysis
    top_shelf: ZoneAnalysis
    bottom_shelf: ZoneAnalysis


class _GeminiShelfAnalysis(BaseModel):
    """Schema passed directly to Gemini structured output (Pass 1)."""

    summary: str = Field(description="One sentence summary of overall shelf condition")
    zones: _GeminiShelfZones
    rule_checks: list[RuleCheckResult] = Field(
        description="Pass/fail/warning verdict for each planogram rule"
    )
    annotations: list[ShelfAnnotation] = Field(
        description="5 to 12 localized bounding boxes [ymin, xmin, ymax, xmax] on 0-1000 scale"
    )
    violations: list[str] = Field(description="List of specific violations found")
    positive_observations: list[str] = Field(description="List of things done well")
    recommendations: list[str] = Field(description="Top 3 prioritized recommendations")
    brands_detected: list[str] = Field(description="All brand names detected on shelf")


class _CandidateVerdict(BaseModel):
    index: int = Field(description="0-based index of the candidate annotation")
    is_valid: bool = Field(
        description="True ONLY if the box genuinely shows an empty gap or real violation"
    )
    refined_box_2d: list[int] = Field(
        description="Tight refined [ymin, xmin, ymax, xmax] on 0-1000 scale"
    )
    reason: str = Field(description="Brief visual justification")


class _VerificationResponse(BaseModel):
    verdicts: list[_CandidateVerdict]


def get_genai_client() -> genai.Client:
    """Return a lazily initialized Gemini client."""
    global _client
    api_key = GEMINI_API_KEY or os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise GeminiServiceError(
            "Gemini API key is not configured on the server.",
            status_code=503,
        )
    if _client is None:
        _client = genai.Client(api_key=api_key)
    return _client


def translate_gemini_error(exc: Exception) -> GeminiServiceError:
    """Convert raw SDK exceptions into clean user-friendly messages."""
    if isinstance(exc, GeminiServiceError):
        return exc
    msg = str(exc).lower()
    if "429" in msg or "resource_exhausted" in msg or "quota" in msg or "rate" in msg:
        return GeminiServiceError(
            "Gemini free-tier quota or rate limit reached. Please wait a moment or try a saved sample.",
            status_code=429,
        )
    if "401" in msg or "403" in msg or "api_key" in msg or "permission" in msg:
        return GeminiServiceError(
            "Gemini API authentication failed. Please check the server API key configuration.",
            status_code=503,
        )
    return GeminiServiceError(
        "AI vision service is temporarily unavailable. Please try again shortly.",
        status_code=503,
    )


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


def compute_deterministic_score(
    rule_checks: list[RuleCheckResult],
    zones: dict[str, ZoneAnalysis],
    annotations: list[ShelfAnnotation],
    violations: list[str],
) -> int:
    """Compute a deterministic 0-100 compliance score from structured findings."""
    if rule_checks:
        weights = {"pass": 1.0, "warning": 0.65, "fail": 0.2}
        rule_score = (
            sum(weights.get(rc.status, 0.5) for rc in rule_checks) / len(rule_checks)
        ) * 100.0
    else:
        rule_score = 85.0

    zone_fails = sum(1 for z in zones.values() if z.status == "fail")
    gap_count = sum(1 for a in annotations if a.category == "gap")
    violation_box_count = sum(1 for a in annotations if a.category == "violation")
    issue_count = max(len(violations), gap_count + violation_box_count)

    penalty = (zone_fails * 4.0) + min(20.0, issue_count * 3.0)
    final_score = int(round(max(0.0, min(100.0, rule_score - penalty))))
    return final_score


def _build_analysis_prompt(rules_text: str) -> str:
    return f"""
Analyze this retail shelf image for planogram and merchandising compliance.

PLANOGRAM RULES TO AUDIT AGAINST:
{rules_text}

ROW-BY-ROW INSPECTION PROCEDURE (DO NOT SKIP ANY TIER):
1. `top_shelf` (highest tier): Scan left-to-right for empty shelf voids (>1 product wide), sideways/stacked boxes, or misplaced items.
2. `eye_level` (upper-middle tier): Scan left-to-right for empty gaps, back-turned labels, or stray brand intrusions.
3. `golden_zone` (waist-to-chest prime reach tier): Scan left-to-right carefully—do NOT miss empty shelf voids on the right or center.
4. `bottom_shelf` (lowest tier): Scan left-to-right for empty gaps, unaligned cases, or missing stock.

TASKS:
1. Evaluate each planogram rule in `rule_checks` with concrete visual evidence (use clean spacing between words).
2. Produce 5 to 12 tight, accurate visual `annotations` with normalized bounding boxes `box_2d: [ymin, xmin, ymax, xmax]` (integers 0-1000 relative to the exact image bounds):
   - Mark EVERY visible empty out-of-stock shelf void as category='gap' tightly around the empty dark back-wall/shelf space ONLY (never mark dark-colored bottles or full cartons as a gap).
   - Mark EVERY sideways, tilted, back-turned, or misplaced item as category='violation' tightly around that item.
   - Mark key compliant brand clusters as category='compliant' tightly around the products.
   - Mark notable promo strips as category='zone' if applicable.
3. List specific brands, concrete violations, positive observations, and top 3 prioritized recommendations.
""".strip()


def _verify_candidate_issues(
    client: genai.Client,
    img_bytes: bytes,
    mime_type: str,
    annotations: list[ShelfAnnotation],
) -> tuple[list[ShelfAnnotation], int, int]:
    """
    Pass 2: Verify candidate 'gap' and 'violation' boxes against the image
    to eliminate false positives (e.g. dark products mistaken for empty gaps).
    Returns (filtered_annotations, real_gaps_found, false_gaps_removed).
    """
    candidates = [
        (idx, ann)
        for idx, ann in enumerate(annotations)
        if ann.category in ("gap", "violation")
    ]
    if not candidates:
        return annotations, 0, 0

    candidate_summary = "\n".join(
        f"- index={idx} | category={ann.category} | zone={ann.zone} | label={ann.label} | box_2d={ann.box_2d}"
        for idx, ann in candidates
    )

    prompt = f"""
Review these candidate issue bounding boxes on the shelf image:
{candidate_summary}

For EACH candidate index:
- If category='gap': return is_valid=true ONLY if the box genuinely encloses an empty shelf space where products are missing (visible empty shelf deck/pegboard/back wall). If products/bottles/cartons actually fill that box, return is_valid=false.
- If category='violation': return is_valid=true ONLY if the box shows a real tilted/sideways/back-turned/misplaced item.
- Provide `refined_box_2d: [ymin, xmin, ymax, xmax]` tightly fitted to the verified issue.
""".strip()

    try:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            config=types.GenerateContentConfig(
                system_instruction=VERIFICATION_SYSTEM_PROMPT,
                temperature=0.0,
                response_mime_type="application/json",
                response_schema=_VerificationResponse,
            ),
            contents=[
                types.Part.from_bytes(data=img_bytes, mime_type=mime_type),
                prompt,
            ],
        )
        if getattr(response, "parsed", None) is not None:
            verdict_data = response.parsed
            verdicts = (
                verdict_data.verdicts
                if hasattr(verdict_data, "verdicts")
                else [ _CandidateVerdict(**v) for v in verdict_data.get("verdicts", []) ]
            )
        else:
            parsed = json.loads(_strip_markdown_fences(response.text or "{}"))
            verdicts = [_CandidateVerdict(**v) for v in parsed.get("verdicts", [])]
    except Exception:
        # If Pass 2 fails transiently, keep Pass 1 annotations gracefully
        real_gaps = sum(1 for _, a in candidates if a.category == "gap")
        return annotations, real_gaps, 0

    verdict_map = {v.index: v for v in verdicts}
    filtered: list[ShelfAnnotation] = []
    real_gaps = 0
    false_gaps_removed = 0

    for idx, ann in enumerate(annotations):
        if ann.category not in ("gap", "violation"):
            filtered.append(ann)
            continue

        verdict = verdict_map.get(idx)
        if verdict is None:
            filtered.append(ann)
            if ann.category == "gap":
                real_gaps += 1
            continue

        if verdict.is_valid:
            updated = ShelfAnnotation(
                label=ann.label,
                category=ann.category,
                zone=ann.zone,
                box_2d=verdict.refined_box_2d or ann.box_2d,
            )
            filtered.append(updated)
            if ann.category == "gap":
                real_gaps += 1
        else:
            if ann.category == "gap":
                false_gaps_removed += 1

    return filtered, real_gaps, false_gaps_removed


def _compute_cache_key(img_bytes: bytes, preset_id: str, rules_text: str) -> str:
    h = hashlib.sha256()
    h.update(img_bytes)
    h.update(preset_id.encode("utf-8"))
    h.update(rules_text.encode("utf-8"))
    return h.hexdigest()


def analyze_shelf_image(
    image_path: str,
    planogram_preset: str = "general",
    planogram_rules: str = "",
    use_cache: bool = True,
) -> ShelfAnalysis:
    """Analyze a shelf image with 2-pass verification, deterministic scoring, and hash caching."""
    preset_id, effective_rules = resolve_planogram_rules(
        preset=planogram_preset,
        custom_rules=planogram_rules,
    )
    img_bytes, mime_type = _prepare_image_bytes(image_path)
    cache_key = _compute_cache_key(img_bytes, preset_id, effective_rules)

    if use_cache and cache_key in _ANALYSIS_CACHE:
        return _ANALYSIS_CACHE[cache_key].model_copy(deep=True)

    client = get_genai_client()

    try:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            config=types.GenerateContentConfig(
                system_instruction=ANALYSIS_SYSTEM_PROMPT,
                temperature=0.0,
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
    except Exception as exc:
        raise translate_gemini_error(exc) from exc

    zones = {
        k: ZoneAnalysis(**v) if isinstance(v, dict) else v
        for k, v in (payload.get("zones") or {}).items()
    }
    rule_checks = [
        RuleCheckResult(**r) if isinstance(r, dict) else r
        for r in (payload.get("rule_checks") or [])
    ]
    raw_annotations = [
        ShelfAnnotation(**a) if isinstance(a, dict) else a
        for a in (payload.get("annotations") or [])
    ]

    verified_annotations, real_gaps, false_gaps_removed = _verify_candidate_issues(
        client=client,
        img_bytes=img_bytes,
        mime_type=mime_type,
        annotations=raw_annotations,
    )

    violations = list(payload.get("violations") or [])
    deterministic_score = compute_deterministic_score(
        rule_checks=rule_checks,
        zones=zones,
        annotations=verified_annotations,
        violations=violations,
    )

    analysis = ShelfAnalysis(
        compliance_score=deterministic_score,
        summary=payload.get("summary", "Shelf analysis complete."),
        zones=zones,
        violations=violations,
        positive_observations=list(payload.get("positive_observations") or []),
        recommendations=list(payload.get("recommendations") or []),
        brands_detected=list(payload.get("brands_detected") or []),
        planogram_preset=preset_id,
        planogram_rules=effective_rules,
        rule_checks=rule_checks,
        annotations=verified_annotations,
        real_gaps_found=real_gaps,
        false_gaps_removed=false_gaps_removed,
    )

    if len(_ANALYSIS_CACHE) >= _MAX_CACHE_ENTRIES:
        _ANALYSIS_CACHE.pop(next(iter(_ANALYSIS_CACHE)))
    _ANALYSIS_CACHE[cache_key] = analysis.model_copy(deep=True)
    return analysis
