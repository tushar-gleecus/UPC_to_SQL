"""
run_step3_batch.py
=============
Orchestrator for Step 3 — SQL Generation for Batch API output.
Reads the downloaded gemini_batch_output.jsonl, extracts the LLM JSON,
maps to structured rows, and writes the final SQL inserts.
"""

import os
import json
import logging
from pathlib import Path
import time

from step3_sql.json_to_rows import transform_batch
from step3_sql.sql_generator import convert_to_sql

# ---------------------------------------------------------------------------
# Logging Configuration
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent
INPUT_FILE   = PROJECT_ROOT / "output" / "gemini_batch_output.jsonl"
OUTPUT_DIR   = PROJECT_ROOT / "output" / "sql"

def run_step3_batch():
    if not INPUT_FILE.exists():
        logger.error(f"Batch output file not found: {INPUT_FILE}")
        return

    # 1. Setup Output Directory
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for f in OUTPUT_DIR.glob("*.sql"):
        f.unlink()

    logger.info("=" * 55)
    logger.info("STARTING STEP 3 — BATCH SQL GENERATION")
    logger.info("=" * 55)

    start_time = time.perf_counter()
    batch_items = []
    failed_parses = 0

    # 2. Parse the JSONL file
    logger.info(f"Reading {INPUT_FILE.name}...")
    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip(): continue
            try:
                obj = json.loads(line)
                
                # Check for errors in response
                if "error" in obj:
                    logger.error(f"Error in API response: {obj['error']}")
                    continue
                    
                upc = obj.get("key", "").replace("upc_", "")
                
                # Navigate deeply nested Gemini Response structure
                candidates = obj.get("response", {}).get("candidates", [])
                if not candidates: continue
                
                parts = candidates[0].get("content", {}).get("parts", [])
                if not parts: continue
                
                text_response = parts[0].get("text", "")
                
                # Clean Markdown if present
                if text_response.startswith("```json"):
                    text_response = text_response.strip()[7:-3]
                elif text_response.startswith("```"):
                    text_response = text_response.strip()[3:-3]
                    
                parsed_json = json.loads(text_response)
                
                # Extract the core product object
                p_data = parsed_json.get("ProductMaster", {}).get("products", [{}])[0]
                
                batch_items.append({
                    "upc": upc,
                    "status": "success",
                    "product": p_data
                })
                
            except Exception as e:
                failed_parses += 1
                logger.error(f"Failed to parse line for {obj.get('key', 'unknown')}: {e}")

    logger.info(f"Successfully extracted {len(batch_items)} products ({failed_parses} failed).")

    # 3. Map to Rows & Generate SQL
    logger.info("Transforming to structured DB rows...")
    structured_rows = transform_batch({"batch_output": batch_items})
    
    logger.info("Generating SQL inserts...")
    batch_size_input = input("\n💾 Records per SQL file (0 to put EVERYTHING in one file) [default 0]: ").strip()
    sql_batch_size = int(batch_size_input) if batch_size_input else 0
    
    sql_results = convert_to_sql(structured_rows, batch_size=sql_batch_size)
    
    total_sql_files = 0
    for table_name, sql_contents in sql_results["sql_files"].items():
        for i, content in enumerate(sql_contents):
            file_name = f"{table_name}_batch_{i+1}.sql"
            output_file = OUTPUT_DIR / file_name
            output_file.write_text(content, encoding="utf-8")
            total_sql_files += 1

    total_time = time.perf_counter() - start_time

    # 4. Final Summary
    logger.info("=" * 55)
    logger.info("STEP 3 COMPLETE")
    logger.info(f"  Products Mapped   : {len(structured_rows['products'])}")
    logger.info(f"  Components Mapped : {len(structured_rows['components'])}")
    logger.info(f"  Materials Mapped  : {len(structured_rows['materials'])}")
    logger.info(f"  SQL Files Created : {total_sql_files}")
    logger.info(f"  Total Time        : {total_time:.2f}s")
    logger.info(f"  SQL Location      : {OUTPUT_DIR}")
    logger.info("=" * 55)

if __name__ == "__main__":
    run_step3_batch()
