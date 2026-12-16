# app/core/demo_seed.py
import logging
import os

from app.core.config import GEMINI_API_KEY
from app.core.planogram import SAMPLE_SHELVES, resolve_planogram_rules
from app.core.rag import get_audit_collection, save_audit
from app.models.schemas import ShelfAnalysis

logger = logging.getLogger(__name__)


def ensure_demo_data_seeded() -> bool:
    """
    Populate realistic historical audits on first boot when ChromaDB is empty
    so live visitors immediately see multi-audit trends, zone stats, and RAG data.
    """
    api_key = GEMINI_API_KEY or os.getenv("GEMINI_API_KEY")
    if not api_key:
        return False

    try:
        collection = get_audit_collection()
        if collection.count() > 0:
            return False

        cereal_img = SAMPLE_SHELVES["cereal_aisle"]["image_path"]
        juices_img = SAMPLE_SHELVES["packaged_juices"]["image_path"]
        bev_img = SAMPLE_SHELVES["beverages_aisle"]["image_path"]

        _, cereal_rules = resolve_planogram_rules("cereal_aisle")
        _, juices_rules = resolve_planogram_rules("packaged_juices")
        _, bev_rules = resolve_planogram_rules("carbonated_beverages")

        seeded_records = [
            {
                "audit_id": "DEMO1001",
                "store_name": "metro cereal market",
                "audit_date": "2026-12-03 10:15",
                "image_path": cereal_img,
                "notes": "Morning cereal aisle audit — OOS gaps in golden zone",
                "analysis": ShelfAnalysis(
                    compliance_score=64,
                    summary="Significant out-of-stock gaps in golden and bottom zones plus a sideways Chex box on the top tier.",
                    zones={
                        "top_shelf": {
                            "status": "fail",
                            "products_present": ["Chex", "Crispix", "Wheaties", "Great Value"],
                            "details": "A Cinnamon/Whole Grain Chex box is lying sideways on top of Honey Nut Chex.",
                        },
                        "eye_level": {
                            "status": "pass",
                            "products_present": ["Rice Chex", "Cheerios", "Great Value Rice Squares"],
                            "details": "Good front-facing alignment, though store-brand Rice Squares sit between Chex facings.",
                        },
                        "golden_zone": {
                            "status": "fail",
                            "products_present": ["Corn Chex", "Great Value Corn Squares", "Multi-Grain Cheerios"],
                            "details": "Wide empty out-of-stock void on the right side of the golden zone.",
                        },
                        "bottom_shelf": {
                            "status": "fail",
                            "products_present": ["Life", "Rice Krispies", "Cheerios"],
                            "details": "Empty shelf gap between Life and Family Size Cheerios.",
                        },
                    },
                    rule_checks=[
                        {
                            "rule": "Top shelf & eye level upright facings",
                            "status": "fail",
                            "evidence": "Sideways Chex box stacked horizontally above Honey Nut Chex.",
                        },
                        {
                            "rule": "Contiguous national brand blocking",
                            "status": "warning",
                            "evidence": "Great Value squares placed inside Chex brand blocks.",
                        },
                        {
                            "rule": "Zero wide out-of-stock gaps",
                            "status": "fail",
                            "evidence": "Large empty gaps in golden zone right and bottom shelf center.",
                        },
                        {
                            "rule": "Aligned shelf price tags",
                            "status": "pass",
                            "evidence": "Unit price tags visible along shelf rails.",
                        },
                    ],
                    annotations=[
                        {
                            "label": "Sideways Chex Box",
                            "category": "violation",
                            "zone": "top_shelf",
                            "box_2d": [55, 285, 115, 410],
                        },
                        {
                            "label": "Golden Zone OOS Gap",
                            "category": "gap",
                            "zone": "golden_zone",
                            "box_2d": [560, 655, 730, 935],
                        },
                        {
                            "label": "Bottom Shelf Gap",
                            "category": "gap",
                            "zone": "bottom_shelf",
                            "box_2d": [795, 505, 965, 675],
                        },
                        {
                            "label": "Cheerios Eye-Level Block",
                            "category": "compliant",
                            "zone": "eye_level",
                            "box_2d": [325, 460, 525, 895],
                        },
                    ],
                    violations=[
                        "Sideways/tilted Chex box on top shelf",
                        "Wide out-of-stock gap in golden zone right section",
                        "Empty facing gap on bottom shelf between Life and Cheerios",
                    ],
                    positive_observations=[
                        "Cheerios Oat Crunch and Maple Cheerios cleanly front-faced",
                        "Price strips legible across all four tiers",
                    ],
                    recommendations=[
                        "Restock golden zone Cheerios facings to eliminate empty void",
                        "Remove or upright the sideways Chex box on top shelf",
                        "Consolidate Great Value squares into a dedicated store-brand block",
                    ],
                    brands_detected=["Chex", "Cheerios", "Crispix", "Wheaties", "Life", "Rice Krispies", "Great Value"],
                    planogram_preset="cereal_aisle",
                    planogram_rules=cereal_rules,
                ),
            },
            {
                "audit_id": "DEMO2001",
                "store_name": "city fresh mart",
                "audit_date": "2026-12-06 11:20",
                "image_path": juices_img,
                "notes": "Baseline packaged juices check",
                "analysis": ShelfAnalysis(
                    compliance_score=88,
                    summary="Strong front-facing juice display with clear promo pricing; minor alignment needed on secondary top tier.",
                    zones={
                        "top_shelf": {
                            "status": "pass",
                            "products_present": ["Real Guava", "Real Litchi", "Vietcoco"],
                            "details": "Neat vertical blocks with Vietcoco separated on far left.",
                        },
                        "eye_level": {
                            "status": "pass",
                            "products_present": ["Appy", "Maaza"],
                            "details": "Solid dark Appy block with Maaza grouped on left edge.",
                        },
                        "golden_zone": {
                            "status": "pass",
                            "products_present": ["Real Apple", "Tropicana Mango"],
                            "details": "Crisp full front-row facings with yellow ₹67 promo strip.",
                        },
                        "bottom_shelf": {
                            "status": "warning" if False else "pass",
                            "products_present": ["Real Apple", "Real Pomegranate", "Tropicana"],
                            "details": "Well-stocked lower tier aligned to shelf rail.",
                        },
                    },
                    rule_checks=[
                        {
                            "rule": "Clean brand & flavor grouping",
                            "status": "pass",
                            "evidence": "Real, Appy, Maaza, and Tropicana grouped in distinct blocks.",
                        },
                        {
                            "rule": "100% front-faced cartons with zero gaps",
                            "status": "pass",
                            "evidence": "All visible tiers stocked to the front edge.",
                        },
                        {
                            "rule": "Upright promotional price strips",
                            "status": "pass",
                            "evidence": "Yellow discount strips clearly legible on all rails.",
                        },
                    ],
                    annotations=[
                        {
                            "label": "Appy Eye-Level Block",
                            "category": "compliant",
                            "zone": "eye_level",
                            "box_2d": [365, 195, 510, 995],
                        },
                        {
                            "label": "Golden Zone Promo Strip",
                            "category": "zone",
                            "zone": "golden_zone",
                            "box_2d": [775, 435, 810, 995],
                        },
                    ],
                    violations=[],
                    positive_observations=[
                        "100% front-facing alignment across Real and Appy blocks",
                        "High-contrast yellow promotional pricing strips",
                    ],
                    recommendations=[
                        "Maintain hourly pull-forward on top-tier Real Litchi cartons",
                        "Keep Vietcoco separated on far-left edge",
                        "Monitor Appy stock depth during evening rush",
                    ],
                    brands_detected=["Real", "Appy", "Tropicana", "Maaza", "Vietcoco"],
                    planogram_preset="packaged_juices",
                    planogram_rules=juices_rules,
                ),
            },
            {
                "audit_id": "DEMO3001",
                "store_name": "apex hypermarket",
                "audit_date": "2026-12-09 16:40",
                "image_path": bev_img,
                "notes": "Beverages aisle weekend inspection",
                "analysis": ShelfAnalysis(
                    compliance_score=76,
                    summary="Strong brand color blocking, penalized by back-row depth gaps and tilted bottles on middle tier.",
                    zones={
                        "top_shelf": {
                            "status": "pass",
                            "products_present": ["Canada Dry", "A&W", "Sunkist"],
                            "details": "2L bottles aligned behind shelf retainers with clear price tags.",
                        },
                        "eye_level": {
                            "status": "pass",
                            "products_present": ["Canada Dry", "RC Cola", "Squirt", "Crush"],
                            "details": "Distinct brand blocks; minor gap on top-right stacked bottles.",
                        },
                        "golden_zone": {
                            "status": "fail",
                            "products_present": ["Sunkist", "Crush", "Mountain Dew", "Evian"],
                            "details": "Large empty back-row voids behind Evian/Aquafina and scattered loose bottles.",
                        },
                        "bottom_shelf": {
                            "status": "pass",
                            "products_present": ["Canada Dry", "A&W", "Squirt"],
                            "details": "12-pack cartons neatly stacked.",
                        },
                    },
                    rule_checks=[
                        {
                            "rule": "Top & eye-level 2L brand grouping",
                            "status": "pass",
                            "evidence": "Canada Dry, A&W, RC, Squirt, and Sunkist cleanly grouped.",
                        },
                        {
                            "rule": "Golden zone full front rows",
                            "status": "fail",
                            "evidence": "Visible gaps and tilted bottles behind front multipack rows.",
                        },
                        {
                            "rule": "Bottom shelf multipack stacking",
                            "status": "pass",
                            "evidence": "12-packs squared along bottom shelf.",
                        },
                    ],
                    annotations=[
                        {
                            "label": "Eye-Level 2L Brand Blocks",
                            "category": "compliant",
                            "zone": "eye_level",
                            "box_2d": [265, 25, 455, 955],
                        },
                        {
                            "label": "Golden Zone Back-Row Gap",
                            "category": "gap",
                            "zone": "golden_zone",
                            "box_2d": [495, 290, 585, 620],
                        },
                        {
                            "label": "Tilted Loose Bottle",
                            "category": "violation",
                            "zone": "golden_zone",
                            "box_2d": [565, 665, 685, 725],
                        },
                    ],
                    violations=[
                        "Empty back-shelf voids in golden zone behind water packs",
                        "Unaligned / scattered orange bottles in middle-right section",
                    ],
                    positive_observations=[
                        "Crisp bottom-shelf 12-pack case alignment",
                        "Clear rollback pricing tags across all four rails",
                    ],
                    recommendations=[
                        "Restock golden zone Evian/Aquafina and pull multipacks forward",
                        "Re-align scattered Crush & Sunkist 500ml bottles",
                        "Add shelf dividers between Squirt and Mountain Dew blocks",
                    ],
                    brands_detected=["Canada Dry", "A&W", "Sunkist", "RC Cola", "Squirt", "Crush", "Mountain Dew", "Evian", "Aquafina"],
                    planogram_preset="carbonated_beverages",
                    planogram_rules=bev_rules,
                ),
            },
        ]

        for item in seeded_records:
            save_audit(
                analysis=item["analysis"],
                store_name=item["store_name"],
                image_path=item["image_path"],
                notes=item["notes"],
                audit_id=item["audit_id"],
                audit_date=item["audit_date"],
            )

        logger.info("Seeded %d demo audits into ChromaDB.", len(seeded_records))
        return True
    except Exception as exc:
        logger.warning("Skipping demo seed: %s", exc)
        return False
