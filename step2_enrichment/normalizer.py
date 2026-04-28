"""
step2_enrichment/normalizer.py
================================
Maps raw Datafiniti product records into the pipeline's schema vocabulary.
Also determines enrichment status: "success" | "partial" | "missing".
"""

import logging

logger = logging.getLogger(__name__)

# Fields we consider "core" — if 60%+ are filled → success, else → partial
CORE_FIELDS = ["name", "brand", "category", "model_number", "current_market_value"]


def _first(lst: list, default: str = "") -> str:
    """Return first non-empty item from a list, or default."""
    for item in lst:
        if item:
            return str(item).strip()
    return default


def normalize_datafiniti(record: dict) -> dict:
    """
    Extract schema-relevant fields from a single Datafiniti product record.

    Datafiniti record keys used:
      name, brand, manufacturer, categories, keys,
      weight, manufacturerNumber, prices, descriptions, features
    """
    categories = record.get("categories", []) or []
    prices     = record.get("prices", []) or []

    # Best price: prefer amountMax, fall back to amountMin
    price_str = ""
    if prices:
        p = prices[0]
        amount = p.get("amountMax") or p.get("amountMin")
        if amount:
            currency = p.get("currency", "USD")
            price_str = f"{currency} {amount}"

    return {
        "name":                  record.get("name", "").strip(),
        "brand":                 record.get("brand", "").strip(),
        "manufacturer":          record.get("manufacturer", "").strip(),
        "category":              _first(categories),
        "sub_category":          categories[1] if len(categories) > 1 else "",
        "model_number":          record.get("manufacturerNumber", "").strip(),
        "weight":                record.get("weight", "").strip(),
        "current_market_value":  price_str,
        "description":           _first(record.get("descriptions", [])),
    }


def get_status(raw_response: dict) -> tuple[str, dict]:
    """
    Determine enrichment status and return normalized data.

    Returns:
        ("success", data)  — Datafiniti found enough info
        ("partial",  data) — Datafiniti found something but fields are sparse
        ("missing",  {})   — Datafiniti found nothing
    """
    num_found = raw_response.get("num_found", 0)
    records   = raw_response.get("records", [])

    if not num_found or not records:
        return "missing", {}

    data  = normalize_datafiniti(records[0])
    filled = sum(1 for f in CORE_FIELDS if data.get(f))

    if filled >= len(CORE_FIELDS) * 0.6:  # ≥ 60% core fields present
        status = "success"
    else:
        status = "partial"

    logger.debug(f"[Normalizer] status={status}, filled={filled}/{len(CORE_FIELDS)}")
    return status, data
