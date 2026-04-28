"""
step2_enrichment/gemini_client.py
===================================
Gemini AI client — enriches product data using the structured schema prompt.
Handles JSON extraction, markdown stripping, and retries.
"""

from pathlib import Path
from functools import lru_cache
import re
import json
import time
import logging
import google.generativeai as genai
from typing import Optional

logger = logging.getLogger(__name__)

MAX_RETRIES    = 3
RETRY_BACKOFF  = 3.0  # seconds
GEMINI_MODEL   = "gemini-3-flash-preview"

# ---------------------------------------------------------------------------
# Dynamic Schema Loader
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _load_master_schema() -> str:
    """Load the master schema from the input folder."""
    # Resolve path relative to project root
    schema_path = Path(__file__).resolve().parent.parent / "input" / "product_schema.json"
    try:
        data = json.loads(schema_path.read_text(encoding="utf-8"))
        return json.dumps(data, indent=2)
    except Exception as e:
        logger.error(f"Failed to load master schema from {schema_path}: {e}")
        # Fallback to a minimal schema to prevent crash
        return '{"ProductMaster": {"products": [{"metadata": {"name": "unknown"}}]}}'


def _build_system_prompt() -> str:
    schema_json = _load_master_schema()
    base_prompt = f"""You are an expert product intelligence system and data pipeline engineer.

We are building a UPC-based product enrichment pipeline.

IMPORTANT RULES:
* Return ONLY a single valid JSON object.
* Do NOT include any text, explanation, markdown, or formatting.
* Do NOT overwrite valid existing data.
* Only enrich missing fields when partial data is provided.
* Follow the schema strictly.

ENRICHMENT MODES:

1. ENRICHMENT MODE (status = "success")
   - Datafiniti returned partial data
   - Extract available fields
   - Identify missing fields
   - Use your knowledge ONLY to fill missing fields
   - DO NOT overwrite existing values

2. FULL FALLBACK MODE (status = "missing" or "failed")
   - No product data available
   - Generate full product data using web knowledge, product category inference, and reasonable estimation

CORE INSTRUCTIONS:
* Use UPC as primary identifier
* Prefer factual data available
* If multiple values exist, choose consistent and realistic ones
* Avoid unrealistic or conflicting data

DATA RULES:
* Boolean fields -> true/false only
* Numeric fields -> realistic positive values
* Strings -> use "unknown" if data unavailable
* Scores -> must be between 0 and 1
* Units -> kg, years, etc.

SPECIAL LOGIC:
* For laptops, mobiles, computers:
  contains_user_data = true
  mandatory_data_wipe_needed = true

* Market value consistency:
  refurbished_market_value >= current_market_value >= total_recycling_value

OUTPUT FORMAT (STRICT) — Return ONLY this structure:

{schema_json}"""

    kpi_instr = """
    CRITICAL INSTRUCTIONS:
    - You MUST provide a 'weight' field for EVERY component in 'materials_composition'.
    - You MUST provide numeric 'emission_factors' (virgin, recycling, refurbish) for EVERY material. 
    - You MUST provide specific 'hazardous_materials' and 'required_certifications' as arrays.
    - ESTIMATION RULE: If exact data is unknown, use your expert knowledge to provide a realistic industry-standard estimate. A 'None' or '0' value for weight or emission factors is UNACCEPTABLE.
    """
    
    return f"{base_prompt}\n{kpi_instr}"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _strip_markdown(text: str) -> str:
    """Remove ```json ... ``` fences Gemini sometimes wraps around JSON."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _build_user_message(upc: str, metadata: dict, datafiniti_data: dict, status: str) -> str:
    """Construct the user-turn message with all available context."""
    input_block = json.dumps(
        {
            "upc": upc, 
            "known_metadata": metadata, # Brand/Model from CSV
            "datafiniti_data": datafiniti_data, 
            "status": status
        },
        indent=2,
    )
    return f"INPUT:\n{input_block}"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def enrich(
    upc: str,
    metadata: dict,
    datafiniti_data: dict,
    status: str,
    api_key: str,
) -> dict:
    """
    Call Gemini to enrich/generate product data for a given UPC.

    Args:
        upc             : The product UPC.
        datafiniti_data : Normalized Datafiniti fields (empty dict if missing).
        status          : "success" | "partial" | "missing" | "failed"
        api_key         : Gemini API key.

    Returns:
        Parsed dict matching the ProductMaster schema.

    Raises:
        RuntimeError on unrecoverable Gemini failure.
    """
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(
        model_name=GEMINI_MODEL,
        system_instruction=_build_system_prompt(),
    )

    user_message = _build_user_message(upc, metadata, datafiniti_data, status)

    last_error: Optional[Exception] = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = model.generate_content(user_message)
            raw_text = _strip_markdown(response.text)
            result   = json.loads(raw_text)
            logger.debug(f"[Gemini] UPC={upc} enriched successfully (attempt {attempt})")
            return result

        except json.JSONDecodeError as exc:
            logger.warning(f"[Gemini] Invalid JSON for UPC {upc} (attempt {attempt}): {exc}")
            last_error = exc
        except Exception as exc:
            logger.warning(f"[Gemini] API error for UPC {upc} (attempt {attempt}): {exc}")
            last_error = exc

        if attempt < MAX_RETRIES:
            time.sleep(RETRY_BACKOFF * attempt)

    raise RuntimeError(
        f"[Gemini] Failed to enrich UPC {upc} after {MAX_RETRIES} attempts. "
        f"Last error: {last_error}"
    )
