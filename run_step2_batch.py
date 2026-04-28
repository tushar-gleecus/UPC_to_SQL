"""
run_step2_batch.py
==================
Production orchestrator for 30k+ UPCs using Gemini Batch API.
1. Queries Datafiniti (Fast)
2. Prepares Gemini Batch Payload (JSONL)
3. Starts Batch Job
"""

import os
import json
import logging
from pathlib import Path
from dotenv import load_dotenv

from step2_enrichment import datafiniti_client, normalizer
from step2_batch_api.batch_handler import prepare_batch_file, start_batch_job

# Load environment
load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-8s | %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent
UPCS_FILE    = PROJECT_ROOT / "output" / "cleaned_upcs.txt"
SCHEMA_FILE  = PROJECT_ROOT / "input" / "product_schema.json"
BATCH_INPUT  = PROJECT_ROOT / "output" / "gemini_batch_input.jsonl"

SYSTEM_PROMPT_BASE = """You are an expert product intelligence system and data pipeline engineer.
Return ONLY a single valid JSON object. Do NOT include text or markdown.
Follow the schema strictly. If status is success, fill missing fields. 
If status is missing, generate full data."""

def run_batch_pipeline():
    # 1. Load UPCs
    if not UPCS_FILE.exists():
        logger.error(f"Input file not found: {UPCS_FILE}")
        return
    
    all_upcs = UPCS_FILE.read_text().splitlines()
    logger.info(f"Loaded {len(all_upcs)} UPCs.")

    # 2. Load Schema
    schema_json = SCHEMA_FILE.read_text(encoding='utf-8')

    # 3. Step 1: Fast Datafiniti Pre-Check
    logger.info("Starting Datafiniti pre-check...")
    df_key = os.getenv("DATAFINITI_API_KEY")
    if not df_key:
        logger.error("DATAFINITI_API_KEY not found in environment.")
        return
    
    batch_payload = []
    
    for upc in all_upcs[:100]:
        try:
            raw = datafiniti_client.search_upc(upc, df_key)
            status, data = normalizer.get_status(raw)
        except:
            status, data = "failed", {}
            
        batch_payload.append({
            "upc": upc,
            "data": data,
            "status": status
        })

    # 4. Step 2: Prepare JSONL for Gemini
    logger.info("Generating Gemini Batch JSONL...")
    with open(BATCH_INPUT, 'w', encoding='utf-8') as f:
        for item in batch_payload:
            # Native Gemini Batch Request Format
            request_body = {
                "system_instruction": {"parts": [{"text": SYSTEM_PROMPT_BASE + f"\n\nSCHEMA:\n{schema_json}"}]},
                "contents": [{"role": "user", "parts": [{"text": f"INPUT: {json.dumps(item)}"}]}]
            }
            request_line = {
                "key": f"upc_{item['upc']}",
                "request": request_body
            }
            f.write(json.dumps(request_line) + '\n')

    # 5. Step 3: Start Gemini Batch Job
    gemini_key = os.getenv("GEMINI_API_KEY")
    if not gemini_key:
        logger.error("GEMINI_API_KEY not found in environment.")
        return
        
    job_id = start_batch_job(BATCH_INPUT, gemini_key)
    
    logger.info("=" * 55)
    logger.info("BATCH JOB STARTED SUCCESSFULLY")
    logger.info(f"  Job ID: {job_id}")
    logger.info(f"  Input:  {BATCH_INPUT}")
    logger.info("=" * 55)
    logger.info("Use check_batch_status.py to monitor progress.")

if __name__ == "__main__":
    run_batch_pipeline()
