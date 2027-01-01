# app/core/analyzer.py
import hashlib
import io
import json
import os
from typing import Literal, Optional
import google.genai as genai
from google.genai import types
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from app.core.config import GEMINI_API_KEY, GEMINI_MODEL, GEMINI_PASS1_MODEL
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

_ROW_BANDS: list[tuple[str, float, float]] = [
    ("top_shelf", 0.00, 0.28),
    ("eye_level", 0.22, 0.54),
    ("golden_zone", 0.48, 0.78),
    ("bottom_shelf", 0.72, 1.00),
]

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


class _RowGapFinding(BaseModel):
    zone: Literal["top_shelf", "eye_level", "golden_zone", "bottom_shelf"]
    label: str = Field(description="Short 2-4 word gap label, e.g. 'Golden Zone Gap'")
    box_2d: list[int] = Field(
        description="Normalized [ymin, xmin, ymax, xmax] (0-1000) within THAT row crop"
    )


class _RowGapScanResponse(BaseModel):
    gaps: list[_RowGapFinding] = Field(
        default_factory=list,
        description="All clearly visible empty out-of-stock shelf voids across the 4 row crops",
    )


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

# new
def _clean_annotation_label(label: str) -> str:
    """Collapse consecutive duplicate words (e.g. 'Bottom Bottom Shelf Gap')."""
    words = label.strip().split()
    deduped: list[str] = []
    for w in words:
        if not deduped or deduped[-1].lower() != w.lower():
            deduped.append(w)
    return " ".join(deduped)[:40]


def _box_iou(a: list[int], b: list[int]) -> float:
    ay1, ax1, ay2, ax2 = a
    by1, bx1, by2, bx2 = b
    iy1, ix1 = max(ay1, by1), max(ax1, bx1)
    iy2, ix2 = min(ay2, by2), min(ax2, bx2)
    inter = max(0, iy2 - iy1) * max(0, ix2 - ix1)
    if inter == 0:
        return 0.0
    area_a = max(1, (ay2 - ay1) * (ax2 - ax1))
    area_b = max(1, (by2 - by1) * (bx2 - bx1))
    return inter / float(area_a + area_b - inter)


def _deduplicate_annotations(annotations: list[ShelfAnnotation]) -> list[ShelfAnnotation]:
    """Remove duplicate/heavily overlapping boxes, prioritizing violations & gaps."""
    priority = {"violation": 4, "gap": 3, "zone": 2, "compliant": 1}
    sorted_anns = sorted(
        annotations,
        key=lambda a: priority.get(a.category, 0),
        reverse=True,
    )
    kept: list[ShelfAnnotation] = []
    for cand in sorted_anns:
        cy1, cx1, cy2, cx2 = cand.box_2d
        if (cy2 - cy1) < 15 or (cx2 - cx1) < 15:
            continue
        is_dup = False
        for existing in kept:
            if existing.category == cand.category and _box_iou(existing.box_2d, cand.box_2d) >= 0.45:
                is_dup = True
                break
            if _box_iou(existing.box_2d, cand.box_2d) >= 0.75:
                is_dup = True
                break
        if not is_dup:
            kept.append(cand)
    return kept


def _call_with_model_fallback(
    client: genai.Client,
    primary_model: str,
    fallback_model: str,
    config: types.GenerateContentConfig,
    contents: list,
):
    """Call primary model, falling back on transient 503/404 errors."""
    models_to_try = []
    for m in (primary_model, fallback_model, "gemini-3.1-flash-lite"):
        if m and m not in models_to_try:
            models_to_try.append(m)

    last_exc = None
    for idx, model_name in enumerate(models_to_try):
        try:
            return client.models.generate_content(
                model=model_name,
                config=config,
                contents=contents,
            )
        except Exception as exc:
            last_exc = exc
            msg = str(exc).lower()
            is_fallbackable = (
                "503" in msg
                or "unavailable" in msg
                or "overloaded" in msg
                or "404" in msg
                or "not_found" in msg
            )
            if is_fallbackable and idx < len(models_to_try) - 1:
                continue
            raise
    raise last_exc


def _detect_row_gaps(
    client: genai.Client,
    img_bytes: bytes,
    mime_type: str,
) -> list[ShelfAnnotation]:
    """
    Crop the shelf image into 4 horizontal row strips and scan each row
    individually for empty out-of-stock shelf gaps, mapping boxes back to 0-1000.
    """
    try:
        with Image.open(io.BytesIO(img_bytes)) as full_img:
            rgb_img = full_img.convert("RGB")
            w, h = rgb_img.size
            contents: list = [
                (
                    "Inspect each of these 4 cropped horizontal shelf rows individually for empty "
                    "out-of-stock shelf gaps (where products are missing and bare shelf deck/back wall is exposed). "
                    "Return coordinates [ymin, xmin, ymax, xmax] (0-1000) relative to THAT row crop. "
                    "If a row has no clear empty gap, do not invent one."
                )
            ]
            for zone_name, y0, y1 in _ROW_BANDS:
                crop = rgb_img.crop((0, int(y0 * h), w, int(y1 * h)))
                buf = io.BytesIO()
                crop.save(buf, format="JPEG", quality=90)
                contents.append(f"Row crop for zone='{zone_name}':")
                contents.append(
                    types.Part.from_bytes(data=buf.getvalue(), mime_type="image/jpeg")
                )

        response = _call_with_model_fallback(
            client=client,
            primary_model=GEMINI_PASS1_MODEL,
            fallback_model=GEMINI_MODEL,
            config=types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
                response_schema=_RowGapScanResponse,
            ),
            contents=contents,
        )

        if getattr(response, "parsed", None) is not None:
            parsed_obj = response.parsed
            findings = (
                parsed_obj.gaps
                if hasattr(parsed_obj, "gaps")
                else [_RowGapFinding(**g) for g in parsed_obj.get("gaps", [])]
            )
        else:
            parsed = json.loads(_strip_markdown_fences(response.text or "{}"))
            findings = [_RowGapFinding(**g) for g in parsed.get("gaps", [])]
    except Exception:
        return []

    band_map = {z: (y0, y1) for z, y0, y1 in _ROW_BANDS}
    mapped: list[ShelfAnnotation] = []
    for f in findings:
        if f.zone not in band_map or len(f.box_2d) != 4:
            continue
        y0, y1 = band_map[f.zone]
        ry1, rx1, ry2, rx2 = [max(0, min(1000, int(v))) for v in f.box_2d]
        full_ymin = int(round((y0 + (ry1 / 1000.0) * (y1 - y0)) * 1000))
        full_ymax = int(round((y0 + (ry2 / 1000.0) * (y1 - y0)) * 1000))
        mapped.append(
            ShelfAnnotation(
                label=_clean_annotation_label(f.label),
                category="gap",
                zone=f.zone,
                box_2d=[full_ymin, rx1, full_ymax, rx2],
            )
        )
    return mapped


def compute_deterministic_score(
    rule_checks: list[RuleCheckResult],
    zones: dict[str, ZoneAnalysis],
    annotations: list[ShelfAnnotation],
    violations: list[str],
) -> int:
    """Compute a deterministic 0-100 compliance score from structured findings."""
    if rule_checks:
        weights = {"pass": 1.0, "warning": 0.7, "fail": 0.35}
        rule_score = (
            sum(weights.get(rc.status, 0.5) for rc in rule_checks) / len(rule_checks)
        ) * 100.0
    else:
        rule_score = 85.0

    zone_fails = sum(1 for z in zones.values() if z.status == "fail")
    gap_count = sum(1 for a in annotations if a.category == "gap")
    violation_box_count = sum(1 for a in annotations if a.category == "violation")
    issue_count = max(len(violations), gap_count + violation_box_count)

    penalty = (zone_fails * 3.0) + min(15.0, issue_count * 2.5)
    return int(round(max(0.0, min(100.0, rule_score - penalty))))


def _reconcile_analysis_state(
    raw_summary: str,
    zones: dict[str, ZoneAnalysis],
    rule_checks: list[RuleCheckResult],
    annotations: list[ShelfAnnotation],
    violations: list[str],
    positives: list[str],
) -> tuple[str, list[str], list[str], int]:
    """
    Ensure zones, rule_checks, violations, positive_observations, summary,
    and deterministic compliance_score are 100% consistent with verified annotations.
    """
    cleaned_violations = list(violations)
    cleaned_positives = list(positives)
    gap_zones = sorted({a.zone for a in annotations if a.category == "gap"})
    viol_zones = sorted({a.zone for a in annotations if a.category == "violation"})
    real_gaps = sum(1 for a in annotations if a.category == "gap")
    viol_boxes = [a for a in annotations if a.category == "violation"]

    # 1. Any zone containing a verified gap or violation must fail
    for z_key in set(gap_zones) | set(viol_zones):
        if z_key in zones:
            zone_obj = zones[z_key]
            zone_issues = [
                a.label for a in annotations
                if a.zone == z_key and a.category in ("gap", "violation")
            ]
            if zone_obj.status != "fail":
                zone_obj.status = "fail"
                if zone_issues:
                    zone_obj.details = (
                        f"{zone_obj.details.rstrip('. ')}. "
                        f"Verified issue(s): {', '.join(zone_issues)}."
                    )

    # 2. Reconcile rule_checks against verified gaps/violations
    if real_gaps > 0:
        for rc in rule_checks:
            r_low = rc.rule.lower()
            if rc.status == "pass" and any(
                kw in r_low for kw in ("gap", "empty", "out-of-stock", "void", "front-faced")
            ):
                rc.status = "fail"
                rc.evidence = (
                    f"{real_gaps} verified out-of-stock gap(s) detected in "
                    f"{', '.join(z.replace('_', ' ') for z in gap_zones)}."
                )

    if viol_boxes:
        for rc in rule_checks:
            r_low = rc.rule.lower()
            if rc.status == "pass" and any(
                kw in r_low for kw in ("upright", "tilted", "sideways", "inverted", "facing", "misplaced")
            ):
                rc.status = "fail"
                rc.evidence = (
                    f"Verified placement violation(s): {', '.join(a.label for a in viol_boxes)}."
                )

    # 3. Ensure violations list reflects verified gaps
    if real_gaps > 0 and not any(
        "gap" in v.lower() or "stock" in v.lower() or "void" in v.lower()
        for v in cleaned_violations
    ):
        cleaned_violations.append(
            f"{real_gaps} out-of-stock gap(s) detected in "
            f"{', '.join(z.replace('_', ' ') for z in gap_zones)}."
        )

    # 4. Filter contradictory positive observations when gaps or violations exist
    if real_gaps > 0 or cleaned_violations:
        contradictory_phrases = (
            "zero gap",
            "zero empty",
            "no gap",
            "no empty",
            "zero void",
            "zero stock void",
            "no out-of-stock",
            "zero violation",
            "flawless",
            "100% front-facing",
            "100% shelf facing",
        )
        cleaned_positives = [
            p for p in cleaned_positives
            if not any(phrase in p.lower() for phrase in contradictory_phrases)
        ]

    # 5. Recompute deterministic score after zone & rule reconciliation
    score = compute_deterministic_score(
        rule_checks=rule_checks,
        zones=zones,
        annotations=annotations,
        violations=cleaned_violations,
    )

    gap_zone_names = [z.replace("_", " ") for z in gap_zones]

    if real_gaps == 0 and not viol_boxes and not cleaned_violations and score >= 90:
        return (
            f"Excellent compliance ({score}/100) with all shelf zones stocked and zero verified violations.",
            [],
            cleaned_positives,
            score,
        )

    if score < 70:
        summary = (
            f"Critical compliance ({score}/100): {len(cleaned_violations)} violation(s) "
            f"and {real_gaps} verified out-of-stock gap(s) require restocking"
            + (f" ({', '.join(gap_zone_names)})." if gap_zone_names else ".")
        )
        return summary, cleaned_violations, cleaned_positives, score

    if score < 90 or real_gaps > 0 or cleaned_violations:
        summary = (
            f"Moderate compliance ({score}/100): {len(cleaned_violations)} violation(s) "
            f"and {real_gaps} verified gap(s) noted"
            + (f" in {', '.join(gap_zone_names)}." if gap_zone_names else " for review.")
        )
        return summary, cleaned_violations, cleaned_positives, score

    return (
        raw_summary or f"Strong compliance ({score}/100) across audited shelf zones.",
        cleaned_violations,
        cleaned_positives,
        score,
    )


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
2. Produce 5 to 10 non-overlapping visual `annotations` with short readable labels (2-4 words) and tight normalized bounding boxes `box_2d: [ymin, xmin, ymax, xmax]` (0-1000):
   - Mark EVERY visible empty out-of-stock shelf void as category='gap' tightly around the empty shelf space ONLY.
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
                else [_CandidateVerdict(**v) for v in verdict_data.get("verdicts", [])]
            )
        else:
            parsed = json.loads(_strip_markdown_fences(response.text or "{}"))
            verdicts = [_CandidateVerdict(**v) for v in parsed.get("verdicts", [])]
    except Exception:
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
    """Analyze a shelf image with row-crop gap scan, Pass 2 verification, deterministic scoring, and hash caching."""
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
        response = _call_with_model_fallback(
            client=client,
            primary_model=GEMINI_PASS1_MODEL,
            fallback_model=GEMINI_MODEL,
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
        ShelfAnnotation(
            label=_clean_annotation_label(a["label"] if isinstance(a, dict) else a.label),
            category=a["category"] if isinstance(a, dict) else a.category,
            zone=a["zone"] if isinstance(a, dict) else a.zone,
            box_2d=a["box_2d"] if isinstance(a, dict) else a.box_2d,
        )
        for a in (payload.get("annotations") or [])
    ]

    # Row-crop scan to catch any missed shelf-row gaps (e.g., 3rd shelf / golden zone)
    row_gaps = _detect_row_gaps(client=client, img_bytes=img_bytes, mime_type=mime_type)
    merged_annotations = _deduplicate_annotations([*raw_annotations, *row_gaps])

    verified_annotations, real_gaps, false_gaps_removed = _verify_candidate_issues(
        client=client,
        img_bytes=img_bytes,
        mime_type=mime_type,
        annotations=merged_annotations,
    )
    verified_annotations = _deduplicate_annotations(verified_annotations)
    real_gaps = sum(1 for a in verified_annotations if a.category == "gap")

    reconciled_summary, reconciled_violations, reconciled_positives, deterministic_score = (
        _reconcile_analysis_state(
            raw_summary=payload.get("summary", ""),
            zones=zones,
            rule_checks=rule_checks,
            annotations=verified_annotations,
            violations=list(payload.get("violations") or []),
            positives=list(payload.get("positive_observations") or []),
        )
    )

    analysis = ShelfAnalysis(
        compliance_score=deterministic_score,
        summary=reconciled_summary,
        zones=zones,
        violations=reconciled_violations,
        positive_observations=reconciled_positives,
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
