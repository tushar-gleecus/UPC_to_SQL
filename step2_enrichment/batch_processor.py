"""
step2_enrichment/batch_processor.py
=====================================
Processes UPCs in configurable batches with:
  - Checkpointing (resume after crash)
  - Per-batch JSON output
  - Rate-limit delay between API calls
  - Error isolation (one failed UPC won't stop the batch)
"""

import json
import time
import logging
from pathlib import Path
from typing import Generator

from .enrichment_engine import enrich_upc

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_records(upcs_file: str) -> list[dict]:
    """Read UPCs and metadata from the cleaned CSV file."""
    path = Path(upcs_file)
    import pandas as pd
    df = pd.read_csv(path, dtype=str)
    return df.to_dict("records")


def _load_checkpoint(checkpoint_path: Path) -> set[str]:
    """Load previously processed UPCs from checkpoint file."""
    if checkpoint_path.exists():
        data = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        return set(data.get("processed_upcs", []))
    return set()


def _save_checkpoint(checkpoint_path: Path, processed: set[str]) -> None:
    checkpoint_path.write_text(
        json.dumps({"processed_upcs": sorted(processed)}, indent=2),
        encoding="utf-8",
    )


def _iter_batches(items: list, size: int) -> Generator[list, None, None]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def process_all(upcs_file: str, output_dir: str, config: dict) -> dict:
    """
    Process all UPCs from a file in batches, with checkpointing.

    Args:
        upcs_file  : Path to cleaned_upcs.txt (or .csv) from Step 1.
        output_dir : Directory to write batch JSON files and progress checkpoint.
        config     : Pipeline config dict (API keys, batch_size, delay_seconds, ...).

    Returns:
        Summary dict: {total, processed, failed, skipped(duplicates)}

    Output layout:
        output_dir/
          progress.json          ← checkpoint
          batch_0001.json        ← enriched records for batch 1
          batch_0002.json        ← ...
    """
    batch_size    = config.get("batch_size", 10)
    delay_seconds = config.get("delay_seconds", 1.5)

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    checkpoint_path = out_path / "progress.json"

    # Load UPCs and checkpoint
    all_records = _load_records(upcs_file)
    processed   = _load_checkpoint(checkpoint_path)
    remaining   = [r for r in all_records if r["upc"] not in processed]

    logger.info(f"Total UPCs     : {len(all_records):,}")
    logger.info(f"Already done   : {len(processed):,}")
    logger.info(f"Remaining      : {len(remaining):,}")

    # Determine next batch number from existing files
    existing_batches = sorted(out_path.glob("batch_*.json"))
    batch_num = len(existing_batches) + 1

    stats = {"total": len(all_records), "processed": len(processed), "failed": 0}

    for batch in _iter_batches(remaining, batch_size):
        batch_output: list[dict] = []
        missing_upcs: list[str] = []

        for record in batch:
            upc = record["upc"]
            result = enrich_upc(record, config)
            
            # Record results
            batch_output.append(result)
            
            if result["status"] == "missing_final":
                missing_upcs.append(upc)
                stats["failed"] += 1
            else:
                stats["processed"] += 1
                
            processed.add(upc)

            # Respect API rate limits
            time.sleep(delay_seconds)

        # ── Persist batch output ───────────────────────────────────────────
        batch_file = out_path / f"batch_{batch_num:04d}.json"
        output_data = {
            "batch_output": batch_output,
            "missing_upcs": missing_upcs
        }
        batch_file.write_text(json.dumps(output_data, indent=2), encoding="utf-8")
        
        logger.info(
            f"Batch {batch_num:04d} saved → {batch_file.name} "
            f"| Progress: {stats['processed']}/{len(all_records)}"
        )

        # ── Save checkpoint after every batch ─────────────────────────────
        _save_checkpoint(checkpoint_path, processed)
        batch_num += 1

    logger.info(
        f"Step 2 complete. Processed={stats['processed']}, Failed={stats['failed']}"
    )
    return stats
