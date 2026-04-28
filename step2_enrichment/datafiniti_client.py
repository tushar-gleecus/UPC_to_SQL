"""
step2_enrichment/datafiniti_client.py
======================================
Datafiniti REST API wrapper for UPC-based product lookup.
Handles retries, rate-limiting, and timeout gracefully.
"""

import time
import logging
import requests
from typing import Optional

logger = logging.getLogger(__name__)

DATAFINITI_URL = "https://api.datafiniti.co/v4/products/search"
DEFAULT_TIMEOUT = 30   # seconds
MAX_RETRIES     = 3
RETRY_BACKOFF   = 2.0  # base seconds for exponential backoff


def search_upc(upc: str, api_key: str, num_records: int = 1) -> dict:
    """
    Query Datafiniti for a single UPC.

    Args:
        upc         : 12 or 13 digit UPC string.
        api_key     : Datafiniti Bearer token.
        num_records : Max records to fetch (default 1).

    Returns:
        Raw Datafiniti JSON response dict.
        On total failure returns: {"num_found": 0, "records": []}
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "query": f"keys:{upc}",
        "num_records": num_records,
        "download": False,
        "format": "JSON",
    }

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.post(
                DATAFINITI_URL,
                json=payload,
                headers=headers,
                timeout=DEFAULT_TIMEOUT,
            )

            # Datafiniti rate-limit → wait and retry
            if resp.status_code == 429:
                wait = RETRY_BACKOFF * (2 ** attempt)
                logger.warning(f"[Datafiniti] Rate limited for UPC {upc}. Retrying in {wait}s...")
                time.sleep(wait)
                continue

            resp.raise_for_status()
            data = resp.json()
            found = data.get("num_found", 0)
            logger.debug(f"[Datafiniti] UPC={upc} → num_found={found}")
            return data

        except requests.exceptions.Timeout:
            logger.warning(f"[Datafiniti] Timeout (attempt {attempt}/{MAX_RETRIES}) for UPC {upc}")
        except requests.exceptions.RequestException as exc:
            logger.warning(f"[Datafiniti] Request error (attempt {attempt}/{MAX_RETRIES}): {exc}")

        if attempt < MAX_RETRIES:
            time.sleep(RETRY_BACKOFF * attempt)

    logger.error(f"[Datafiniti] All {MAX_RETRIES} attempts failed for UPC {upc}")
    return {"num_found": 0, "records": []}
