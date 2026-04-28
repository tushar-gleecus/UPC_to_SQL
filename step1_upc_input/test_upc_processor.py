"""
test_upc_processor.py
======================
Unit tests for Step 1 — UPC Input Processing Module.

Run with:
    python -m pytest step1_upc_input/test_upc_processor.py -v
"""

import os
import sys
import pytest
import pandas as pd

# Make sure the module is importable from this test file
sys.path.insert(0, os.path.dirname(__file__))

from upc_processor import (
    _clean_single_upc,
    _is_valid_upc,
    clean_upcs,
    load_upcs,
    save_upcs,
    run_upc_pipeline,
)


# ---------------------------------------------------------------------------
# _clean_single_upc tests
# ---------------------------------------------------------------------------
class TestCleanSingleUpc:
    def test_float_string_stripped(self):
        assert _clean_single_upc("123456789012.0") == "123456789012"

    def test_whitespace_trimmed(self):
        assert _clean_single_upc("  012345678905  ") == "012345678905"

    def test_non_numeric_removed(self):
        assert _clean_single_upc("ABC-012345678905") == "012345678905"

    def test_none_returns_none(self):
        assert _clean_single_upc(None) is None

    def test_empty_string_returns_none(self):
        assert _clean_single_upc("") is None

    def test_nan_returns_none(self):
        assert _clean_single_upc(float("nan")) is None

    def test_pure_junk_returns_none(self):
        assert _clean_single_upc("!!!@@@###") is None


# ---------------------------------------------------------------------------
# _is_valid_upc tests
# ---------------------------------------------------------------------------
class TestIsValidUpc:
    def test_12_digit_upc_valid(self):
        assert _is_valid_upc("012345678905") is True

    def test_13_digit_ean_valid(self):
        assert _is_valid_upc("7622210951717") is True

    def test_8_digit_accepted(self):
        assert _is_valid_upc("12345678") is True

    def test_less_than_8_rejected(self):
        assert _is_valid_upc("12345") is False

    def test_14_digit_rejected(self):
        assert _is_valid_upc("12345678901234") is False


# ---------------------------------------------------------------------------
# clean_upcs tests
# ---------------------------------------------------------------------------
class TestCleanUpcs:
    def _make_series(self, values):
        return pd.Series(values)

    def test_removes_nulls(self):
        s = self._make_series([None, "012345678905", ""])
        result = clean_upcs(s)
        assert "012345678905" in result["valid_upcs"]
        assert result["stats"]["invalid_removed"] == 2

    def test_deduplication(self):
        s = self._make_series(["012345678905", "012345678905", "012345678905"])
        result = clean_upcs(s)
        assert result["stats"]["unique_upcs"] == 1
        assert result["stats"]["duplicates_removed"] == 2

    def test_float_upc_cleaned(self):
        s = self._make_series(["123456789012.0"])
        result = clean_upcs(s)
        assert "123456789012" in result["valid_upcs"]

    def test_invalid_length_removed(self):
        s = self._make_series(["123", "00000"])
        result = clean_upcs(s)
        assert result["stats"]["valid_upcs"] == 0

    def test_stats_total_correct(self):
        s = self._make_series(["012345678905", None, "bad"])
        result = clean_upcs(s)
        assert result["stats"]["total_records"] == 3


# ---------------------------------------------------------------------------
# save_upcs tests
# ---------------------------------------------------------------------------
class TestSaveUpcs:
    def test_saves_txt(self, tmp_path):
        upcs = ["012345678905", "073140033681"]
        out = save_upcs(upcs, str(tmp_path), "txt")
        content = open(out).read()
        assert "012345678905" in content
        assert "073140033681" in content

    def test_saves_csv(self, tmp_path):
        upcs = ["012345678905"]
        out = save_upcs(upcs, str(tmp_path), "csv")
        df = pd.read_csv(out, dtype=str)
        assert df["upc"].iloc[0] == "012345678905"

    def test_invalid_format_raises(self, tmp_path):
        with pytest.raises(ValueError, match="Unsupported output format"):
            save_upcs(["012345678905"], str(tmp_path), "json")


# ---------------------------------------------------------------------------
# Integration: run_upc_pipeline
# ---------------------------------------------------------------------------
class TestRunUpcPipeline:
    def test_full_pipeline_with_sample_csv(self, tmp_path):
        # Use the bundled sample file
        sample_file = os.path.join(os.path.dirname(__file__), "sample_upcs.csv")
        result = run_upc_pipeline(
            input_file=sample_file,
            upc_column="upc",
            output_path=str(tmp_path),
            output_format="txt",
        )
        assert len(result["upcs"]) > 0
        assert os.path.exists(result["output_file"])

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            run_upc_pipeline(
                input_file="nonexistent.csv",
                upc_column="upc",
                output_path=str(tmp_path),
            )

    def test_missing_column_raises(self, tmp_path):
        sample_file = os.path.join(os.path.dirname(__file__), "sample_upcs.csv")
        with pytest.raises(ValueError, match="not found in file"):
            run_upc_pipeline(
                input_file=sample_file,
                upc_column="wrong_column_name",
                output_path=str(tmp_path),
            )
