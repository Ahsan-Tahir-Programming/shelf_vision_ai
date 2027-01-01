# app/core/demo_seed.py
import json
import logging
import os

from app.core.config import GEMINI_API_KEY
from app.core.planogram import SAMPLE_SHELVES
from app.core.rag import get_audit_collection, save_audit
from app.models.schemas import ShelfAnalysis

logger = logging.getLogger(__name__)

_SAVED_SAMPLES_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "demo_assets", "saved_samples.json"
)


def ensure_demo_data_seeded() -> bool:
    """
    Populate ChromaDB on first boot from real saved sample runs
    so live visitors immediately see Demo Store A, B, and C without manual edits.
    """
    api_key = GEMINI_API_KEY or os.getenv("GEMINI_API_KEY")
    if not api_key or not os.path.exists(_SAVED_SAMPLES_PATH):
        return False

    try:
        collection = get_audit_collection()
        if collection.count() > 0:
            return False

        with open(_SAVED_SAMPLES_PATH, "r", encoding="utf-8") as f:
            saved = json.load(f)

        audit_dates = {
            "cereal_aisle": ("DEMO1001", "2026-12-28 09:30"),
            "packaged_juices": ("DEMO2001", "2026-12-28 11:15"),
            "spreads_aisle": ("DEMO3001", "2026-12-28 14:40"),
        }

        seeded_count = 0
        for sid, entry in saved.items():
            sample_info = SAMPLE_SHELVES.get(sid)
            if not sample_info:
                continue
            audit_id, audit_date = audit_dates.get(
                sid, (f"DEMO{seeded_count + 1}", "2026-12-28 12:00")
            )
            analysis = ShelfAnalysis(**entry["analysis"])
            save_audit(
                analysis=analysis,
                store_name=entry.get("store_name", sample_info["store_name"]),
                image_path=sample_info["image_path"],
                notes=entry.get("notes", sample_info["notes"]),
                audit_id=audit_id,
                audit_date=audit_date,
            )
            seeded_count += 1

        logger.info("Seeded %d saved sample audits into ChromaDB.", seeded_count)
        return seeded_count > 0
    except Exception as exc:
        logger.warning("Skipping demo seed: %s", exc)
        return False
