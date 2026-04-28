"""
step1_upc_input/upc_processor.py
=================================
Step 1: UPC Input Processing Module
------------------------------------
Reads UPC data from CSV/Excel, cleans, validates, deduplicates,
and saves a clean list of UPCs ready for downstream enrichment.

Pipeline position: INPUT → [This Module] → Batching → API Enrichment → SQL
"""

import os
import re
import logging
import pandas as pd
from pathlib import Path
from typing import Optional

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
# Constants
# ---------------------------------------------------------------------------
# UPC-A = 12 digits | EAN-13 = 13 digits | min acceptable length = 8
VALID_LENGTHS = {12, 13}
MIN_LENGTH = 8


# ---------------------------------------------------------------------------
# Step 1.1 — Load UPCs from CSV or Excel
# ---------------------------------------------------------------------------
def load_upcs(
    file_path: str,
    upc_column: str,
    extra_columns: Optional[list[str]] = None,
    sheet_name: Optional[str | int] = 0,
) -> pd.DataFrame:
    """
    Reads a CSV or Excel file and extracts the UPC and optional metadata columns.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {file_path}")

    extension = path.suffix.lower()
    logger.info(f"Loading file: {path.name}  (format: {extension})")

    try:
        if extension == ".csv":
            df = pd.read_csv(file_path, dtype=str, low_memory=False)
        elif extension in {".xlsx", ".xls"}:
            df = pd.read_excel(file_path, sheet_name=sheet_name, dtype=str)
        else:
            raise ValueError(f"Unsupported file type: '{extension}'")
    except Exception as exc:
        raise RuntimeError(f"Failed to read file '{file_path}': {exc}") from exc

    # Ensure df is a single DataFrame (read_excel can return a dict)
    if isinstance(df, dict):
        df = next(iter(df.values()))

    required = [upc_column] + (extra_columns or [])
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns in file: {missing}. Available: {df.columns.tolist()}")

    return df[required]


# ---------------------------------------------------------------------------
# Step 1.2 — Clean & Validate UPCs
# ---------------------------------------------------------------------------
def _clean_single_upc(value: str | float | None) -> Optional[str]:
    """
    Internal helper — cleans one raw UPC string.

    Cleaning steps (in order):
      1. Convert to string & strip whitespace
      2. Remove decimal suffix (e.g. '123456789012.0' → '123456789012')
      3. Strip any remaining non-numeric characters
      4. Return None if nothing is left
    """
    if pd.isna(value) or str(value).strip() == "":
        return None  # Null / empty — discard

    cleaned = str(value).strip()

    # Remove trailing decimal portion produced by float → string conversion
    # e.g. "123456789012.0" → "123456789012"
    cleaned = re.sub(r"\.0+$", "", cleaned)

    # Remove every character that is not a digit
    cleaned = re.sub(r"\D", "", cleaned)

    return cleaned if cleaned else None


def _is_valid_upc(upc: str) -> bool:
    """
    Validates a cleaned numeric UPC string.

    Rules:
      - Must be 12 digits (UPC-A) or 13 digits (EAN-13)        → fully valid
      - Length between 8 and 11 chars                           → accepted with warning
      - Length < 8 or > 13                                      → rejected
    """
    length = len(upc)
    if length in VALID_LENGTHS:
        return True  # Standard UPC-A or EAN-13
    if MIN_LENGTH <= length < min(VALID_LENGTHS):
        # Shorter codes (e.g., UPC-E) are accepted but flagged
        logger.debug(f"Accepted non-standard length UPC: '{upc}' (len={length})")
        return True
    return False  # Too short (< 8) or unexpectedly long (> 13)


def clean_upcs_with_metadata(df: pd.DataFrame, upc_column: str) -> dict:
    """
    Cleans, validates, and deduplicates UPCs while preserving row metadata.
    Returns valid, invalid, and duplicate rows.
    """
    total = len(df)
    seen = set()
    valid_rows = []
    invalid_rows = []
    duplicate_rows = []

    for _, row in df.iterrows():
        raw_upc = row[upc_column]
        cleaned = _clean_single_upc(raw_upc)

        # 1. Check for Invalid
        if cleaned is None or not _is_valid_upc(cleaned):
            invalid_rows.append(row.to_dict())
            continue

        # 2. Check for Duplicate
        if cleaned in seen:
            duplicate_rows.append(row.to_dict())
            continue

        # 3. Valid Record
        seen.add(cleaned)
        record = row.to_dict()
        if upc_column != "upc":
            record.pop(upc_column, None)
        record["upc"] = cleaned 
        valid_rows.append(record)

    stats = {
        "total_records": total,
        "valid_upcs": len(valid_rows),
        "invalid_removed": len(invalid_rows),
        "duplicates_removed": len(duplicate_rows),
    }

    logger.info(f"✅ Cleaning complete. Valid: {len(valid_rows)}, Invalid: {len(invalid_rows)}, Duplicates: {len(duplicate_rows)}")
    return {
        "valid_rows": valid_rows, 
        "invalid_rows": invalid_rows, 
        "duplicate_rows": duplicate_rows,
        "stats": stats
    }


# ---------------------------------------------------------------------------
# Step 1.3 — Save Cleaned UPCs to File
# ---------------------------------------------------------------------------
def save_upcs(
    upcs: list[str],
    output_path: str,
    output_format: str = "txt",
) -> str:
    """
    Persists the cleaned UPC list to disk.

    Args:
        upcs          : List of cleaned, valid UPC strings.
        output_path   : Directory or full file path to write the output.
        output_format : 'txt' (one UPC per line) or 'csv' (single-column CSV).

    Returns:
        Absolute path to the saved file.

    Raises:
        ValueError : For unsupported output formats.
        RuntimeError : If writing fails.
    """
    if output_format not in {"txt", "csv"}:
        raise ValueError(
            f"Unsupported output format: '{output_format}'. Use 'txt' or 'csv'."
        )

    out_path = Path(output_path)

    # If the caller passed a directory, auto-generate a filename
    if out_path.is_dir() or not out_path.suffix:
        out_path = out_path / f"cleaned_upcs.{output_format}"

    # Ensure parent directory exists
    out_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        if output_format == "txt":
            out_path.write_text("\n".join(upcs), encoding="utf-8")
        elif output_format == "csv":
            pd.DataFrame({"upc": upcs}).to_csv(out_path, index=False)
    except Exception as exc:
        raise RuntimeError(f"Failed to write output file: {exc}") from exc

    logger.info(f"Cleaned UPCs saved → {out_path.resolve()}  ({len(upcs):,} records)")
    return str(out_path.resolve())


# ---------------------------------------------------------------------------
# Pipeline Orchestrator — ties all three steps together
# ---------------------------------------------------------------------------
def run_upc_pipeline(
    input_file: str,
    upc_column: str,
    output_path: Optional[str] = None,
    extra_columns: Optional[list[str]] = None,
    sheet_name: Optional[str | int] = 0,
) -> dict:
    """
    Orchestrates the full Step-1 UPC processing pipeline.
    """
    logger.info("━" * 55)
    logger.info("STARTING UPC INPUT PROCESSING PIPELINE — STEP 1")
    logger.info("━" * 55)

    # 1. Load
    df = load_upcs(file_path=input_file, upc_column=upc_column, extra_columns=extra_columns, sheet_name=sheet_name)

    # 2. Clean & validate
    result = clean_upcs_with_metadata(df, upc_column)

    # 3. Save (only if output_path is provided)
    if output_path:
        out_path = Path(output_path)
        if out_path.is_dir() or not out_path.suffix:
            out_path = out_path / "cleaned_upcs.csv"
        
        out_path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(result["valid_rows"]).to_csv(out_path, index=False)
        logger.info(f"STEP 1 COMPLETE → {out_path}")
        saved_path = str(out_path)
    else:
        saved_path = None
    
    return {
        "valid_rows": result["valid_rows"],
        "invalid_rows": result["invalid_rows"],
        "duplicate_rows": result["duplicate_rows"],
        "output_file": saved_path,
        "stats": result["stats"],
    }


def scan_and_process_inputs(input_dir: str, output_dir: str) -> Optional[str]:
    """
    Scans a directory for CSV/Excel files and returns the path to the combined metadata CSV.
    """
    input_path = Path(input_dir)
    output_path = Path(output_dir)
    SUPPORTED = {".csv", ".xlsx", ".xls"}
    UPC_COLUMN = "UPC"
    # Added Brand Name and Model Number for Gemini accuracy
    EXTRA_COLUMNS = ["Brand Name", "Model Number"]

    input_files = [f for f in input_path.iterdir() if f.suffix.lower() in SUPPORTED]

    if not input_files:
        logger.warning(f"No CSV or Excel files found in: {input_dir}")
        return None

    logger.info(f"Found {len(input_files)} file(s) in '{input_dir}'")
    all_rows: list[dict] = []
    all_invalid: list[dict] = []
    all_duplicates: list[dict] = []
    
    for file in input_files:
        try:
            # We no longer pass an output_path here to avoid creating individual files
            result = run_upc_pipeline(
                input_file=str(file),
                upc_column=UPC_COLUMN,
                extra_columns=EXTRA_COLUMNS,
                output_path=None, # Don't save individual file
            )
            all_rows.extend(result["valid_rows"])
            all_invalid.extend(result["invalid_rows"])
            all_duplicates.extend(result["duplicate_rows"])
        except Exception as e:
            logger.error(f"  [FAILED] '{file.name}': {e}")

    if all_rows or all_invalid or all_duplicates:
        # 1. Save Valid Combined
        seen = set()
        unique_rows = []
        for r in all_rows:
            if r["upc"] not in seen:
                seen.add(r["upc"])
                unique_rows.append(r)
        
        final_path = output_path / "cleaned_upcs.csv"
        pd.DataFrame(unique_rows).to_csv(final_path, index=False)

        # 2. Save Invalid
        if all_invalid:
            invalid_path = output_path / "invalid_upcs.csv"
            pd.DataFrame(all_invalid).to_csv(invalid_path, index=False)
            logger.info(f"⚠️ Saved {len(all_invalid)} invalid records → {invalid_path.name}")

        # 3. Save Duplicates
        if all_duplicates:
            duplicate_path = output_path / "duplicate_upcs.csv"
            pd.DataFrame(all_duplicates).to_csv(duplicate_path, index=False)
            logger.info(f"⚠️ Saved {len(all_duplicates)} duplicate records → {duplicate_path.name}")

        return str(final_path)
    
    return None


if __name__ == "__main__":
    # Resolve paths relative to the project root
    PROJECT_ROOT = Path(__file__).resolve().parent.parent
    INPUT_DIR    = PROJECT_ROOT / "input"
    OUTPUT_DIR   = PROJECT_ROOT / "output"

    scan_and_process_inputs(str(INPUT_DIR), str(OUTPUT_DIR))

