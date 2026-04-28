"""
main.py
=======
MASTER ORCHESTRATOR
Integrates Step 1, Step 2, and Step 3 into a single pipeline.
Usage: python main.py
"""

import os
import logging
import sys
from pathlib import Path
from dotenv import load_dotenv
import time

# Import Step 1 Logic
from step1_upc_input.upc_processor import scan_and_process_inputs

# Import Step 2 Logic
from step2_enrichment.batch_processor import process_all

# Import Step 3 Logic
from run_step3 import run_step3

# Load environment
load_dotenv()

# ---------------------------------------------------------------------------
# Logging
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
INPUT_DIR    = PROJECT_ROOT / "input"
OUTPUT_DIR   = PROJECT_ROOT / "output"

def run_pipeline():
    logger.info("=" * 60)
    logger.info("🚀 UPC ENRICHMENT PIPELINE CONFIGURATION")
    logger.info("=" * 60)

    # ── User Inputs ──
    try:
        limit_input = input("🔢 How many total UPCs to process? (press Enter for ALL): ").strip()
        limit = int(limit_input) if limit_input else None

        json_batch_input = input("📂 JSON Batch Size (records per file, OR '1' for one single file): ") or "10"
        if json_batch_input == "1":
            json_batch_size = 999999  # Internal large number for one file
        else:
            json_batch_size = int(json_batch_input)

        sql_batch_input = input("💾 SQL Batch Size (records per file, OR '1' for one per table): ") or "25"
        if sql_batch_input == "1":
            sql_batch_size = 999999
        else:
            sql_batch_size = int(sql_batch_input)

        skip_df = input("⏩ Skip Datafiniti search and go direct to Gemini? [y/N]: ").strip().lower() == 'y'
        
        mode = input("⚡ Select Mode: [S]treaming (live) or [B]atch API? ").strip().upper()
    except ValueError:
        logger.error("Invalid input. Please enter numbers for sizes and limits.")
        return

    start_time = time.perf_counter()
    
    # ───────────────────────────────────────────────────────────────────────
    # STEP 1: INPUT PROCESSING
    # ───────────────────────────────────────────────────────────────────────
    logger.info("📂 STEP 1: Processing input files...")
    step1_start = time.perf_counter()
    cleaned_upcs_file = scan_and_process_inputs(str(INPUT_DIR), str(OUTPUT_DIR))
    
    if not cleaned_upcs_file or not Path(cleaned_upcs_file).exists():
        logger.error("Step 1 failed to produce a cleaned UPC file. Aborting.")
        return
    
    # 1. Load the cleaned records
    import pandas as pd
    try:
        df_upcs = pd.read_csv(cleaned_upcs_file, dtype=str)
    except Exception as e:
        logger.error(f"Failed to read cleaned UPC file: {e}")
        return

    if limit:
        df_upcs = df_upcs.head(limit)
        # Re-save the limited list for Step 2
        df_upcs.to_csv(cleaned_upcs_file, index=False)
        
    logger.info(f"✅ Step 1 complete. Total UPCs to process: {len(df_upcs)}")

    # ───────────────────────────────────────────────────────────────────────
    # STEP 2: ENRICHMENT
    # ───────────────────────────────────────────────────────────────────────
    if mode == 'B':
        logger.info("🤖 STEP 2: Switching to Batch API Mode...")
        from run_step2_batch import run_batch_pipeline
        # Note: run_batch_pipeline currently handles its own logic, 
        # for a fully integrated experience we would pass the limited UPCs here.
        run_batch_pipeline()
        logger.info("⚠️ Batch job submitted! You must wait for it to finish before running Step 3.")
        return 

    logger.info("🧠 STEP 2: Starting Streaming Enrichment...")
    step2_start = time.perf_counter()
    
    config = {
        "datafiniti_api_key": os.getenv("DATAFINITI_API_KEY", ""),
        "gemini_api_key":     os.getenv("GEMINI_API_KEY", ""),
        "batch_size":         json_batch_size,
        "delay_seconds":      1.5,
        "skip_datafiniti":    skip_df
    }
    
    enriched_dir = OUTPUT_DIR / "enriched"
    stats = process_all(
        upcs_file=cleaned_upcs_file,
        output_dir=str(enriched_dir),
        config=config
    )
    
    logger.info(f"✅ Step 2 complete in {time.perf_counter() - step2_start:.2f}s")

    # ───────────────────────────────────────────────────────────────────────
    # STEP 3: SQL GENERATION
    # ───────────────────────────────────────────────────────────────────────
    logger.info("💾 STEP 3: Generating SQL files...")
    step3_start = time.perf_counter()
    
    # We need to temporarily update the sql_generator chunk size if user changed it
    # For now, we'll run Step 3 as is, but we could pass the batch size if refactored.
    run_step3(sql_batch_size=sql_batch_size)
    
    logger.info(f"✅ Step 3 complete in {time.perf_counter() - step3_start:.2f}s")

    # ───────────────────────────────────────────────────────────────────────
    # FINAL SUMMARY
    # ───────────────────────────────────────────────────────────────────────
    total_time = time.perf_counter() - start_time
    logger.info("=" * 60)
    logger.info("🏁 FULL PIPELINE COMPLETE")
    logger.info(f"   Total Time: {total_time:.2f}s")
    logger.info(f"   SQL Files : {OUTPUT_DIR / 'sql'}")
    logger.info("=" * 60)

if __name__ == "__main__":
    try:
        run_pipeline()
    except KeyboardInterrupt:
        logger.info("\nStopped by user.")
    except Exception as e:
        logger.exception(f"Pipeline crashed: {e}")
