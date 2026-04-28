"""
run_step2.py
=============
CLI entry point for Step 2 — Product Enrichment Pipeline.

Usage:
    python run_step2.py

Drop cleaned UPCs from Step 1 into the path below and run.
All enriched results are saved to output/enriched/.
"""

import os
import time
import logging
from pathlib import Path
from dotenv import load_dotenv

# Load API keys from .env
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
# Configuration — edit these paths/settings as needed
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent

# Input: cleaned UPCs from Step 1
UPCS_FILE = str(PROJECT_ROOT / "input" / "test_10_upcs.txt")

# Output directory for enriched JSON batches
OUTPUT_DIR = str(PROJECT_ROOT / "output" / "enriched")

CONFIG = {
    # API keys (loaded from .env)
    "datafiniti_api_key": os.getenv("DATAFINITI_API_KEY", ""),
    "gemini_api_key":     os.getenv("GEMINI_API_KEY", ""),
    "tavily_api_key":     os.getenv("TAVILY_API_KEY", ""),

    # Batch settings
    "batch_size":    10,    # UPCs processed per batch file
    "delay_seconds": 1.5,   # Delay between individual UPC API calls (rate limiting)

    # Set True to skip Tavily and rely only on Gemini's built-in knowledge
    "skip_tavily": False,
}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    from step2_enrichment.batch_processor import process_all

    # Validate keys
    missing_keys = [k for k in ("datafiniti_api_key", "gemini_api_key", "tavily_api_key")
                    if not CONFIG[k]]
    if missing_keys:
        logger.error(f"Missing API keys in .env: {missing_keys}")
        raise SystemExit(1)

    logger.info("=" * 55)
    logger.info("STARTING STEP 2 — UPC ENRICHMENT PIPELINE")
    logger.info("=" * 55)
    logger.info(f"Input file : {UPCS_FILE}")
    logger.info(f"Output dir : {OUTPUT_DIR}")
    logger.info(f"Batch size : {CONFIG['batch_size']}")
    logger.info(f"Delay      : {CONFIG['delay_seconds']}s per UPC")

    start_time = time.perf_counter()
    stats = process_all(
        upcs_file=UPCS_FILE,
        output_dir=OUTPUT_DIR,
        config=CONFIG,
    )
    total_time = time.perf_counter() - start_time

    logger.info("=" * 55)
    logger.info("STEP 2 COMPLETE")
    logger.info(f"  Total UPCs   : {stats['total']:,}")
    logger.info(f"  Processed    : {stats['processed']:,}")
    logger.info(f"  Failed       : {stats['failed']:,}")
    logger.info(f"  Total Time   : {total_time:.2f}s")
    logger.info(f"  Output       : {OUTPUT_DIR}")
    logger.info("=" * 55)
