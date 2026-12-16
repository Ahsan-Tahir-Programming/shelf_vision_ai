# app/core/rag.py
from datetime import datetime
import json
import os
from typing import Optional
import uuid

import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
from chromadb.config import Settings
from google import genai

from app.core.config import CHROMA_DB_PATH, GEMINI_API_KEY, GEMINI_EMBEDDING_MODEL
from app.models.schemas import AuditRecord, ShelfAnalysis

_chroma_client = None
_audit_collection = None


def normalize_store_name(store_name: str) -> str:
    """Normalize store names consistently across storage, queries, and tools."""
    return store_name.strip().lower()


class GeminiEmbeddingFunction(EmbeddingFunction):
    """Custom ChromaDB embedding function using the google.genai SDK."""

    def __init__(self, api_key: Optional[str] = None):
        self._api_key = api_key
        self._client: Optional[genai.Client] = None

    def _get_client(self) -> genai.Client:
        if self._client is None:
            key = self._api_key or GEMINI_API_KEY or os.getenv("GEMINI_API_KEY")
            if not key:
                raise RuntimeError("GEMINI_API_KEY is required for embeddings.")
            self._client = genai.Client(api_key=key)
        return self._client

    def __call__(self, input: Documents) -> Embeddings:
        client = self._get_client()
        embeddings = []
        for text in input:
            result = client.models.embed_content(
                model=GEMINI_EMBEDDING_MODEL,
                contents=text,
            )
            embeddings.append(result.embeddings[0].values)
        return embeddings


def get_audit_collection():
    """Lazily initialize and return the persistent ChromaDB collection."""
    global _chroma_client, _audit_collection
    if _audit_collection is None:
        os.makedirs(CHROMA_DB_PATH, exist_ok=True)
        _chroma_client = chromadb.PersistentClient(
            path=CHROMA_DB_PATH,
            settings=Settings(anonymized_telemetry=False),
        )
        _audit_collection = _chroma_client.get_or_create_collection(
            name="shelf_audits",
            embedding_function=GeminiEmbeddingFunction(),
            metadata={"description": "Retail shelf compliance audit history"},
        )
    return _audit_collection


def _zone_status(analysis: ShelfAnalysis, zone_key: str) -> str:
    zone = analysis.zones.get(zone_key)
    return zone.status if zone is not None else "N/A"


def save_audit(
    analysis: ShelfAnalysis,
    store_name: str,
    image_path: str,
    notes: str = "",
    audit_id: Optional[str] = None,
    audit_date: Optional[str] = None,
) -> AuditRecord:
    """Save a shelf analysis to ChromaDB for future retrieval and history."""
    collection = get_audit_collection()
    normalized_store = normalize_store_name(store_name)
    audit_id = audit_id or str(uuid.uuid4())[:8].upper()
    audit_date = audit_date or datetime.now().strftime("%Y-%m-%d %H:%M")

    record = AuditRecord(
        audit_id=audit_id,
        store_name=normalized_store,
        image_path=image_path,
        analysis=analysis,
        audit_date=audit_date,
        notes=notes,
    )

    violations_text = (
        "\n".join(f"- {v}" for v in analysis.violations)
        if analysis.violations
        else "- No violations found"
    )
    observations_text = "\n".join(
        f"- {o}" for o in analysis.positive_observations
    ) or "- None recorded"
    recommendations_text = "\n".join(
        f"{i + 1}. {r}" for i, r in enumerate(analysis.recommendations)
    )
    rules_text = (
        "\n".join(
            f"- [{rc.status.upper()}] {rc.rule}: {rc.evidence}"
            for rc in analysis.rule_checks
        )
        if analysis.rule_checks
        else "- General evaluation"
    )

    document_text = f"""
Store: {normalized_store}
Date: {audit_date}
Audit ID: {audit_id}
Planogram Preset: {analysis.planogram_preset}
Compliance Score: {analysis.compliance_score}/100
Summary: {analysis.summary}

Brands Detected: {', '.join(analysis.brands_detected)}

Zone Results:
- Eye Level: {_zone_status(analysis, 'eye_level')}
- Golden Zone: {_zone_status(analysis, 'golden_zone')}
- Top Shelf: {_zone_status(analysis, 'top_shelf')}
- Bottom Shelf: {_zone_status(analysis, 'bottom_shelf')}

Planogram Rule Checks:
{rules_text}

Violations Found:
{violations_text}

Positive Observations:
{observations_text}

Recommendations:
{recommendations_text}

Notes: {notes if notes else 'None'}
""".strip()

    collection.add(
        documents=[document_text],
        metadatas=[
            {
                "audit_id": audit_id,
                "store_name": normalized_store,
                "compliance_score": analysis.compliance_score,
                "audit_date": audit_date,
                "image_path": image_path,
                "notes": notes,
                "planogram_preset": analysis.planogram_preset,
                "violations_count": len(analysis.violations),
                "brands": ", ".join(analysis.brands_detected),
                "analysis_json": json.dumps(analysis.model_dump()),
            }
        ],
        ids=[audit_id],
    )

    return record

def retrieve_relevant_audits(
    query: str,
    store_name: Optional[str] = None,
    n_results: int = 3,
) -> list[dict]:
    """Search ChromaDB semantically for audits relevant to the query."""
    collection = get_audit_collection()
    total_docs = collection.count()
    if total_docs == 0:
        return []

    where_filter = None
    if store_name:
        normalized_store = normalize_store_name(store_name)
        matching = collection.get(
            where={"store_name": {"$eq": normalized_store}},
            include=[],
        )
        store_count = len(matching.get("ids", []))
        if store_count == 0:
            return []
        n_results = min(n_results, store_count)
        where_filter = {"store_name": {"$eq": normalized_store}}
    else:
        n_results = min(n_results, total_docs)

    results = collection.query(
        query_texts=[query],
        n_results=n_results,
        where=where_filter,
        include=["documents", "metadatas", "distances"],
    )

    formatted = []
    if results.get("documents") and results["documents"][0]:
        for i, doc in enumerate(results["documents"][0]):
            distance = results["distances"][0][i] if results.get("distances") else 0.0
            formatted.append(
                {
                    "document": doc,
                    "metadata": results["metadatas"][0][i],
                    "relevance_score": round(1 - distance, 3),
                }
            )

    return formatted

def get_store_history(store_name: str) -> list[dict]:
    """Return all audits for a specific store, sorted newest first."""
    collection = get_audit_collection()
    if collection.count() == 0:
        return []

    normalized_store = normalize_store_name(store_name)
    results = collection.get(
        where={"store_name": {"$eq": normalized_store}},
        include=["documents", "metadatas"],
    )

    if not results["ids"]:
        return []

    history = [
        {
            "audit_id": doc_id,
            "document": results["documents"][i],
            "metadata": results["metadatas"][i],
        }
        for i, doc_id in enumerate(results["ids"])
    ]

    history.sort(
        key=lambda x: x["metadata"].get("audit_date", ""),
        reverse=True,
    )
    return history

def get_audit_by_id(audit_id: str) -> Optional[dict]:
    """Fetch a single audit record by its audit_id from ChromaDB."""
    collection = get_audit_collection()
    if collection.count() == 0:
        return None

    clean_id = audit_id.strip().upper()
    results = collection.get(ids=[clean_id], include=["documents", "metadatas"])
    if not results["ids"]:
        return None

    meta = results["metadatas"][0]
    analysis_json = meta.get("analysis_json")
    if not analysis_json:
        return None

    return {
        "audit_id": results["ids"][0],
        "metadata": meta,
        "analysis": ShelfAnalysis(**json.loads(analysis_json)),
    }

def get_latest_audit_analysis(store_name: str) -> Optional[ShelfAnalysis]:
    """Reconstruct the latest ShelfAnalysis for a store from stored audit history."""
    history = get_store_history(store_name)
    if not history:
        return None
    analysis_json = history[0]["metadata"].get("analysis_json")
    if not analysis_json:
        return None
    return ShelfAnalysis(**json.loads(analysis_json))

def build_rag_context(query: str, store_name: Optional[str] = None) -> str:
    """Retrieve relevant past audits and format them for LLM context."""
    relevant_audits = retrieve_relevant_audits(
        query=query,
        store_name=store_name,
        n_results=3,
    )

    if not relevant_audits:
        return "No historical audit data available for comparison."

    context = "=== HISTORICAL AUDIT DATA (Retrieved from Database) ===\n\n"
    for i, audit in enumerate(relevant_audits, 1):
        meta = audit["metadata"]
        context += (
            f"\n--- Past Audit {i} (Relevance: {audit['relevance_score']}) ---\n"
            f"Store: {meta.get('store_name', 'Unknown')}\n"
            f"Date: {meta.get('audit_date', 'Unknown')}\n"
            f"Score: {meta.get('compliance_score', 'N/A')}/100\n"
            f"Violations: {meta.get('violations_count', 0)} found\n"
            f"Brands: {meta.get('brands', 'N/A')}\n\n"
            f"Full Details:\n{audit['document']}\n"
        )

    context += "\n=== END OF HISTORICAL DATA ==="
    return context

def get_database_stats() -> dict:
    """Return quick statistics across all stored audits."""
    collection = get_audit_collection()
    total = collection.count()
    if total == 0:
        return {"total_audits": 0, "stores": [], "message": "No audits stored yet"}

    all_records = collection.get(include=["metadatas"])
    stores = sorted(
        {m.get("store_name", "Unknown") for m in all_records["metadatas"]}
    )
    scores = [m.get("compliance_score", 0) for m in all_records["metadatas"]]

    return {
        "total_audits": total,
        "stores": stores,
        "average_score": round(sum(scores) / len(scores), 1),
        "highest_score": max(scores),
        "lowest_score": min(scores),
    }
