"""
step2_batch_api/batch_handler.py
=======================================
Handles Gemini Batch API jobs: preparation, upload, and monitoring.
Reference: https://ai.google.dev/gemini-api/docs/batch-api
"""

import os
import json
import logging
import time
from pathlib import Path
import google.generativeai as genai
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
# Note: Batch API currently supports specific models
BATCH_MODEL = "models/gemini-1.5-flash" 

def prepare_batch_file(upcs: List[str], schema_json: str, system_prompt_base: str, output_path: Path):
    """
    Creates a .jsonl file for Gemini Batch API.
    Each line is a request to the model.
    """
    logger.info(f"Preparing batch file for {len(upcs)} UPCs...")
    
    with open(output_path, 'w', encoding='utf-8') as f:
        for upc in upcs:
            # We construct the exact prompt for this UPC
            user_msg = f"INPUT:\n{{\"upc\": \"{upc}\", \"datafiniti_data\": {{}}, \"status\": \"missing\"}}"
            
            # The structure required by Batch API
            request = {
                "custom_id": f"upc_{upc}",
                "method": "POST",
                "url": "/v1beta/models/gemini-1.5-flash:generateContent",
                "body": {
                    "system_instruction": {
                        "parts": [{"text": system_prompt_base + f"\n\nOUTPUT FORMAT:\n{schema_json}"}]
                    },
                    "contents": [
                        {"role": "user", "parts": [{"text": user_msg}]}
                    ]
                }
            }
            f.write(json.dumps(request) + '\n')
            
    logger.info(f"Batch file saved to {output_path}")


def start_batch_job(file_path: Path, api_key: str):
    """
    Uploads the file and starts the batch job using the new google-genai SDK.
    """
    from google import genai
    from google.genai import types
    
    client = genai.Client(api_key=api_key)
    
    # 1. Upload the file
    logger.info(f"Uploading {file_path.name} to Gemini...")
    uploaded_file = client.files.upload(
        file=str(file_path),
        config={'mime_type': 'application/jsonl'}
    )
    logger.info(f"File uploaded: {uploaded_file.uri}")

    # 2. Create the batch job
    logger.info("Starting batch job via new GenAI SDK...")
    
    try:
        job = client.batches.create(
            model='gemini-3-flash-preview',
            src=uploaded_file.name,
        )
        
        logger.info(f"✅ Batch job created successfully! ID: {job.name}")
        return job.name
            
    except Exception as e:
        logger.error(f"Failed to create batch job via new SDK: {e}")
        raise e


def check_job_status(job_id: str, api_key: str):
    """
    Polls the status of the batch job.
    """
    genai.configure(api_key=api_key)
    job = genai.get_batch_job(job_id)
    
    logger.info(f"Job {job_id} status: {job.state.name}")
    
    if job.state.name == "SUCCEEDED":
        logger.info(f"Output file: {job.output_file_uri}")
        return "SUCCESS", job.output_file_uri
    elif job.state.name == "FAILED":
        logger.error(f"Job failed: {job.error}")
        return "FAILED", None
    
    return job.state.name, None
