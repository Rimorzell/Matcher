"""
Flask application for the Lighting SKU Matcher.
Serves the web UI and API endpoints.
"""

import json
import uuid
from flask import Flask, request, jsonify, send_from_directory
from catalog import load_catalog, load_accessories, get_catalog_options
from matcher import make_query, match
from logger import log_query, get_query_logs, generate_gap_report

app = Flask(__name__, static_folder="static")

# ---------------------------------------------------------------------------
# Load catalog once at startup
# ---------------------------------------------------------------------------
PRODUCTS = load_catalog()
ACCESSORIES = load_accessories()
CATALOG_OPTIONS = get_catalog_options(PRODUCTS)

print(f"Loaded {len(PRODUCTS)} products, {len(ACCESSORIES)} accessories")

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/static/<path:filename>")
def static_files(filename):
    return send_from_directory("static", filename)


@app.route("/api/catalog/options", methods=["GET"])
def api_catalog_options():
    """Return all unique values for dropdown fields."""
    return jsonify(CATALOG_OPTIONS)


@app.route("/api/catalog/products", methods=["GET"])
def api_catalog_products():
    """Return full product list (for admin/debug)."""
    return jsonify({"count": len(PRODUCTS), "products": PRODUCTS})


@app.route("/api/match", methods=["POST"])
def api_match():
    """
    Run the matching pipeline.
    Expects JSON body with query parameters.
    """
    data = request.get_json(force=True)
    request_id = str(uuid.uuid4())[:8]

    # Build query from request data
    def _get(key, default=None, cast=None):
        val = data.get(key, default)
        if val is None or val == "" or val == "any":
            return default
        if cast:
            try:
                return cast(val)
            except (ValueError, TypeError):
                return default
        return val

    query = make_query(
        # Categorical
        product_type=_get("product_type"),
        mounting=_get("mounting"),
        shape=_get("shape"),
        voltage=_get("voltage"),
        dimming=_get("dimming"),
        led_type=_get("led_type"),
        environment=_get("environment"),
        emergency=_get("emergency", cast=lambda v: str(v).lower() in ("true", "yes", "1")),
        driver_brand=_get("driver_brand"),
        driver_origin=_get("driver_origin"),
        # Numeric
        wattage=_get("wattage", cast=float),
        lumens=_get("lumens", cast=float),
        cct=_get("cct", cast=int),
        ip_rating=_get("ip_rating", cast=int),
        cutout_mm=_get("cutout_mm", cast=float),
        width_mm=_get("width_mm", cast=float),
        height_mm=_get("height_mm", cast=float),
        diameter_mm=_get("diameter_mm", cast=float),
        length_mm=_get("length_mm", cast=float),
        price_max=_get("price_max", cast=float),
        # Tolerances
        wattage_tol_pct=_get("wattage_tol_pct", 0.10, float),
        lumens_tol_pct=_get("lumens_tol_pct", 0.10, float),
        cct_tol_abs=_get("cct_tol_abs", 200, float),
        cutout_tol_mm=_get("cutout_tol_mm", 2.0, float),
        width_tol_mm=_get("width_tol_mm", 5.0, float),
        height_tol_mm=_get("height_tol_mm", 5.0, float),
        diameter_tol_mm=_get("diameter_tol_mm", 5.0, float),
        length_tol_mm=_get("length_tol_mm", 10.0, float),
        # Hard/soft flags
        hard_product_type=_get("hard_product_type", True, lambda v: str(v).lower() in ("true", "1")),
        hard_mounting=_get("hard_mounting", True, lambda v: str(v).lower() in ("true", "1")),
        hard_shape=_get("hard_shape", False, lambda v: str(v).lower() in ("true", "1")),
        hard_voltage=_get("hard_voltage", True, lambda v: str(v).lower() in ("true", "1")),
        hard_dimming=_get("hard_dimming", False, lambda v: str(v).lower() in ("true", "1")),
        hard_led_type=_get("hard_led_type", False, lambda v: str(v).lower() in ("true", "1")),
        hard_environment=_get("hard_environment", False, lambda v: str(v).lower() in ("true", "1")),
        hard_emergency=_get("hard_emergency", False, lambda v: str(v).lower() in ("true", "1")),
        hard_driver_brand=_get("hard_driver_brand", False, lambda v: str(v).lower() in ("true", "1")),
        hard_driver_origin=_get("hard_driver_origin", False, lambda v: str(v).lower() in ("true", "1")),
        hard_wattage=_get("hard_wattage", False, lambda v: str(v).lower() in ("true", "1")),
        hard_lumens=_get("hard_lumens", False, lambda v: str(v).lower() in ("true", "1")),
        hard_cct=_get("hard_cct", False, lambda v: str(v).lower() in ("true", "1")),
        hard_ip_rating=_get("hard_ip_rating", True, lambda v: str(v).lower() in ("true", "1")),
        hard_cutout=_get("hard_cutout", False, lambda v: str(v).lower() in ("true", "1")),
        hard_width=_get("hard_width", False, lambda v: str(v).lower() in ("true", "1")),
        hard_height=_get("hard_height", False, lambda v: str(v).lower() in ("true", "1")),
        hard_diameter=_get("hard_diameter", False, lambda v: str(v).lower() in ("true", "1")),
        hard_length=_get("hard_length", False, lambda v: str(v).lower() in ("true", "1")),
        hard_price=_get("hard_price", False, lambda v: str(v).lower() in ("true", "1")),
        # Weight overrides
        weights=_get("weights"),
        prefer_cheapest=_get("prefer_cheapest", False, lambda v: str(v).lower() in ("true", "1")),
    )

    # Run matching
    result = match(PRODUCTS, query)

    # Log query
    log_query(query, result, request_id)

    # Format response
    def _format_product_result(pr):
        if pr is None:
            return None
        return {
            "sku": pr["product"]["sku"],
            "product_type": pr["product"]["product_type"],
            "series": pr["product"]["series"],
            "shape": pr["product"]["shape"],
            "mounting": pr["product"]["mounting"],
            "voltage": pr["product"]["voltage"],
            "dimming": pr["product"]["dimming"],
            "ip_rating": pr["product"]["ip_rating"],
            "ip_rating_raw": pr["product"]["ip_rating_raw"],
            "environment": pr["product"]["environment"],
            "led_type": pr["product"]["led_type"],
            "driver_brand": pr["product"]["driver_brand"],
            "driver_origin": pr["product"]["driver_origin"],
            "emergency": pr["product"]["emergency"],
            "wattage": pr["product"]["wattage"],
            "lumens": pr["product"]["lumens"],
            "cct": pr["product"]["cct"],
            "cutout_mm": pr["product"]["cutout_mm"],
            "width_mm": pr["product"]["width_mm"],
            "height_mm": pr["product"]["height_mm"],
            "diameter_mm": pr["product"]["diameter_mm"],
            "length_mm": pr["product"]["length_mm"],
            "price": pr["product"]["price"],
            "score": pr["score"]["total_score"],
            "penalties": pr["score"]["penalties"],
            "deltas": pr["score"]["deltas"],
        }

    response = {
        "request_id": request_id,
        "total_candidates": result["total_candidates"],
        "hard_filter_passed": result["hard_filter_passed"],
        "relaxations_applied": result["relaxations_applied"],
        "best_match": _format_product_result(result["best_match"]),
        "alternatives": [_format_product_result(a) for a in result["alternatives"]],
    }

    return jsonify(response)


@app.route("/api/logs", methods=["GET"])
def api_logs():
    """Return recent query logs."""
    limit = request.args.get("limit", 50, type=int)
    logs = get_query_logs(limit=limit)
    return jsonify({"count": len(logs), "logs": logs})


@app.route("/api/gap-report", methods=["GET"])
def api_gap_report():
    """Generate and return gap analysis report."""
    report = generate_gap_report()
    return jsonify(report)


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
