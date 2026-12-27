# app/models/schemas.py
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator

class ZoneAnalysis(BaseModel):
    """Analysis for a single shelf zone."""

    status: Literal["pass", "fail"] = Field(description="pass or fail")
    products_present: list[str] = Field(
        default_factory=list,
        description="List of products/brands found here",
    )
    details: str = Field(description="Detailed assessment of this zone")

    @field_validator("status", mode="before")
    @classmethod
    def normalize_status(cls, value: str) -> str:
        normalized = str(value).strip().lower()
        return "pass" if normalized == "pass" else "fail"

class RuleCheckResult(BaseModel):
    """Evaluation of an individual planogram compliance rule."""

    rule: str = Field(description="Short title or summary of the planogram rule")
    status: Literal["pass", "fail", "warning"] = Field(
        description="pass, fail, or warning"
    )
    evidence: str = Field(description="Visual evidence observed on the shelf")

    @field_validator("status", mode="before")
    @classmethod
    def normalize_rule_status(cls, value: str) -> str:
        normalized = str(value).strip().lower()
        if normalized in ("pass", "fail", "warning"):
            return normalized
        return "warning"

class ShelfAnnotation(BaseModel):
    """Normalized visual bounding box annotation (0-1000 scale)."""

    label: str = Field(description="Short label for the detected item or issue")
    category: Literal["compliant", "violation", "gap", "zone"] = Field(
        description="Visual category for color-coding"
    )
    zone: str = Field(
        default="eye_level",
        description="Zone name such as eye_level, golden_zone, top_shelf, bottom_shelf",
    )
    box_2d: list[int] = Field(
        description="Normalized coordinates [ymin, xmin, ymax, xmax] from 0 to 1000"
    )

    @field_validator("category", mode="before")
    @classmethod
    def normalize_category(cls, value: str) -> str:
        normalized = str(value).strip().lower()
        if normalized in ("compliant", "violation", "gap", "zone"):
            return normalized
        return "zone"

    @field_validator("box_2d", mode="before")
    @classmethod
    def clamp_box(cls, value: list) -> list[int]:
        if not isinstance(value, (list, tuple)) or len(value) != 4:
            return [0, 0, 100, 100]
        coords = [max(0, min(1000, int(round(float(v))))) for v in value]
        ymin, xmin, ymax, xmax = coords
        if ymax < ymin:
            ymin, ymax = ymax, ymin
        if xmax < xmin:
            xmin, xmax = xmax, xmin
        return [ymin, xmin, ymax, xmax]

class ShelfAnalysis(BaseModel):
    """Complete structured analysis of a shelf image."""

    compliance_score: int = Field(
        ge=0, le=100, description="Overall score from 0 to 100"
    )
    summary: str = Field(description="One sentence summary of overall shelf condition")
    zones: dict[str, ZoneAnalysis] = Field(description="Analysis per zone")
    violations: list[str] = Field(
        default_factory=list, description="List of specific violations found"
    )
    positive_observations: list[str] = Field(
        default_factory=list, description="List of things done well"
    )
    recommendations: list[str] = Field(
        default_factory=list, description="Top 3 prioritized recommendations"
    )
    brands_detected: list[str] = Field(
        default_factory=list, description="All brand names detected on shelf"
    )
    planogram_preset: str = Field(
        default="general", description="Planogram preset evaluated against"
    )
    planogram_rules: str = Field(
        default="", description="Planogram rules text evaluated against"
    )
    rule_checks: list[RuleCheckResult] = Field(
        default_factory=list, description="Per-rule compliance verdicts"
    )
    annotations: list[ShelfAnnotation] = Field(
        default_factory=list, description="Visual bounding box annotations"
    )
    real_gaps_found: int = Field(
        default=0, description="Number of verified real out-of-stock gaps"
    )
    false_gaps_removed: int = Field(
        default=0, description="Number of false-positive gaps removed by Pass 2"
    )

    @field_validator("compliance_score", mode="before")
    @classmethod
    def clamp_score(cls, value: int | float | str) -> int:
        score = int(round(float(value)))
        return max(0, min(100, score))

class AuditRecord(BaseModel):
    """A single audit record stored in the vector database."""

    audit_id: str = Field(description="Unique ID for this audit")
    store_name: str = Field(description="Name of the store")
    image_path: str = Field(description="Path to the shelf image")
    analysis: ShelfAnalysis = Field(description="Full structured analysis")
    audit_date: str = Field(description="Date of audit YYYY-MM-DD HH:MM")
    notes: str = Field(default="", description="Optional manager notes")

# ── Request Models ──
class AnalyzeRequest(BaseModel):
    store_name: str
    notes: Optional[str] = ""

class ChatRequest(BaseModel):
    store_name: str
    message: str
    audit_id: Optional[str] = None

class HistoryRequest(BaseModel):
    store_name: str

# ── Response Models ──
class AnalyzeResponse(BaseModel):
    audit_id: str
    store_name: str
    compliance_score: int
    summary: str
    brands_detected: list[str]
    violations: list[str]
    positive_observations: list[str] = Field(default_factory=list)
    recommendations: list[str]
    zones: dict
    planogram_preset: str = "general"
    planogram_rules: str = ""
    rule_checks: list[RuleCheckResult] = Field(default_factory=list)
    annotations: list[ShelfAnnotation] = Field(default_factory=list)
    real_gaps_found: int = 0
    false_gaps_removed: int = 0
    is_saved_sample: bool = False
    cached: bool = False
    image_url: Optional[str] = None
    audit_date: str
    message: str = "Analysis complete"

class ChatResponse(BaseModel):
    response: str
    store_name: str
    tools_used: list[str] = Field(default_factory=list)

class AuditHistoryItem(BaseModel):
    audit_id: str
    audit_date: str
    compliance_score: int
    violations_count: int
    notes: str = ""
    planogram_preset: str = "general"

class HistoryResponse(BaseModel):
    store_name: str
    total_audits: int
    audits: list[AuditHistoryItem]

class StatsResponse(BaseModel):
    total_audits: int
    stores: list[str]
    average_score: float
    highest_score: int
    lowest_score: int