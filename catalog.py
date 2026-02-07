"""
Catalog normalization layer.
Loads the Excel catalog, parses all specs into canonical units,
and exposes a list of normalized product dicts.
"""

import re
import openpyxl
from pathlib import Path
from typing import Optional

CATALOG_PATH = Path(__file__).parent / "NSL_Catalog_Normalized_Clean (1).xlsx"
SHEET_NAME = "Products Only"

# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

def parse_ip_number(ip_str: Optional[str]) -> Optional[int]:
    """Extract numeric IP rating: 'IP44' -> 44."""
    if not ip_str:
        return None
    m = re.search(r"IP\s*(\d+)", str(ip_str), re.IGNORECASE)
    return int(m.group(1)) if m else None


def parse_wattage(raw: Optional[str]) -> dict:
    """
    Parse wattage field into canonical form.
    Returns dict with:
      - 'values': list of float wattages
      - 'per_meter': bool (True if W/M)
      - 'raw': original string
    Examples:
      '5'        -> {'values': [5.0], 'per_meter': False}
      '7/9W'     -> {'values': [7.0, 9.0], 'per_meter': False}
      '10W/M'    -> {'values': [10.0], 'per_meter': True}
      '15/20/25/30/35/40W' -> {'values': [15,20,25,30,35,40], 'per_meter': False}
    """
    if raw is None:
        return {"values": [], "per_meter": False, "raw": None}
    s = str(raw).strip().upper()
    per_meter = "W/M" in s or "/M" in s
    # Remove unit suffixes
    s = re.sub(r"[WwVv]/[Mm]", "", s)
    s = re.sub(r"[Ww]$", "", s)
    s = s.strip()
    # Handle T8-style codes
    if not re.search(r"\d", s):
        return {"values": [], "per_meter": per_meter, "raw": str(raw)}
    # Split on / for multi-wattage options
    parts = re.split(r"[/,]", s)
    values = []
    for p in parts:
        p = p.strip()
        # Handle range like (7/9) already split
        p = p.strip("()")
        try:
            values.append(float(p))
        except ValueError:
            # Try extracting number
            m = re.search(r"[\d.]+", p)
            if m:
                values.append(float(m.group()))
    return {"values": sorted(values), "per_meter": per_meter, "raw": str(raw)}


def parse_lumens(raw: Optional[str]) -> dict:
    """
    Parse lumens field.
    Returns dict with:
      - 'values': list of float lumen values
      - 'per_meter': bool
      - 'per_watt': bool
      - 'raw': original string
    """
    if raw is None:
        return {"values": [], "per_meter": False, "per_watt": False, "raw": None}
    s = str(raw).strip().upper()
    per_meter = "LM/M" in s or "/M" in s
    per_watt = "LM/W" in s or "/W" in s
    # Remove unit suffixes
    s = re.sub(r"LM/[MW]", "", s, flags=re.IGNORECASE)
    s = re.sub(r"LM$", "", s, flags=re.IGNORECASE)
    s = s.strip()
    parts = re.split(r"[/,]", s)
    values = []
    for p in parts:
        p = p.strip()
        try:
            values.append(float(p))
        except ValueError:
            m = re.search(r"[\d.]+", p)
            if m:
                values.append(float(m.group()))
    return {"values": sorted(values), "per_meter": per_meter, "per_watt": per_watt, "raw": str(raw)}


def parse_cct(raw: Optional[str]) -> dict:
    """
    Parse color temperature field.
    Returns dict with:
      - 'values': list of int CCT values in Kelvin
      - 'selectable': bool (supports multiple CCTs)
      - 'rgb': bool
      - 'raw': original string
    """
    if raw is None:
        return {"values": [], "selectable": False, "rgb": False, "raw": None}
    s = str(raw).strip()
    if s.upper() == "SELECTABLE":
        # Common selectable range: 3000/4000/6500K
        return {"values": [3000, 4000, 6500], "selectable": True, "rgb": False, "raw": s}
    if s.upper() == "RGB":
        return {"values": [], "selectable": False, "rgb": True, "raw": s}
    # Extract numeric K values
    s_clean = s.upper().replace("K", "")
    parts = re.split(r"[/,]", s_clean)
    values = []
    for p in parts:
        p = p.strip()
        try:
            values.append(int(float(p)))
        except ValueError:
            m = re.search(r"\d+", p)
            if m:
                values.append(int(m.group()))
    return {"values": sorted(values), "selectable": len(values) > 1, "rgb": False, "raw": s}


def parse_float(raw) -> Optional[float]:
    """Safely parse a numeric field to float."""
    if raw is None:
        return None
    try:
        return float(raw)
    except (ValueError, TypeError):
        m = re.search(r"[\d.]+", str(raw))
        return float(m.group()) if m else None


def normalize_voltage(raw: Optional[str]) -> Optional[str]:
    """Map voltage to canonical form."""
    if raw is None:
        return None
    s = str(raw).strip().upper()
    if "24V" in s:
        return "24VDC"
    if "220-240" in s:
        return "220-240VAC"
    if "220V" in s:
        return "220-240VAC"
    if "120-277" in s:
        return "120-277VAC"
    if "CONSTANT" in s:
        return "Constant Current"
    return str(raw).strip()


def normalize_dimming(raw: Optional[str]) -> Optional[str]:
    """Map dimming to canonical form."""
    if raw is None:
        return None
    s = str(raw).strip().upper()
    if "DALI" in s:
        return "DALI"
    if "0-10" in s or "0–10" in s:
        return "0-10V"
    if "PHASE" in s or "TRIAC" in s:
        return "Phase Cut"
    if "DMX" in s:
        return "DMX512"
    if "NON" in s:
        return "Non-Dimmable"
    return str(raw).strip()


def normalize_mounting(raw: Optional[str]) -> Optional[str]:
    """Map mounting to canonical form."""
    if raw is None:
        return None
    s = str(raw).strip()
    mapping = {
        "Surface Mounted": "Surface",
        "Wall/Ceiling": "Surface",
    }
    return mapping.get(s, s)


def normalize_environment(raw: Optional[str]) -> Optional[str]:
    """Map environment to canonical form."""
    if raw is None:
        return None
    s = str(raw).strip()
    mapping = {
        "Indoor Dry": "Indoor Dry",
        "Protected Indoor": "Protected Indoor",
        "Damp Location": "Damp Location",
        "Outdoor/Wet": "Outdoor/Wet",
    }
    return mapping.get(s, s)


# Environment implies minimum IP
ENVIRONMENT_MIN_IP = {
    "Indoor Dry": 20,
    "Protected Indoor": 20,
    "Damp Location": 44,
    "Outdoor/Wet": 65,
}


# ---------------------------------------------------------------------------
# Main loader
# ---------------------------------------------------------------------------

def load_catalog(path: Optional[Path] = None) -> list[dict]:
    """
    Load and normalize the product catalog from Excel.
    Returns a list of product dicts with canonical fields.
    """
    path = path or CATALOG_PATH
    wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    ws = wb[SHEET_NAME]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()

    if not rows:
        return []

    headers = list(rows[0])
    products = []

    for row_vals in rows[1:]:
        raw = dict(zip(headers, row_vals))

        product = {
            # Identity
            "sku": str(raw.get("SKU / Order Code") or "").strip(),
            "product_type": str(raw.get("Product Type") or "").strip() or None,
            "series": str(raw.get("Series/Model") or "").strip() or None,
            "original_category": str(raw.get("Original Category") or "").strip() or None,

            # Categorical
            "shape": str(raw.get("Shape") or "").strip() or None,
            "mounting": normalize_mounting(raw.get("Mounting")),
            "voltage": normalize_voltage(raw.get("Voltage")),
            "dimming": normalize_dimming(raw.get("Dimming")),
            "ip_rating": parse_ip_number(raw.get("IP Rating")),
            "ip_rating_raw": str(raw.get("IP Rating") or "").strip() or None,
            "led_type": str(raw.get("LED Type") or "").strip() or None,
            "driver_brand": str(raw.get("Driver Brand") or "").strip() or None,
            "driver_origin": str(raw.get("Driver Origin") or "").strip() or None,
            "emergency": str(raw.get("Emergency") or "").strip().lower() == "yes",
            "environment": normalize_environment(raw.get("Environment")),

            # Dimensions (mm)
            "cutout_mm": parse_float(raw.get("Cutout (mm)")),
            "width_mm": parse_float(raw.get("Width (mm)")),
            "height_mm": parse_float(raw.get("Height (mm)")),
            "diameter_mm": parse_float(raw.get("Diameter (mm)")),
            "length_mm": parse_float(raw.get("Length (mm)")),
            "size_in": parse_float(raw.get("Size (in)")),

            # Performance (parsed)
            "wattage": parse_wattage(raw.get("Wattage")),
            "lumens": parse_lumens(raw.get("Lumens")),
            "cct": parse_cct(raw.get("Color Temp")),

            # Price
            "price": parse_float(raw.get("Price (SAR)")),

            # Notes
            "notes": str(raw.get("Notes") or "").strip() or None,
        }

        # Post-process: infer width/height from size_in for panels/linears
        # Size codes like 6060 = 600x600mm, 60120 = 600x1200mm, 30120 = 300x1200mm
        if product["width_mm"] is None and product["size_in"] is not None:
            size_val = product["size_in"]
            if size_val == 6060 or size_val == 60609:
                product["width_mm"] = 600.0
                product["height_mm"] = product["height_mm"] or 600.0
            elif size_val == 60120:
                product["width_mm"] = 600.0
                product["length_mm"] = product["length_mm"] or 1200.0
            elif size_val == 30120:
                product["width_mm"] = 300.0
                product["length_mm"] = product["length_mm"] or 1200.0

        # Skip rows with no SKU
        if product["sku"]:
            products.append(product)

    return products


def load_accessories(path: Optional[Path] = None) -> list[dict]:
    """Load the accessories sheet."""
    path = path or CATALOG_PATH
    wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    ws = wb["Accessories"]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()

    if not rows:
        return []

    headers = list(rows[0])
    accessories = []
    for row_vals in rows[1:]:
        raw = dict(zip(headers, row_vals))
        accessories.append({
            "accessory": str(raw.get("Accessory") or "").strip(),
            "for_category": str(raw.get("For Category") or "").strip(),
            "price": parse_float(raw.get("Price (SAR)")),
            "notes": str(raw.get("Notes") or "").strip() or None,
        })
    return accessories


def get_catalog_options(products: list[dict]) -> dict:
    """
    Extract all unique values for each categorical field,
    for populating frontend dropdowns.
    """
    options = {
        "product_type": sorted(set(p["product_type"] for p in products if p["product_type"])),
        "shape": sorted(set(p["shape"] for p in products if p["shape"])),
        "mounting": sorted(set(p["mounting"] for p in products if p["mounting"])),
        "voltage": sorted(set(p["voltage"] for p in products if p["voltage"])),
        "dimming": sorted(set(p["dimming"] for p in products if p["dimming"])),
        "ip_rating": sorted(set(p["ip_rating"] for p in products if p["ip_rating"] is not None)),
        "led_type": sorted(set(p["led_type"] for p in products if p["led_type"])),
        "driver_brand": sorted(set(p["driver_brand"] for p in products if p["driver_brand"])),
        "driver_origin": sorted(set(p["driver_origin"] for p in products if p["driver_origin"])),
        "environment": sorted(set(p["environment"] for p in products if p["environment"])),
        "cct_values": sorted(set(
            v for p in products for v in p["cct"]["values"]
        )),
    }
    return options
