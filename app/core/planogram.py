# app/core/planogram.py
import os

PLANOGRAM_PRESETS: dict[str, dict[str, str]] = {
    "general": {
        "id": "general",
        "name": "General Retail Planogram",
        "description": "Standard merchandising rules for brand blocking, facings, and shelf hygiene.",
        "rules": (
            "1. Eye Level & Golden Zone must feature primary high-demand SKUs with front-facing labels.\n"
            "2. Products must be grouped cleanly by brand and flavor without stray misplaced items.\n"
            "3. No empty out-of-stock gaps (>1 facing wide) in eye_level or golden_zone.\n"
            "4. Promotional/price tags must be upright, legible, and not obstructing product labels."
        ),
    },
    "cereal_aisle": {
        "id": "cereal_aisle",
        "name": "Cereal & Dry Goods",
        "description": "Boxed cereal planogram: upright facings, brand blocking, and zero OOS gaps.",
        "rules": (
            "1. Top Shelf & Eye Level boxes (Chex, Crispix, Wheaties) must stand upright with zero sideways or tilted boxes.\n"
            "2. National brands (Chex, Cheerios, Life) must form contiguous brand blocks without mixed store-brand intrusions.\n"
            "3. Golden Zone & Bottom Shelf must have zero wide out-of-stock gaps.\n"
            "4. Shelf price tags must align directly beneath each SKU block."
        ),
    },
    "packaged_juices": {
        "id": "packaged_juices",
        "name": "Packaged Juices",
        "description": "Carton juice compliance: flavor blocking, full front facings, and promo strip alignment.",
        "rules": (
            "1. Eye Level & Golden Zone must display juice cartons (Real, Appy, Tropicana, Maaza) grouped cleanly by brand and flavor.\n"
            "2. All cartons must be 100% front-faced to the shelf lip with zero empty gaps.\n"
            "3. Promotional and discount price strips must be upright, legible, and aligned with the corresponding tier.\n"
            "4. Secondary specialty drinks (e.g. coconut water) must stay cleanly separated at the shelf edge."
        ),
    },
    "spreads_condiments": {
        "id": "spreads_condiments",
        "name": "Spreads, Jams & Honey",
        "description": "Jarred spreads & peanut butter planogram: front-facing labels, category separation, and clean rows.",
        "rules": (
            "1. Top Shelf must hold jams, marmalades, and honey cleanly grouped without stray items.\n"
            "2. Eye Level & Golden Zone peanut butter jars (Skippy, Abbie's, Alpino) must be 100% front-faced with labels forward (no back-turned nutrition labels).\n"
            "3. Zero misplaced single jars from another brand or category inside a contiguous brand block.\n"
            "4. Bottom Shelf heavy jars and protein spreads must be aligned neatly to the shelf edge."
        ),
    },
    "custom": {
        "id": "custom",
        "name": "Custom Planogram Rules",
        "description": "Define store-specific brand placement, facing counts, and zone rules.",
        "rules": "",
    },
}

_DEMO_ASSETS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "demo_assets"
)

SAMPLE_SHELVES: dict[str, dict[str, str]] = {
    "cereal_aisle": {
        "id": "cereal_aisle",
        "title": "Cereal Aisle",
        "subtitle": "OOS gaps & tilted box check",
        "store_name": "metro cereal market",
        "planogram_preset": "cereal_aisle",
        "notes": "Sample cereal aisle audit with out-of-stock gaps",
        "image_path": os.path.join(_DEMO_ASSETS_DIR, "cereal_aisle_sample.jpg"),
    },
    "packaged_juices": {
        "id": "packaged_juices",
        "title": "Packaged Juices",
        "subtitle": "Compliant blocking & promo tags",
        "store_name": "city fresh mart",
        "planogram_preset": "packaged_juices",
        "notes": "Sample packaged juice shelf compliance audit",
        "image_path": os.path.join(_DEMO_ASSETS_DIR, "packaged_juices_sample.jpg"),
    },
    "spreads_aisle": {
        "id": "spreads_aisle",
        "title": "Spreads & Honey",
        "subtitle": "Label facing & brand blocking",
        "store_name": "urban pantry market",
        "planogram_preset": "spreads_condiments",
        "notes": "Sample peanut butter, jams & honey planogram audit",
        "image_path": os.path.join(_DEMO_ASSETS_DIR, "spreads_aisle_sample.jpg"),
    },
}


def resolve_planogram_rules(preset: str = "general", custom_rules: str = "") -> tuple[str, str]:
    """Return normalized (preset_id, effective_rules_text)."""
    preset_id = (preset or "general").strip().lower()
    cleaned_custom = (custom_rules or "").strip()

    if preset_id == "custom" or cleaned_custom:
        if preset_id in PLANOGRAM_PRESETS and preset_id != "custom" and cleaned_custom:
            base = PLANOGRAM_PRESETS[preset_id]["rules"]
            return preset_id, f"{base}\n\nAdditional Custom Rules:\n{cleaned_custom}"
        return "custom", cleaned_custom or PLANOGRAM_PRESETS["general"]["rules"]

    if preset_id not in PLANOGRAM_PRESETS:
        preset_id = "general"
    return preset_id, PLANOGRAM_PRESETS[preset_id]["rules"]
