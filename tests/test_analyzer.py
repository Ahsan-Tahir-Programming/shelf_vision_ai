import io
import json
from types import SimpleNamespace
import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
from chromadb.config import Settings
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage
from PIL import Image
import pytest

from app.agents.tools import (
    calculate_compliance_trend,
    generate_audit_summary,
    get_all_stores_stats,
    get_worst_performing_zones,
    search_past_audits,
)
from app.api import routes
from app.core import analyzer, demo_seed, planogram, rag
from app.models.schemas import ShelfAnalysis, ShelfAnnotation
from server import app

class _DummyEmbeddingFunction(EmbeddingFunction):
    """Deterministic local embedding function for isolated ChromaDB tests."""

    def __init__(self):
        pass

    @staticmethod
    def name() -> str:
        return "dummy-embedding"

    def get_config(self) -> dict:
        return {}

    @staticmethod
    def build_from_config(config: dict) -> "_DummyEmbeddingFunction":
        return _DummyEmbeddingFunction()

    def __call__(self, input: Documents) -> Embeddings:
        vectors = []
        for text in input:
            lower = text.lower()
            vectors.append(
                [
                    float(lower.count("pepsi") + 1),
                    float(lower.count("coca") + 1),
                    float(lower.count("violation") + 1),
                    float(len(lower) % 17 + 1),
                ]
            )
        return vectors

def _sample_analysis_dict(score: int = 84) -> dict:
    return {
        "compliance_score": score,
        "summary": "Overall good shelf organization with minor spacing gaps.",
        "zones": {
            "eye_level": {
                "status": "pass",
                "products_present": ["Pepsi", "7Up"],
                "details": "Well stocked and front-faced.",
            },
            "golden_zone": {
                "status": "fail",
                "products_present": ["Coca-Cola"],
                "details": "Two empty facings on the right side.",
            },
            "top_shelf": {
                "status": "pass",
                "products_present": ["Nestle Water"],
                "details": "Properly aligned.",
            },
            "bottom_shelf": {
                "status": "pass",
                "products_present": ["Aquafina"],
                "details": "Bulk packs cleanly stacked.",
            },
        },
        "rule_checks": [
            {
                "rule": "Eye-level brand blocking",
                "status": "pass",
                "evidence": "Pepsi and 7Up grouped cleanly on eye level.",
            },
            {
                "rule": "Zero empty facing gaps",
                "status": "fail",
                "evidence": "Two empty facings in golden zone.",
            },
        ],
        "annotations": [
            {
                "label": "Pepsi Eye-Level Block",
                "category": "compliant",
                "zone": "eye_level",
                "box_2d": [210, 120, 420, 580],
            },
            {
                "label": "Golden Zone Gap",
                "category": "gap",
                "zone": "golden_zone",
                "box_2d": [460, 620, 610, 740],
            },
        ],
        "violations": ["Empty facing gap in golden zone"],
        "positive_observations": ["Clean labels facing forward on eye level"],
        "recommendations": [
            "Restock golden zone gaps",
            "Add 2 more Pepsi facings",
            "Keep price tags aligned",
        ],
        "brands_detected": ["Pepsi", "7Up", "Coca-Cola", "Nestle Water", "Aquafina"],
    }

@pytest.fixture()
def isolated_storage(tmp_path, monkeypatch):
    """Isolate ChromaDB, images dir, and active_sessions per test."""
    db_dir = tmp_path / "chromadb"
    images_dir = tmp_path / "images"
    db_dir.mkdir()
    images_dir.mkdir()

    client = chromadb.PersistentClient(
        path=str(db_dir),
        settings=Settings(anonymized_telemetry=False),
    )
    collection = client.get_or_create_collection(
        name="shelf_audits_test",
        embedding_function=_DummyEmbeddingFunction(),
    )

    monkeypatch.setattr(rag, "_chroma_client", client)
    monkeypatch.setattr(rag, "_audit_collection", collection)
    monkeypatch.setattr(rag, "get_audit_collection", lambda: collection)
    monkeypatch.setattr(routes, "IMAGES_DIR", str(images_dir))
    routes.active_sessions.clear()

    yield {"collection": collection, "images_dir": images_dir}
    routes.active_sessions.clear()

def test_prepare_image_bytes_jpeg_and_rgba_png(tmp_path):
    jpg_path = tmp_path / "shelf.jpg"
    Image.new("RGB", (200, 100), color="red").save(jpg_path, format="JPEG")
    jpg_bytes, jpg_mime = analyzer._prepare_image_bytes(str(jpg_path))
    assert jpg_mime == "image/jpeg"
    assert len(jpg_bytes) > 0

    png_path = tmp_path / "shelf_rgba.png"
    Image.new("RGBA", (200, 100), color=(0, 255, 0, 128)).save(png_path, format="PNG")
    png_bytes, png_mime = analyzer._prepare_image_bytes(str(png_path))
    assert png_mime == "image/png"
    assert len(png_bytes) > 0

def test_planogram_resolution_and_annotation_clamping():
    preset_id, rules = planogram.resolve_planogram_rules("cereal_aisle", "")
    assert preset_id == "cereal_aisle"
    assert "Chex" in rules

    custom_id, custom_rules = planogram.resolve_planogram_rules(
        "custom", "Require 4 facings of Pepsi"
    )
    assert custom_id == "custom"
    assert "4 facings of Pepsi" in custom_rules

    ann = ShelfAnnotation(
        label="Gap",
        category="GAP",
        zone="golden_zone",
        box_2d=[900, 1200, -10, 50],
    )
    assert ann.category == "gap"
    assert ann.box_2d == [0, 50, 900, 1000]

def test_analyze_shelf_image_structured_parsed(tmp_path, monkeypatch):
    img_path = tmp_path / "test.png"
    Image.new("RGBA", (120, 120), color=(10, 20, 30, 255)).save(img_path, format="PNG")

    payload = _sample_analysis_dict(91)
    parsed_schema = analyzer._GeminiShelfAnalysis(**payload)

    fake_client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=lambda **kwargs: SimpleNamespace(
                parsed=parsed_schema,
                text=None,
            )
        )
    )
    monkeypatch.setattr(analyzer, "get_genai_client", lambda: fake_client)

    result = analyzer.analyze_shelf_image(
        str(img_path),
        planogram_preset="cereal_aisle",
    )
    assert isinstance(result, ShelfAnalysis)
    assert result.compliance_score == 91
    assert result.planogram_preset == "cereal_aisle"
    assert len(result.rule_checks) == 2
    assert len(result.annotations) == 2
    assert result.zones["golden_zone"].status == "fail"
    assert "Pepsi" in result.brands_detected

def test_analyze_shelf_image_fallback_json_and_clamping(tmp_path, monkeypatch):
    img_path = tmp_path / "test.jpg"
    Image.new("RGB", (120, 120), color="blue").save(img_path, format="JPEG")

    raw_payload = _sample_analysis_dict(125)
    raw_payload["zones"]["eye_level"]["status"] = "PASS"
    fenced_json = f"```json\n{json.dumps(raw_payload)}\n```"

    fake_client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=lambda **kwargs: SimpleNamespace(
                parsed=None,
                text=fenced_json,
            )
        )
    )
    monkeypatch.setattr(analyzer, "get_genai_client", lambda: fake_client)

    result = analyzer.analyze_shelf_image(str(img_path))
    assert result.compliance_score == 100
    assert result.zones["eye_level"].status == "pass"

def test_rag_and_tools_case_insensitive_and_semantic_search(isolated_storage):
    a1 = ShelfAnalysis(**_sample_analysis_dict(72))
    a2 = ShelfAnalysis(**_sample_analysis_dict(88))

    rag.save_audit(a1, store_name="Store Lahore ", image_path="img1.jpg", notes="Morning")
    rag.save_audit(a2, store_name="STORE LAHORE", image_path="img2.jpg", notes="Evening")

    history = rag.get_store_history("  store lahore")
    assert len(history) == 2

    hits = rag.retrieve_relevant_audits("Pepsi golden zone", store_name="Store Lahore", n_results=5)
    assert len(hits) == 2

    stats = rag.get_database_stats()
    assert stats["total_audits"] == 2
    assert stats["stores"] == ["store lahore"]
    assert stats["average_score"] == 80.0

    trend_out = calculate_compliance_trend.invoke({"store_name": "Store Lahore"})
    assert "Total Audits Analyzed: 2" in trend_out

    zones_out = get_worst_performing_zones.invoke({"store_name": "STORE LAHORE"})
    assert "GOLDEN ZONE" in zones_out
    assert "Failed: 2/2" in zones_out

    summary_out = generate_audit_summary.invoke({"store_name": "store lahore"})
    assert "Total Audits Conducted: 2" in summary_out

    all_stats_out = get_all_stores_stats.invoke({})
    assert "Total Audits Stored : 2" in all_stats_out

    rag_out = search_past_audits.invoke(
        {"query": "golden zone gap", "store_name": "Store Lahore"}
    )
    assert "HISTORICAL AUDIT DATA" in rag_out


def test_demo_seed_populates_initial_history(isolated_storage, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    seeded = demo_seed.ensure_demo_data_seeded()
    assert seeded is True
    stats = rag.get_database_stats()
    assert stats["total_audits"] == 3
    assert "metro cereal market" in stats["stores"]

    # Calling a second time should no-op
    assert demo_seed.ensure_demo_data_seeded() is False


def test_api_full_flow_samples_planograms_overlays_and_chat(isolated_storage, monkeypatch):
    analysis = ShelfAnalysis(**_sample_analysis_dict(86))
    monkeypatch.setattr(routes, "analyze_shelf_image", lambda *args, **kwargs: analysis)

    seen_histories: list[list[str]] = []

    class _FakeAgent:
        def invoke(self, payload):
            msgs = payload["messages"]
            seen_histories.append([m.content for m in msgs if isinstance(m, (HumanMessage, AIMessage))])
            last_user = msgs[-1].content
            fake_tool_ai = AIMessage(
                content="",
                tool_calls=[{"name": "search_past_audits", "args": {"query": last_user}, "id": "t1"}],
            )
            final_ai = AIMessage(content=f"Reply to: {last_user} (history_len={len(msgs)})")
            return {"messages": [*msgs, fake_tool_ai, final_ai]}

    monkeypatch.setattr(routes, "create_shelf_agent", lambda analysis, store_name: _FakeAgent())

    client = TestClient(app)

    assert client.get("/api/health").status_code == 200
    assert len(client.get("/api/planograms").json()["presets"]) == 5

    samples_res = client.get("/api/samples")
    assert samples_res.status_code == 200
    assert len(samples_res.json()["samples"]) == 3
    assert client.get("/api/samples/cereal_aisle/image").status_code == 200
    assert client.get("/api/samples/packaged_juices/image").status_code == 200
    assert client.get("/api/samples/beverages_aisle/image").status_code == 200

    # 1-Click Sample Demo analysis
    sample_run = client.post("/api/demo/analyze/cereal_aisle", json={})
    assert sample_run.status_code == 200
    sample_body = sample_run.json()
    assert len(sample_body["annotations"]) == 2
    assert sample_body["image_url"] == f"/api/audits/{sample_body['audit_id']}/image"
    assert client.get(sample_body["image_url"]).status_code == 200

    # Inspect stored audit detail
    detail_res = client.get(f"/api/audits/{sample_body['audit_id']}")
    assert detail_res.status_code == 200
    assert detail_res.json()["audit_id"] == sample_body["audit_id"]

    # Reject non-image upload
    bad_res = client.post(
        "/api/analyze",
        data={"store_name": "Lahore Main"},
        files={"image": ("notes.txt", b"not an image", "text/plain")},
    )
    assert bad_res.status_code == 400

    # Valid PNG upload with custom planogram preset
    buf = io.BytesIO()
    Image.new("RGBA", (100, 100), color=(255, 0, 0, 200)).save(buf, format="PNG")
    buf.seek(0)

    analyze_res = client.post(
        "/api/analyze",
        data={
            "store_name": "Lahore Main",
            "notes": "First check",
            "planogram_preset": "custom",
            "planogram_rules": "Must have 3 Pepsi facings",
        },
        files={"image": ("shelf.png", buf, "image/png")},
    )
    assert analyze_res.status_code == 200
    body = analyze_res.json()
    assert body["store_name"] == "lahore main"
    assert body["compliance_score"] == 86
    assert body["positive_observations"] == ["Clean labels facing forward on eye level"]
    assert client.get(body["image_url"]).status_code == 200

    # Turn 1 & Turn 2 chat memory verification
    chat1 = client.post(
        "/api/chat",
        data={"store_name": "Lahore Main", "message": "Which zone failed?"},
    )
    assert chat1.status_code == 200
    assert chat1.json()["tools_used"] == ["search_past_audits"]
    assert seen_histories[-1] == ["Which zone failed?"]

    chat2 = client.post(
        "/api/chat",
        data={"store_name": "LAHORE MAIN", "message": "What did I just ask?"},
    )
    assert chat2.status_code == 200
    assert len(seen_histories[-1]) == 3

    # Simulate server restart recovery
    routes.active_sessions.clear()
    chat3 = client.post(
        "/api/chat",
        data={"store_name": "lahore main", "message": "Recover my session"},
    )
    assert chat3.status_code == 200
    assert "Recover my session" in chat3.json()["response"]

    assert client.post(
        "/api/chat",
        data={"store_name": "unknown store", "message": "Hello"},
    ).status_code == 404
