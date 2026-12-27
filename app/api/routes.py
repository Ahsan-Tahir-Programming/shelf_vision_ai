# app/api/routes.py
from datetime import datetime
import json
import os
import uuid
from fastapi import APIRouter, Body, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from langchain_core.messages import AIMessage, HumanMessage

from app.agents.agent import create_shelf_agent, extract_agent_response
from app.core.analyzer import (
    GeminiServiceError,
    analyze_shelf_image,
    translate_gemini_error,
)
from app.core.config import IMAGES_DIR
from app.core.planogram import PLANOGRAM_PRESETS, SAMPLE_SHELVES
from app.core.rag import (
    get_audit_by_id,
    get_database_stats,
    get_latest_audit_analysis,
    get_store_history,
    normalize_store_name,
    save_audit,
)
from app.core.rate_limit import rate_limiter
from app.models.schemas import (
    AnalyzeResponse,
    AuditHistoryItem,
    ChatResponse,
    HistoryResponse,
    ShelfAnalysis,
    StatsResponse,
)

router = APIRouter()

# In-memory cache of active agent sessions (keyed by normalized store_name).
# Automatically reconstructed from ChromaDB if missing after a server restart.
active_sessions: dict = {}

_ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
_MAX_CHAT_HISTORY_MESSAGES = 40
_MAX_ACTIVE_SESSIONS = 25


def _cache_session(store_key: str, session: dict) -> None:
    """Store an agent session with bounded LRU-style eviction to prevent RAM growth."""
    if store_key in active_sessions:
        active_sessions.pop(store_key)
    elif len(active_sessions) >= _MAX_ACTIVE_SESSIONS:
        oldest_key = next(iter(active_sessions))
        active_sessions.pop(oldest_key, None)
    active_sessions[store_key] = session


def _build_analyze_response(
    audit_id: str,
    store_name: str,
    audit_date: str,
    analysis: ShelfAnalysis,
    image_path: str = "",
    is_saved_sample: bool = False,
) -> AnalyzeResponse:
    zones_dict = {
        zone_name: {
            "status": zone_data.status,
            "products_present": zone_data.products_present,
            "details": zone_data.details,
        }
        for zone_name, zone_data in analysis.zones.items()
    }

    has_image = bool(image_path and os.path.exists(image_path))
    return AnalyzeResponse(
        audit_id=audit_id,
        store_name=store_name,
        compliance_score=analysis.compliance_score,
        summary=analysis.summary,
        brands_detected=analysis.brands_detected,
        violations=analysis.violations,
        positive_observations=analysis.positive_observations,
        recommendations=analysis.recommendations,
        zones=zones_dict,
        planogram_preset=analysis.planogram_preset,
        planogram_rules=analysis.planogram_rules,
        rule_checks=analysis.rule_checks,
        annotations=analysis.annotations,
        real_gaps_found=analysis.real_gaps_found,
        false_gaps_removed=analysis.false_gaps_removed,
        is_saved_sample=is_saved_sample,
        image_url=f"/api/audits/{audit_id}/image" if has_image else None,
        audit_date=audit_date,
    )


def _get_or_restore_session(store_key: str) -> dict:
    """Return an active session or restore it from the latest ChromaDB audit."""
    if store_key in active_sessions:
        return active_sessions[store_key]

    latest_analysis = get_latest_audit_analysis(store_key)
    if latest_analysis is None:
        raise HTTPException(
            status_code=404,
            detail=f"No active session for '{store_key}'. Please analyze an image first.",
        )

    try:
        agent = create_shelf_agent(analysis=latest_analysis, store_name=store_key)
    except Exception as exc:
        err = translate_gemini_error(exc)
        raise HTTPException(status_code=err.status_code, detail=str(err))

    session = {
        "agent": agent,
        "chat_history": [],
        "analysis": latest_analysis,
    }
    _cache_session(store_key, session)
    return session


# ============================================================
# GET /api/planograms & GET /api/samples
# ============================================================

@router.get("/planograms")
async def list_planograms():
    """Return available retail planogram presets."""
    return {"presets": list(PLANOGRAM_PRESETS.values())}


@router.get("/samples")
async def list_samples():
    """Return 1-click sample shelf scenarios for live demos."""
    samples = []
    for sample in SAMPLE_SHELVES.values():
        samples.append(
            {
                "id": sample["id"],
                "title": sample["title"],
                "subtitle": sample["subtitle"],
                "store_name": sample["store_name"],
                "planogram_preset": sample["planogram_preset"],
                "notes": sample["notes"],
                "image_url": f"/api/samples/{sample['id']}/image",
            }
        )
    return {"samples": samples}


@router.get("/samples/{sample_id}/image")
async def get_sample_image(sample_id: str):
    """Serve a sample shelf image."""
    sample = SAMPLE_SHELVES.get(sample_id)
    if not sample or not os.path.exists(sample["image_path"]):
        raise HTTPException(status_code=404, detail="Sample image not found.")
    return FileResponse(sample["image_path"], media_type="image/jpeg")


# ============================================================
# POST /api/analyze & POST /api/demo/analyze/{sample_id}
# ============================================================

@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze_shelf(
    request: Request,
    store_name: str = Form(...),
    notes: str = Form(""),
    planogram_preset: str = Form("general"),
    planogram_rules: str = Form(""),
    image: UploadFile = File(...),
):
    """Accept a shelf image upload and store name, returning structured analysis."""
    if not image.content_type or not image.content_type.startswith("image/"):
        raise HTTPException(
            status_code=400,
            detail="File must be an image (jpg, png, webp, etc.)",
        )

    normalized_store = normalize_store_name(store_name)
    if not normalized_store:
        raise HTTPException(status_code=400, detail="Store name cannot be empty.")

    rate_limiter.check_and_record(request, "analyze")

    audit_id = str(uuid.uuid4())[:8].upper()
    raw_ext = os.path.splitext(image.filename or "")[1].lower()
    suffix = raw_ext if raw_ext in _ALLOWED_EXTENSIONS else ".jpg"

    os.makedirs(IMAGES_DIR, exist_ok=True)
    saved_image_path = os.path.join(IMAGES_DIR, f"{audit_id}{suffix}")

    content = await image.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded image file is empty.")

    with open(saved_image_path, "wb") as out_file:
        out_file.write(content)

    try:
        analysis = analyze_shelf_image(
            saved_image_path,
            planogram_preset=planogram_preset,
            planogram_rules=planogram_rules,
            use_cache=True,
        )

        record = save_audit(
            analysis=analysis,
            store_name=normalized_store,
            image_path=saved_image_path,
            notes=notes,
            audit_id=audit_id,
        )

        agent = create_shelf_agent(
            analysis=analysis,
            store_name=normalized_store,
        )
        _cache_session(
            normalized_store,
            {
                "agent": agent,
                "chat_history": [],
                "analysis": analysis,
            },
        )

        return _build_analyze_response(
            audit_id=record.audit_id,
            store_name=normalized_store,
            audit_date=record.audit_date,
            analysis=analysis,
            image_path=saved_image_path,
            is_saved_sample=False,
        )

    except HTTPException:
        if os.path.exists(saved_image_path):
            os.unlink(saved_image_path)
        raise
    except GeminiServiceError as e:
        if os.path.exists(saved_image_path):
            os.unlink(saved_image_path)
        raise HTTPException(status_code=e.status_code, detail=str(e))
    except Exception as e:
        if os.path.exists(saved_image_path):
            os.unlink(saved_image_path)
        err = translate_gemini_error(e)
        raise HTTPException(status_code=err.status_code, detail=str(err))


@router.post("/demo/analyze/{sample_id}", response_model=AnalyzeResponse)
async def analyze_sample_shelf(
    request: Request,
    sample_id: str,
    payload: dict = Body(default={}),
):
    """
    Return a saved sample result (default, 0 quota) or run a live Gemini analysis
    when `live=True`.
    """
    sample = SAMPLE_SHELVES.get(sample_id)
    if not sample or not os.path.exists(sample["image_path"]):
        raise HTTPException(status_code=404, detail="Sample shelf not found.")

    store_name = normalize_store_name(
        payload.get("store_name") or sample["store_name"]
    )
    run_live = bool(payload.get("live", False))

    if not run_live:
        history = get_store_history(store_name)
        if history:
            latest = history[0]
            meta = latest["metadata"]
            analysis_json = meta.get("analysis_json")
            if analysis_json:
                saved_analysis = ShelfAnalysis(**json.loads(analysis_json))
                return _build_analyze_response(
                    audit_id=latest["audit_id"],
                    store_name=store_name,
                    audit_date=meta.get("audit_date", ""),
                    analysis=saved_analysis,
                    image_path=meta.get("image_path", sample["image_path"]),
                    is_saved_sample=True,
                )

    rate_limiter.check_and_record(request, "analyze")

    planogram_preset = payload.get("planogram_preset") or sample["planogram_preset"]
    planogram_rules = payload.get("planogram_rules", "")
    notes = payload.get("notes") or sample["notes"]
    audit_id = str(uuid.uuid4())[:8].upper()

    try:
        analysis = analyze_shelf_image(
            sample["image_path"],
            planogram_preset=planogram_preset,
            planogram_rules=planogram_rules,
            use_cache=not run_live,
        )

        record = save_audit(
            analysis=analysis,
            store_name=store_name,
            image_path=sample["image_path"],
            notes=notes,
            audit_id=audit_id,
        )

        agent = create_shelf_agent(analysis=analysis, store_name=store_name)
        _cache_session(
            store_name,
            {
                "agent": agent,
                "chat_history": [],
                "analysis": analysis,
            },
        )

        return _build_analyze_response(
            audit_id=record.audit_id,
            store_name=store_name,
            audit_date=record.audit_date,
            analysis=analysis,
            image_path=sample["image_path"],
            is_saved_sample=False,
        )
    except HTTPException:
        raise
    except GeminiServiceError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
    except Exception as e:
        err = translate_gemini_error(e)
        raise HTTPException(status_code=err.status_code, detail=str(err))


# ============================================================
# GET /api/audits/{audit_id} & /api/audits/{audit_id}/image
# ============================================================

@router.get("/audits/{audit_id}", response_model=AnalyzeResponse)
async def get_audit_detail(audit_id: str):
    """Retrieve a full past audit record for inspecting history in the dashboard."""
    record = get_audit_by_id(audit_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Audit '{audit_id}' not found.")

    meta = record["metadata"]
    return _build_analyze_response(
        audit_id=record["audit_id"],
        store_name=meta.get("store_name", "unknown"),
        audit_date=meta.get("audit_date", ""),
        analysis=record["analysis"],
        image_path=meta.get("image_path", ""),
        is_saved_sample=record["audit_id"].startswith("DEMO"),
    )


@router.get("/audits/{audit_id}/image")
async def get_audit_image(audit_id: str):
    """Serve the shelf image associated with a stored audit."""
    record = get_audit_by_id(audit_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Audit '{audit_id}' not found.")

    image_path = record["metadata"].get("image_path", "")
    if not image_path or not os.path.exists(image_path):
        raise HTTPException(status_code=404, detail="Audit image file not available.")

    return FileResponse(image_path)


# ============================================================
# POST /api/chat
# ============================================================

@router.post("/chat", response_model=ChatResponse)
async def chat_with_agent(
    request: Request,
    store_name: str = Form(...),
    message: str = Form(...),
):
    """Send a chat message about the analyzed shelf; preserves full history."""
    key = normalize_store_name(store_name)
    if not key:
        raise HTTPException(status_code=400, detail="Store name cannot be empty.")

    clean_message = message.strip()
    if not clean_message:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    rate_limiter.check_and_record(request, "chat")

    session = _get_or_restore_session(key)
    agent = session["agent"]
    chat_history: list = session["chat_history"]

    try:
        turn_messages = [*chat_history, HumanMessage(content=clean_message)]
        result = agent.invoke({"messages": turn_messages})
        response_text, tools_used = extract_agent_response(result)

        chat_history.append(HumanMessage(content=clean_message))
        chat_history.append(AIMessage(content=response_text))
        if len(chat_history) > _MAX_CHAT_HISTORY_MESSAGES:
            del chat_history[:-_MAX_CHAT_HISTORY_MESSAGES]

        return ChatResponse(
            response=response_text,
            store_name=key,
            tools_used=tools_used,
        )

    except HTTPException:
        raise
    except GeminiServiceError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
    except Exception as e:
        err = translate_gemini_error(e)
        raise HTTPException(status_code=err.status_code, detail=str(err))


# ============================================================
# GET /api/history/{store_name} & GET /api/stats & GET /api/health
# ============================================================

@router.get("/history/{store_name}", response_model=HistoryResponse)
async def get_history(store_name: str):
    """Return all past audits for a specific store."""
    normalized_store = normalize_store_name(store_name)
    history = get_store_history(normalized_store)

    audits = []
    for audit in history:
        meta = audit["metadata"]
        audits.append(
            AuditHistoryItem(
                audit_id=audit["audit_id"],
                audit_date=meta.get("audit_date", ""),
                compliance_score=meta.get("compliance_score", 0),
                violations_count=meta.get("violations_count", 0),
                notes=meta.get("notes", ""),
                planogram_preset=meta.get("planogram_preset", "general"),
            )
        )

    return HistoryResponse(
        store_name=normalized_store,
        total_audits=len(audits),
        audits=audits,
    )


@router.get("/stats", response_model=StatsResponse)
async def get_stats():
    """Return statistics across all stores."""
    stats = get_database_stats()

    if stats["total_audits"] == 0:
        return StatsResponse(
            total_audits=0,
            stores=[],
            average_score=0.0,
            highest_score=0,
            lowest_score=0,
        )

    return StatsResponse(
        total_audits=stats["total_audits"],
        stores=stats["stores"],
        average_score=stats.get("average_score", 0.0),
        highest_score=stats.get("highest_score", 0),
        lowest_score=stats.get("lowest_score", 0),
    )


@router.get("/health")
async def health_check():
    """Simple health check — confirms API is running."""
    return {
        "status": "healthy",
        "service": "ShelfVision AI",
        "timestamp": datetime.now().isoformat(),
        "quota_usage": rate_limiter.get_usage(),
    }
