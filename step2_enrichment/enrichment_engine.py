import logging
import time
from . import datafiniti_client, gemini_client, normalizer

logger = logging.getLogger(__name__)


def enrich_upc(record: dict, config: dict) -> dict:
    """
    Full enrichment pipeline for a single UPC with metadata context.
    """
    upc        = record["upc"]
    # Extract brand and model if available
    brand      = record.get("Brand Name", "")
    model_num  = record.get("Model Number", "")
    metadata   = {"brand": brand, "model_number": model_num}

    df_key     = config["datafiniti_api_key"]
    gemini_key = config["gemini_api_key"]
    
    start_total = time.perf_counter()

    # ── Step 1: Datafiniti lookup ──────────────────────────────────────────
    if config.get("skip_datafiniti"):
        logger.info(f"[{upc}] Skipping Datafiniti as requested.")
        df_status, df_data = "missing", {}
    else:
        logger.info(f"[{upc}] Querying Datafiniti...")
        df_start = time.perf_counter()
        try:
            raw_response = datafiniti_client.search_upc(upc, df_key)
            df_status, df_data = normalizer.get_status(raw_response)
            df_duration = time.perf_counter() - df_start
            logger.info(f"[{upc}] Datafiniti finished in {df_duration:.2f}s (status={df_status})")
        except Exception as e:
            logger.warning(f"[{upc}] Datafiniti query failed after {time.perf_counter() - df_start:.2f}s: {e}")
            df_status, df_data = "failed", {}

    # ── Step 2: Gemini enrichment / fallback ──────────────────────────────
    logger.info(f"[{upc}] Calling Gemini (input_status={df_status})...")
    gemini_start = time.perf_counter()
    try:
        product_master = gemini_client.enrich(
            upc=upc,
            metadata=metadata, # Pass extra context here
            datafiniti_data=df_data,
            status=df_status,
            api_key=gemini_key
        )
        gemini_duration = time.perf_counter() - gemini_start
        
        # Determine final pipeline status
        final_status = "enriched" if df_status == "success" else "fallback"
        
        total_duration = time.perf_counter() - start_total
        logger.info(f"[{upc}] Gemini finished in {gemini_duration:.2f}s. Total time: {total_duration:.2f}s")
        
        return {
            "upc": upc,
            "product": product_master.get("ProductMaster", {}).get("products", [{}])[0],
            "status": final_status,
            "processing_time_sec": round(total_duration, 2)
        }

    except Exception as e:
        total_duration = time.perf_counter() - start_total
        logger.error(f"[{upc}] Gemini failed after {time.perf_counter() - gemini_start:.2f}s. Total: {total_duration:.2f}s. Error: {e}")
        return {
            "upc": upc,
            "product": {},
            "status": "missing_final",
            "processing_time_sec": round(total_duration, 2)
        }
