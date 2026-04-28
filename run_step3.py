"""
run_step3.py
=============
Orchestrator for Step 3 — SQL Generation.
Reads enriched JSON, maps to rows, and writes batched SQL files.
"""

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
INPUT_DIR    = PROJECT_ROOT / "output" / "enriched"
OUTPUT_DIR   = PROJECT_ROOT / "output" / "sql"

def run_step3(sql_batch_size: int = 25):
    # 1. Setup Output Directory
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    
    # Clean old SQL files
    for f in OUTPUT_DIR.glob("*.sql"):
        f.unlink()

    logger.info("=" * 55)
    logger.info("STARTING STEP 3 — SQL GENERATION")
    logger.info("=" * 55)
    logger.info(f"Input dir  : {INPUT_DIR}")
    logger.info(f"Output dir : {OUTPUT_DIR}")

    start_time = time.perf_counter()
    
    # 2. Find all batch files from Step 2
    batch_files = sorted(list(INPUT_DIR.glob("batch_*.json")))
    if not batch_files:
        logger.error("No enriched batch files found in output/enriched/. Run Step 2 first.")
        return

    logger.info(f"Found {len(batch_files)} batches to process.")

    total_stats = {"products": 0, "components": 0, "materials": 0, "sql_files": 0}

    # 3. Process each batch
    for batch_file in batch_files:
        logger.info(f"Processing {batch_file.name}...")
        
        try:
            batch_data = json.loads(batch_file.read_text(encoding="utf-8"))
            
            # A. Map JSON to structured rows
            structured_rows = transform_batch(batch_data)
            
            # B. Convert rows to SQL strings
            sql_results = convert_to_sql(structured_rows, batch_size=sql_batch_size)
            
            # C. Save SQL files
            # Standard behavior: Separate files per table/batch
            # If sql_batch_size is 999999 (triggered by user entering 1), 
            # this will result in 1 file per table for the entire batch.
            for table_name, sql_contents in sql_results["sql_files"].items():
                for i, content in enumerate(sql_contents):
                    file_name = f"{table_name}_{batch_file.stem}_{i+1}.sql"
                    output_file = OUTPUT_DIR / file_name
                    output_file.write_text(content, encoding="utf-8")
                    total_stats["sql_files"] += 1
            
            # Update stats
            total_stats["products"]   += len(structured_rows.get("products", []))
            total_stats["components"] += len(structured_rows.get("components", []))
            total_stats["materials"]  += len(structured_rows.get("materials", []))
            
        except Exception as e:
            logger.error(f"Failed to process {batch_file.name}: {e}")

    total_time = time.perf_counter() - start_time

    # 4. Final Summary
    logger.info("=" * 55)
    logger.info("STEP 3 COMPLETE")
    logger.info(f"  Products Mapped   : {total_stats['products']}")
    logger.info(f"  Components Mapped : {total_stats['components']}")
    logger.info(f"  Materials Mapped  : {total_stats['materials']}")
    logger.info(f"  SQL Files Created : {total_stats['sql_files']}")
    logger.info(f"  Total Time        : {total_time:.2f}s")
    logger.info(f"  SQL Location      : {OUTPUT_DIR}")
    logger.info("=" * 55)

if __name__ == "__main__":
    run_step3()
