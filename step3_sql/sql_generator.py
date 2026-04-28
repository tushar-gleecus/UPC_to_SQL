"""
step3_sql/sql_generator.py
=======================================
Converts structured rows into batched SQL INSERT statements.
Handles data formatting, escaping, and record chunking.
"""

import json
from typing import Any, List, Dict

# ---------------------------------------------------------------------------
# 8. HELPER FUNCTIONS (MANDATORY)
# ---------------------------------------------------------------------------

def format_value(value: Any) -> str:
    """
    Formats a Python value for a SQL query.
    - Strings -> escaped and single-quoted
    - Numbers -> as-is
    - NULL -> NULL
    - Boolean -> TRUE/FALSE
    """
    if value is None:
        return "NULL"
    
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    
    if isinstance(value, (int, float)):
        return str(value)
    
    # Handle strings and others
    val_str = str(value).replace("'", "''")  # Basic SQL escaping
    return f"'{val_str}'"


def generate_insert_query(table: str, row: Dict[str, Any]) -> str:
    """
    Generates a single INSERT statement for a row.
    """
    cols = ", ".join(row.keys())
    vals = ", ".join(format_value(v) for v in row.values())
    return f"INSERT INTO {table} ({cols})\nVALUES ({vals});"


def chunk_data(data: List[Any], size: int = 25) -> List[List[Any]]:
    """
    Splits a list into smaller chunks.
    """
    return [data[i : i + size] for i in range(0, len(data), size)]


def generate_sql_files(data: List[Dict[str, Any]], table_name: str, batch_size: int = 25) -> List[str]:
    """
    Converts a list of rows into multiple SQL file contents.
    """
    if batch_size <= 0:
        batch_size = max(len(data), 1)
        
    sql_files = []
    chunks = chunk_data(data, batch_size)
    
    for chunk in chunks:
        queries = [generate_insert_query(table_name, row) for row in chunk]
        sql_files.append("\n\n".join(queries))
        
    return sql_files


# ---------------------------------------------------------------------------
# MAIN CONVERSION LOGIC
# ---------------------------------------------------------------------------

def convert_to_sql(structured_data: Dict[str, List[Dict[str, Any]]], batch_size: int = 0) -> Dict[str, Any]:
    """
    Orchestrates the conversion. 
    If batch_size is 0 or negative, it generates ONE file per table (or one file total if requested).
    """
    # 1. Product Master
    valid_products = [p for p in structured_data.get("products", []) if p.get("product_uuid")]
    product_sql = generate_sql_files(valid_products, "product_master", batch_size)

    # 2. Components
    valid_components = [c for c in structured_data.get("components", []) if c.get("product_uuid")]
    component_sql = generate_sql_files(valid_components, "components", batch_size)

    # 3. Materials
    valid_materials = [m for m in structured_data.get("materials", []) if m.get("component_uuid")]
    material_sql = generate_sql_files(valid_materials, "materials", batch_size)

    return {
        "sql_files": {
            "product_master": product_sql,
            "components": component_sql,
            "materials": material_sql
        }
    }


# ---------------------------------------------------------------------------
# EXAMPLE USAGE
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    # Mock data from Step 3 mapper
    sample_data = {
        "products": [
            {"product_uuid": "P1", "name": "Phone", "upc": "123"},
            {"product_uuid": "P2", "name": "Laptop", "upc": "456"}
        ],
        "components": [
            {"component_uuid": "C1", "product_uuid": "P1", "component_name": "Battery"}
        ],
        "materials": [
            {"component_uuid": "C1", "material_name": "Lithium", "fraction_weight": 0.8}
        ]
    }

    output = convert_to_sql(sample_data)
    
    # Print summary
    print("--- SQL Generation Summary ---")
    for table, files in output["sql_files"].items():
        print(f"Table: {table} | Batches Generated: {len(files)}")
    
    # Print a sample query
    if output["sql_files"]["product_master"]:
        print("\n--- Sample Query (Product Master) ---")
        print(output["sql_files"]["product_master"][0])
