"""
step3_sql/json_to_rows.py
=======================================
Generic JSON-to-Structured-Rows mapper.
Uses dot-notation mapping variables to transform enriched JSON into DB-ready rows.
"""

import uuid
import logging
from typing import Any, Optional, Dict, List

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 3. DEFINE MAPPING VARIABLES
# ---------------------------------------------------------------------------

# Maps DB Column Name -> JSON Path (relative to ProductMaster.products[0])
PRODUCT_MAPPING = {
    # Metadata
    "name": "metadata.name",
    "category": "metadata.category",
    "brand": "metadata.brand",
    "product_type": "metadata.type",
    "oem_name": "metadata.manufacturer.oem_name",
    "origin_country": "metadata.manufacturer.origin_country",
    "facility": "metadata.manufacturer.facility",
    "upc": "metadata.identity.upc",
    "ean": "metadata.identity.ean",
    "gtin": "metadata.identity.gtin",
    "variant": "metadata.identity.variant",
    "model_number": "metadata.identity.model_number",
    "model_year": "metadata.identity.model_year",
    
    # Technical
    "weight": "technical.weight",
    "dimensions": "technical.dimensions",
    "repairability_score": "technical.repairability_score",
    "disassembly_complexity": "technical.disassembly_complexity",
    "average_life_span": "technical.average_life_span",
    "energy_efficiency_rating": "technical.energy_efficiency_rating",
    
    # Compliance & Security
    "hazardous_materials": "compliance.hazardous_materials",
    "required_certifications": "compliance.required_certifications",
    "authorized_needed": "compliance.authorized_needed",
    "special_handling_required": "compliance.special_handling_required",
    "contains_user_data": "compliance.contains_user_data",
    "mandatory_data_wipe_needed": "compliance.mandatory_data_wipe_needed",
    
    # Market Value (Finance KPIs)
    "valuation_timestamp": "market_value.valuation_timestamp",
    "location_context": "market_value.location_context",
    "market_demand": "market_value.market_demand",
    "average_sale_time": "market_value.average_sale_time",
    "current_market_value": "market_value.current_market_value",
    "refurbished_market_value": "market_value.refurbished_market_value",
    "estimated_refurbish_cost": "market_value.estimated_refurbish_cost",
    "expected_refurbish_profit": "market_value.expected_refurbish_profit",
    "total_parts_value": "market_value.total_parts_value",
    "net_parts_harvest_value": "market_value.net_parts_harvest_value",
    "total_recycling_value": "market_value.total_recycling_value",
    "net_recycling_value": "market_value.net_recycling_value",
    "disposal_cost": "market_value.disposal_cost",
    
    # Additional
    "source": "additional_data.source"
}

# Maps DB Column Name -> JSON Path (relative to an item in materials_composition)
COMPONENT_MAPPING = {
    "component_name": "name",
    "component_type": "type",
    "parent_component": "parent_component",
    "quantity": "quantity",
    "uom": "uom",
    "component_weight": "weight", # FOUNDATION for recovery logic
    "reusability_score": "circularity.reusability_score",
    "recyclability_score": "circularity.recyclability_score",
    "repairability_score": "circularity.repairability_score",
    "material_recovery_routes": "circularity.material_recovery_routes",
    "recommended_action": "circularity.recommended_action"
}

# Maps DB Column Name -> JSON Path (relative to materials list)
MATERIAL_MAPPING = {
    "material_name": "material_name",
    "fraction_weight": "fraction_weight",
    "hazardous_flag": "hazardous",
    "recyclability_score": "recyclability",
    "virgin_emission_factor": "virgin_emission_factor",
    "recycling_emission_factor": "recycling_emission_factor",
    "refurbish_emission_factor": "refurbish_emission_factor"
}


# ---------------------------------------------------------------------------
# 4. BUILD GENERIC FUNCTIONS
# ---------------------------------------------------------------------------

def get_value(data: Dict[str, Any], path: str) -> Any:
    """
    Reads nested JSON values using dot notation. 
    Guaranteed to find the data if the path exists.
    """
    if not data or not path:
        return None
    
    # Smart Unwrap: If data is a wrapper, go one level deeper
    if isinstance(data, dict):
        if "ProductMaster" in data:
            data = data["ProductMaster"]["products"][0]
        elif "product" in data and isinstance(data["product"], dict):
            data = data["product"]

    parts = path.split(".")
    current = data
    
    for part in parts:
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
            
    return current


def map_fields(data: Dict[str, Any], mapping: Dict[str, str]) -> Dict[str, Any]:
    """
    Applies a mapping dictionary to a data object.
    Strictly stringifies lists for SQL/JSONB compatibility.
    """
    import json
    row = {}
    for db_col, json_path in mapping.items():
        val = get_value(data, json_path)
        
        # Format lists as JSON strings for SQL (perfect for JSONB)
        if isinstance(val, list):
            val = json.dumps(val)
        
        row[db_col] = val
    return row


# ---------------------------------------------------------------------------
# 5. APPLY MAPPING
# ---------------------------------------------------------------------------

def transform_batch(batch_json: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    """
    Main entry point: Transforms a batch of enriched results into structured rows.
    """
    output = {
        "products": [],
        "components": [],
        "materials": []
    }

    batch_items = batch_json.get("batch_output", [])

    for item in batch_items:
        # 1. Skip records where status = "missing_final"
        if item.get("status") == "missing_final":
            continue

        # 2. Extract product data
        # The Step 2 engine already un-wrapped the product into the "product" key
        p_data = item.get("product", {})
        if not p_data:
            continue
            
        p_uuid = str(uuid.uuid4())

        # A. PRODUCT TABLE
        product_row = map_fields(p_data, PRODUCT_MAPPING)
        product_row["product_uuid"] = p_uuid
        # Ensure UPC from the top level is used if missing in internal JSON
        if not product_row.get("upc"):
            product_row["upc"] = item.get("upc")
            
        output["products"].append(product_row)

        # B. COMPONENT TABLE
        components_list = p_data.get("materials_composition", [])
        for comp_data in components_list:
            comp_row = map_fields(comp_data, COMPONENT_MAPPING)
            
            # SMART WEIGHT DETECTION: If component_weight is NULL but quantity is a mass, use quantity
            if comp_row.get("component_weight") is None:
                uom = str(comp_data.get("uom", "")).lower()
                if uom in ["kg", "g", "grams", "lbs", "pounds", "oz"]:
                    comp_row["component_weight"] = comp_data.get("quantity")

            comp_uuid = str(uuid.uuid4())
            comp_row["component_uuid"] = comp_uuid
            comp_row["product_uuid"] = p_uuid
            output["components"].append(comp_row)

            # C. MATERIAL TABLE
            materials_list = comp_data.get("materials", [])
            for mat_data in materials_list:
                mat_row = map_fields(mat_data, MATERIAL_MAPPING)
                mat_row["component_uuid"] = comp_uuid
                mat_row["product_uuid"] = p_uuid  # Also link to product for easier querying
                output["materials"].append(mat_row)

    return output


# ---------------------------------------------------------------------------
# Example Usage (Dry Run)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    # Sample Mock Data to test logic
    mock_batch = {
        "batch_output": [
            {
                "upc": "123456789012",
                "status": "enriched",
                "product": {
                    "ProductMaster": {
                        "products": [
                            {
                                "metadata": {"name": "Test Product", "category": "Electronics"},
                                "materials_composition": [
                                    {
                                        "name": "Screen",
                                        "materials": [{"material_name": "Glass", "fraction_weight": 0.5}]
                                    }
                                ]
                            }
                        ]
                    }
                }
            }
        ]
    }
    
    result = transform_batch(mock_batch)
    import json
    print(json.dumps(result, indent=2))
