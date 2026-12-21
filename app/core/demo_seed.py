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
        spreads_img = SAMPLE_SHELVES["spreads_aisle"]["image_path"]

        _, cereal_rules = resolve_planogram_rules("cereal_aisle")
        _, juices_rules = resolve_planogram_rules("packaged_juices")
        _, spreads_rules = resolve_planogram_rules("spreads_condiments")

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
                "store_name": "urban pantry market",
                "audit_date": "2026-12-09 16:40",
                "image_path": spreads_img,
                "notes": "Spreads, jams & peanut butter aisle audit",
                "analysis": ShelfAnalysis(
                    compliance_score=78,
                    summary="Strong brand grouping across golden and bottom zones, penalized by a back-turned Skippy jar and stray placements on eye level.",
                    zones={
                        "top_shelf": {
                            "status": "pass",
                            "products_present": ["Mackays", "Stute", "Haribol Honey"],
                            "details": "Jams, marmalades, and honey cartons neatly lined along top tier.",
                        },
                        "eye_level": {
                            "status": "fail",
                            "products_present": ["Skippy", "Mackays", "Posh Pop", "Demerara Sugar"],
                            "details": "One Skippy jar is turned backward showing Nutrition Facts; stray Mackays jar sits on far left.",
                        },
                        "golden_zone": {
                            "status": "pass",
                            "products_present": ["Abbie's", "Alpino", "Walden Farms", "Two Brothers"],
                            "details": "Crisp color-blocked peanut butter rows cleanly front-faced.",
                        },
                        "bottom_shelf": {
                            "status": "pass",
                            "products_present": ["Beanut", "Ovomaltine"],
                            "details": "Large peanut butter tubs and spreads squared cleanly to shelf edge.",
                        },
                    },
                    rule_checks=[
                        {
                            "rule": "Top shelf jams & honey grouping",
                            "status": "pass",
                            "evidence": "Mackays, Stute, and honey packs grouped cleanly on top shelf.",
                        },
                        {
                            "rule": "100% front-facing peanut butter labels",
                            "status": "fail",
                            "evidence": "Skippy jar at eye level is turned backward showing Nutrition Facts.",
                        },
                        {
                            "rule": "Zero misplaced items inside brand blocks",
                            "status": "warning",
                            "evidence": "Single Mackays jam jar placed on eye-level left next to Skippy; mismatched jar inside Posh Pop row.",
                        },
                        {
                            "rule": "Bottom shelf heavy tub alignment",
                            "status": "pass",
                            "evidence": "Beanut tubs and Ovomaltine jars aligned along bottom rail.",
                        },
                    ],
                    annotations=[
                        {
                            "label": "Back-Turned Skippy Jar",
                            "category": "violation",
                            "zone": "eye_level",
                            "box_2d": [330, 238, 465, 290],
                        },
                        {
                            "label": "Stray Jam on PB Tier",
                            "category": "violation",
                            "zone": "eye_level",
                            "box_2d": [330, 12, 465, 58],
                        },
                        {
                            "label": "Golden Zone PB Block",
                            "category": "compliant",
                            "zone": "golden_zone",
                            "box_2d": [570, 138, 725, 812],
                        },
                        {
                            "label": "Bottom Tub Alignment",
                            "category": "compliant",
                            "zone": "bottom_shelf",
                            "box_2d": [780, 145, 945, 795],
                        },
                    ],
                    violations=[
                        "Back-turned Skippy jar on eye level showing Nutrition Facts instead of front label",
                        "Stray Mackays jam jar misplaced on eye-level peanut butter tier",
                    ],
                    positive_observations=[
                        "Vibrant color-blocked Abbie's and Alpino jars in golden zone",
                        "Clean bottom-shelf alignment of Beanut tubs",
                    ],
                    recommendations=[
                        "Rotate the back-turned Skippy jar so the front label faces the aisle",
                        "Move the stray Mackays jam jar back to the top shelf",
                        "Verify Posh Pop row on eye level for consistent SKU blocking",
                    ],
                    brands_detected=["Skippy", "Abbie's", "Alpino", "Beanut", "Mackays", "Stute", "Ovomaltine", "Walden Farms"],
                    planogram_preset="spreads_condiments",
                    planogram_rules=spreads_rules,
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
