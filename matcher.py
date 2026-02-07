"""
Two-stage matching engine for lighting SKU selection.

Stage A: Hard filter (compatibility gate) — eliminates incompatible products.
Stage B: Scoring (weighted ranking) — ranks remaining products by closeness of fit.

Includes controlled relaxation ladder when Stage A returns zero results.
"""

from typing import Optional
from catalog import ENVIRONMENT_MIN_IP

# ---------------------------------------------------------------------------
# Default weights for scoring (Stage B)
# ---------------------------------------------------------------------------
DEFAULT_WEIGHTS = {
    "wattage": 0.12,
    "lumens": 0.18,
    "cct": 0.12,
    "cutout": 0.15,
    "width": 0.08,
    "height": 0.06,
    "diameter": 0.08,
    "length": 0.04,
    "price": 0.05,
    "ip_bonus": 0.04,
    "dimming": 0.04,
    "shape": 0.02,
    "led_type": 0.02,
}

# ---------------------------------------------------------------------------
# Query structure
# ---------------------------------------------------------------------------

def make_query(
    # Categorical (exact match)
    product_type: Optional[str] = None,
    mounting: Optional[str] = None,
    shape: Optional[str] = None,
    voltage: Optional[str] = None,
    dimming: Optional[str] = None,
    led_type: Optional[str] = None,
    environment: Optional[str] = None,
    emergency: Optional[bool] = None,
    driver_brand: Optional[str] = None,
    driver_origin: Optional[str] = None,
    # Numeric targets
    wattage: Optional[float] = None,
    lumens: Optional[float] = None,
    cct: Optional[int] = None,
    ip_rating: Optional[int] = None,
    cutout_mm: Optional[float] = None,
    width_mm: Optional[float] = None,
    height_mm: Optional[float] = None,
    diameter_mm: Optional[float] = None,
    length_mm: Optional[float] = None,
    price_max: Optional[float] = None,
    # Tolerances (as fraction for %, or absolute mm/K)
    wattage_tol_pct: float = 0.10,
    lumens_tol_pct: float = 0.10,
    cct_tol_abs: float = 200,  # ±K
    cutout_tol_mm: float = 2.0,
    width_tol_mm: float = 5.0,
    height_tol_mm: float = 5.0,
    diameter_tol_mm: float = 5.0,
    length_tol_mm: float = 10.0,
    # Hard/soft flags per field (True = hard constraint)
    hard_product_type: bool = True,
    hard_mounting: bool = True,
    hard_shape: bool = False,
    hard_voltage: bool = True,
    hard_dimming: bool = False,
    hard_led_type: bool = False,
    hard_environment: bool = False,
    hard_emergency: bool = False,
    hard_driver_brand: bool = False,
    hard_driver_origin: bool = False,
    hard_wattage: bool = False,
    hard_lumens: bool = False,
    hard_cct: bool = False,
    hard_ip_rating: bool = True,
    hard_cutout: bool = False,
    hard_width: bool = False,
    hard_height: bool = False,
    hard_diameter: bool = False,
    hard_length: bool = False,
    hard_price: bool = False,
    # Weight overrides
    weights: Optional[dict] = None,
    # Scoring mode
    prefer_cheapest: bool = False,
) -> dict:
    """Build a structured query dict."""
    return {
        "categorical": {
            "product_type": product_type,
            "mounting": mounting,
            "shape": shape,
            "voltage": voltage,
            "dimming": dimming,
            "led_type": led_type,
            "environment": environment,
            "emergency": emergency,
            "driver_brand": driver_brand,
            "driver_origin": driver_origin,
        },
        "numeric": {
            "wattage": wattage,
            "lumens": lumens,
            "cct": cct,
            "ip_rating": ip_rating,
            "cutout_mm": cutout_mm,
            "width_mm": width_mm,
            "height_mm": height_mm,
            "diameter_mm": diameter_mm,
            "length_mm": length_mm,
            "price_max": price_max,
        },
        "tolerances": {
            "wattage_tol_pct": wattage_tol_pct,
            "lumens_tol_pct": lumens_tol_pct,
            "cct_tol_abs": cct_tol_abs,
            "cutout_tol_mm": cutout_tol_mm,
            "width_tol_mm": width_tol_mm,
            "height_tol_mm": height_tol_mm,
            "diameter_tol_mm": diameter_tol_mm,
            "length_tol_mm": length_tol_mm,
        },
        "hard": {
            "product_type": hard_product_type,
            "mounting": hard_mounting,
            "shape": hard_shape,
            "voltage": hard_voltage,
            "dimming": hard_dimming,
            "led_type": hard_led_type,
            "environment": hard_environment,
            "emergency": hard_emergency,
            "driver_brand": hard_driver_brand,
            "driver_origin": hard_driver_origin,
            "wattage": hard_wattage,
            "lumens": hard_lumens,
            "cct": hard_cct,
            "ip_rating": hard_ip_rating,
            "cutout": hard_cutout,
            "width": hard_width,
            "height": hard_height,
            "diameter": hard_diameter,
            "length": hard_length,
            "price": hard_price,
        },
        "weights": weights or DEFAULT_WEIGHTS.copy(),
        "prefer_cheapest": prefer_cheapest,
    }


# ---------------------------------------------------------------------------
# Stage A: Hard filter
# ---------------------------------------------------------------------------

# Safety-critical constraints that are NEVER relaxed
NEVER_RELAX = {"product_type", "mounting", "voltage", "ip_rating"}


def _check_categorical(product: dict, field: str, required_val) -> bool:
    """Check if product's categorical field matches the required value."""
    if required_val is None:
        return True
    product_val = product.get(field)
    if product_val is None:
        return False
    if isinstance(required_val, bool):
        return product_val == required_val
    return str(product_val).strip().lower() == str(required_val).strip().lower()


def _check_ip_threshold(product: dict, required_ip: Optional[int]) -> bool:
    """IP rating is a threshold: product must meet or exceed required."""
    if required_ip is None:
        return True
    product_ip = product.get("ip_rating")
    if product_ip is None:
        return False
    return product_ip >= required_ip


def _check_environment_ip(product: dict, required_env: Optional[str]) -> bool:
    """If environment is specified, product IP must meet minimum for that environment."""
    if required_env is None:
        return True
    min_ip = ENVIRONMENT_MIN_IP.get(required_env, 0)
    product_ip = product.get("ip_rating")
    if product_ip is None:
        return min_ip == 0
    return product_ip >= min_ip


def _check_numeric_tolerance(product_val, required_val: Optional[float],
                              tolerance: float, is_pct: bool) -> bool:
    """Check if a numeric value is within tolerance."""
    if required_val is None:
        return True
    if product_val is None:
        return False
    if is_pct:
        margin = abs(required_val * tolerance)
    else:
        margin = tolerance
    return (required_val - margin) <= product_val <= (required_val + margin)


def _check_wattage_tolerance(product: dict, required_wattage: Optional[float],
                              tol_pct: float) -> bool:
    """Check wattage considering multi-value products."""
    if required_wattage is None:
        return True
    watt_data = product.get("wattage", {})
    values = watt_data.get("values", [])
    if not values:
        return False
    margin = abs(required_wattage * tol_pct)
    lo = required_wattage - margin
    hi = required_wattage + margin
    # Any of the product's wattage options within range
    return any(lo <= v <= hi for v in values)


def _check_lumens_tolerance(product: dict, required_lumens: Optional[float],
                             tol_pct: float) -> bool:
    """Check lumens considering multi-value products."""
    if required_lumens is None:
        return True
    lum_data = product.get("lumens", {})
    values = lum_data.get("values", [])
    if not values:
        return False
    margin = abs(required_lumens * tol_pct)
    lo = required_lumens - margin
    hi = required_lumens + margin
    return any(lo <= v <= hi for v in values)


def _check_cct_tolerance(product: dict, required_cct: Optional[int],
                          tol_abs: float) -> bool:
    """Check CCT considering selectable/multi-value products."""
    if required_cct is None:
        return True
    cct_data = product.get("cct", {})
    values = cct_data.get("values", [])
    if not values:
        return False
    lo = required_cct - tol_abs
    hi = required_cct + tol_abs
    return any(lo <= v <= hi for v in values)


def _check_dimension_tolerance(product: dict, dim_field: str,
                                required_val: Optional[float],
                                tol_mm: float) -> bool:
    """Check a dimension field within mm tolerance."""
    if required_val is None:
        return True
    product_val = product.get(dim_field)
    if product_val is None:
        return False
    return (required_val - tol_mm) <= product_val <= (required_val + tol_mm)


def hard_filter(products: list[dict], query: dict) -> tuple[list[dict], list[dict]]:
    """
    Stage A: Apply hard constraints. Returns (passed, failed_with_reasons).
    Each failed item is a dict with 'product' and 'reasons' keys.
    """
    cat = query["categorical"]
    num = query["numeric"]
    tol = query["tolerances"]
    hard = query["hard"]
    passed = []
    failed = []

    for product in products:
        reasons = []

        # --- Categorical hard checks ---
        cat_checks = [
            ("product_type", "product_type"),
            ("mounting", "mounting"),
            ("shape", "shape"),
            ("voltage", "voltage"),
            ("dimming", "dimming"),
            ("led_type", "led_type"),
            ("emergency", "emergency"),
            ("driver_brand", "driver_brand"),
            ("driver_origin", "driver_origin"),
        ]
        for field, product_field in cat_checks:
            if cat.get(field) is not None and hard.get(field, False):
                if not _check_categorical(product, product_field, cat[field]):
                    reasons.append(f"{field}_mismatch")

        # --- IP rating threshold (always hard if specified) ---
        if num.get("ip_rating") is not None and hard.get("ip_rating", True):
            if not _check_ip_threshold(product, num["ip_rating"]):
                reasons.append("ip_below_required")

        # --- Environment implies minimum IP ---
        if cat.get("environment") is not None and hard.get("environment", False):
            if not _check_environment_ip(product, cat["environment"]):
                reasons.append("ip_below_environment_min")

        # --- Numeric hard checks with tolerance ---
        if num.get("wattage") is not None and hard.get("wattage", False):
            if not _check_wattage_tolerance(product, num["wattage"],
                                             tol["wattage_tol_pct"]):
                reasons.append("wattage_out_of_range")

        if num.get("lumens") is not None and hard.get("lumens", False):
            if not _check_lumens_tolerance(product, num["lumens"],
                                            tol["lumens_tol_pct"]):
                reasons.append("lumens_out_of_range")

        if num.get("cct") is not None and hard.get("cct", False):
            if not _check_cct_tolerance(product, num["cct"],
                                         tol["cct_tol_abs"]):
                reasons.append("cct_out_of_range")

        # --- Dimension hard checks ---
        dim_checks = [
            ("cutout", "cutout_mm", "cutout_tol_mm"),
            ("width", "width_mm", "width_tol_mm"),
            ("height", "height_mm", "height_tol_mm"),
            ("diameter", "diameter_mm", "diameter_tol_mm"),
            ("length", "length_mm", "length_tol_mm"),
        ]
        for hard_key, dim_field, tol_key in dim_checks:
            if num.get(dim_field) is not None and hard.get(hard_key, False):
                if not _check_dimension_tolerance(product, dim_field,
                                                   num[dim_field], tol[tol_key]):
                    reasons.append(f"{hard_key}_out_of_range")

        # --- Price hard check ---
        if num.get("price_max") is not None and hard.get("price", False):
            if product.get("price") is not None and product["price"] > num["price_max"]:
                reasons.append("price_exceeds_max")

        if reasons:
            failed.append({"product": product, "reasons": reasons})
        else:
            passed.append(product)

    return passed, failed


# ---------------------------------------------------------------------------
# Stage B: Scoring
# ---------------------------------------------------------------------------

def _closest_value(values: list, target: float) -> Optional[float]:
    """Find the value in a list closest to the target."""
    if not values:
        return None
    return min(values, key=lambda v: abs(v - target))


def _numeric_penalty(product_val: Optional[float], target: Optional[float],
                      target_range: float, asymmetric: str = "none") -> float:
    """
    Compute a 0–1 penalty for how far product_val is from target.
    0 = perfect match, 1 = maximally bad.
    asymmetric: 'none', 'low_worse' (too-low penalized more), 'high_worse' (too-high penalized more)
    """
    if target is None or product_val is None:
        return 0.0
    if target_range == 0:
        return 0.0 if product_val == target else 1.0
    delta = product_val - target
    normalized = abs(delta) / target_range
    if asymmetric == "low_worse" and delta < 0:
        normalized *= 1.5
    elif asymmetric == "high_worse" and delta > 0:
        normalized *= 1.5
    return min(normalized, 1.0)


def score_product(product: dict, query: dict) -> dict:
    """
    Score a single product against the query. Returns a dict with:
      - 'total_score': 0–100 (higher is better)
      - 'penalties': per-field breakdown
      - 'deltas': human-readable per-field deltas
    """
    num = query["numeric"]
    cat = query["categorical"]
    tol = query["tolerances"]
    weights = query["weights"]
    penalties = {}
    deltas = {}

    # --- Wattage ---
    if num.get("wattage") is not None:
        watt_vals = product["wattage"].get("values", [])
        if watt_vals:
            closest_w = _closest_value(watt_vals, num["wattage"])
            ref_range = max(num["wattage"] * 0.5, 5)
            penalties["wattage"] = _numeric_penalty(closest_w, num["wattage"], ref_range)
            diff = closest_w - num["wattage"]
            pct = (diff / num["wattage"] * 100) if num["wattage"] else 0
            deltas["wattage"] = f"{closest_w}W ({pct:+.0f}%)" if diff != 0 else f"{closest_w}W (exact)"
        else:
            penalties["wattage"] = 0.8  # missing data penalty
            deltas["wattage"] = "N/A"
    else:
        penalties["wattage"] = 0.0

    # --- Lumens ---
    if num.get("lumens") is not None:
        lum_vals = product["lumens"].get("values", [])
        if lum_vals:
            closest_l = _closest_value(lum_vals, num["lumens"])
            ref_range = max(num["lumens"] * 0.5, 100)
            penalties["lumens"] = _numeric_penalty(closest_l, num["lumens"], ref_range, "low_worse")
            diff = closest_l - num["lumens"]
            pct = (diff / num["lumens"] * 100) if num["lumens"] else 0
            deltas["lumens"] = f"{closest_l}lm ({pct:+.0f}%)" if diff != 0 else f"{closest_l}lm (exact)"
        else:
            penalties["lumens"] = 0.8
            deltas["lumens"] = "N/A"
    else:
        penalties["lumens"] = 0.0

    # --- CCT ---
    if num.get("cct") is not None:
        cct_vals = product["cct"].get("values", [])
        if cct_vals:
            closest_c = _closest_value(cct_vals, num["cct"])
            ref_range = max(num["cct"] * 0.3, 500)
            penalties["cct"] = _numeric_penalty(closest_c, num["cct"], ref_range)
            diff = closest_c - num["cct"]
            deltas["cct"] = f"{closest_c}K ({diff:+d}K)" if diff != 0 else f"{closest_c}K (exact)"
        else:
            penalties["cct"] = 0.8
            deltas["cct"] = "N/A"
    else:
        penalties["cct"] = 0.0

    # --- Dimensions ---
    dim_fields = [
        ("cutout", "cutout_mm", "cutout_tol_mm", "high_worse"),
        ("width", "width_mm", "width_tol_mm", "high_worse"),
        ("height", "height_mm", "height_tol_mm", "high_worse"),
        ("diameter", "diameter_mm", "diameter_tol_mm", "high_worse"),
        ("length", "length_mm", "length_tol_mm", "none"),
    ]
    for score_key, dim_field, tol_key, asym in dim_fields:
        if num.get(dim_field) is not None:
            pv = product.get(dim_field)
            if pv is not None:
                ref_range = max(tol.get(tol_key, 5) * 5, 10)
                penalties[score_key] = _numeric_penalty(pv, num[dim_field], ref_range, asym)
                diff = pv - num[dim_field]
                deltas[score_key] = f"{pv}mm ({diff:+.0f}mm)"
            else:
                penalties[score_key] = 0.5  # missing dimension — moderate penalty
                deltas[score_key] = "N/A"
        else:
            penalties[score_key] = 0.0

    # --- IP bonus (exceeding is good) ---
    if num.get("ip_rating") is not None:
        pip = product.get("ip_rating")
        if pip is not None:
            excess = pip - num["ip_rating"]
            # No penalty for exceeding, small penalty for exact (no bonus needed)
            penalties["ip_bonus"] = 0.0
            if excess > 0:
                deltas["ip_bonus"] = f"IP{pip} exceeds IP{num['ip_rating']}"
            else:
                deltas["ip_bonus"] = f"IP{pip} (meets requirement)"
        else:
            penalties["ip_bonus"] = 0.5
            deltas["ip_bonus"] = "N/A"
    else:
        penalties["ip_bonus"] = 0.0

    # --- Price ---
    if num.get("price_max") is not None:
        pp = product.get("price")
        if pp is not None:
            if pp <= num["price_max"]:
                penalties["price"] = 0.0
                deltas["price"] = f"{pp} SAR (within budget)"
            else:
                overshoot = (pp - num["price_max"]) / max(num["price_max"], 1)
                penalties["price"] = min(overshoot, 1.0)
                deltas["price"] = f"{pp} SAR (+{pp - num['price_max']:.0f} over budget)"
        else:
            penalties["price"] = 0.3
            deltas["price"] = "N/A"
    elif query.get("prefer_cheapest") and product.get("price") is not None:
        # Normalize price as a soft penalty (cheaper = better)
        # Use a reference max of 2000 SAR
        penalties["price"] = min(product["price"] / 2000, 1.0)
        deltas["price"] = f"{product['price']} SAR"
    else:
        penalties["price"] = 0.0

    # --- Soft categorical mismatches (penalty instead of filter) ---
    soft_cat_checks = [
        ("shape", "shape"),
        ("dimming", "dimming"),
        ("led_type", "led_type"),
    ]
    for field, product_field in soft_cat_checks:
        if cat.get(field) is not None:
            if not _check_categorical(product, product_field, cat[field]):
                penalties[field] = 0.8
                deltas[field] = f"{product.get(product_field, 'N/A')} (wanted {cat[field]})"
            else:
                penalties[field] = 0.0
                deltas[field] = f"{product.get(product_field)} (match)"
        else:
            penalties[field] = 0.0

    # --- Compute weighted total ---
    total_penalty = 0.0
    total_weight = 0.0
    for key, weight in weights.items():
        p = penalties.get(key, 0.0)
        total_penalty += p * weight
        total_weight += weight

    if total_weight > 0:
        normalized_penalty = total_penalty / total_weight
    else:
        normalized_penalty = 0.0

    total_score = round((1.0 - normalized_penalty) * 100, 2)

    return {
        "total_score": total_score,
        "penalties": penalties,
        "deltas": deltas,
    }


# ---------------------------------------------------------------------------
# Relaxation ladder
# ---------------------------------------------------------------------------

RELAXATION_STEPS = [
    # Step 1: Widen soft numeric tolerances
    {
        "name": "Widen soft numeric tolerances (lumens ±25%, wattage ±25%, CCT ±500K)",
        "changes": {
            "tolerances": {
                "lumens_tol_pct": 0.25,
                "wattage_tol_pct": 0.25,
                "cct_tol_abs": 500,
            }
        }
    },
    # Step 2: Relax soft categorical
    {
        "name": "Relax soft categorical constraints (shape, LED type, dimming)",
        "changes": {
            "hard": {
                "shape": False,
                "led_type": False,
                "dimming": False,
            },
            "categorical_clear": ["shape", "led_type"],
        }
    },
    # Step 3: Widen dimension tolerances
    {
        "name": "Widen fit tolerances (cutout ±5mm, width ±15mm, height ±15mm, diameter ±15mm)",
        "changes": {
            "tolerances": {
                "cutout_tol_mm": 5.0,
                "width_tol_mm": 15.0,
                "height_tol_mm": 15.0,
                "diameter_tol_mm": 15.0,
                "length_tol_mm": 30.0,
            }
        }
    },
    # Step 4: Widen numeric even further
    {
        "name": "Widen numeric tolerances further (lumens ±50%, wattage ±50%, CCT ±1000K)",
        "changes": {
            "tolerances": {
                "lumens_tol_pct": 0.50,
                "wattage_tol_pct": 0.50,
                "cct_tol_abs": 1000,
            }
        }
    },
    # Step 5: Drop soft hard flags for non-safety fields
    {
        "name": "Relax all non-safety hard constraints to soft",
        "changes": {
            "hard": {
                "shape": False,
                "led_type": False,
                "dimming": False,
                "environment": False,
                "emergency": False,
                "driver_brand": False,
                "driver_origin": False,
                "wattage": False,
                "lumens": False,
                "cct": False,
                "cutout": False,
                "width": False,
                "height": False,
                "diameter": False,
                "length": False,
                "price": False,
            }
        }
    },
]


def _apply_relaxation(query: dict, step: dict) -> dict:
    """Apply a relaxation step to a query (returns a modified copy)."""
    import copy
    q = copy.deepcopy(query)
    changes = step["changes"]
    if "tolerances" in changes:
        for k, v in changes["tolerances"].items():
            q["tolerances"][k] = v
    if "hard" in changes:
        for k, v in changes["hard"].items():
            q["hard"][k] = v
    if "categorical_clear" in changes:
        for field in changes["categorical_clear"]:
            q["categorical"][field] = None
    return q


# ---------------------------------------------------------------------------
# Main matching pipeline
# ---------------------------------------------------------------------------

def match(products: list[dict], query: dict, top_n: int = 4) -> dict:
    """
    Run the full matching pipeline.

    Returns:
        {
            'best_match': product_result or None,
            'alternatives': [product_result, ...],
            'total_candidates': int,
            'hard_filter_passed': int,
            'relaxations_applied': [str, ...],
            'query_used': dict,
        }

    Where product_result is:
        {
            'product': dict,
            'score': dict (from score_product),
            'hard_pass': True,
        }
    """
    relaxations_applied = []
    current_query = query

    # Stage A: Hard filter
    passed, _ = hard_filter(products, current_query)

    # Relaxation ladder if no results
    if not passed:
        for step in RELAXATION_STEPS:
            current_query = _apply_relaxation(current_query, step)
            passed, _ = hard_filter(products, current_query)
            relaxations_applied.append(step["name"])
            if passed:
                break

    if not passed:
        return {
            "best_match": None,
            "alternatives": [],
            "total_candidates": len(products),
            "hard_filter_passed": 0,
            "relaxations_applied": relaxations_applied,
            "query_used": current_query,
        }

    # Stage B: Score and rank
    scored = []
    for product in passed:
        score_result = score_product(product, current_query)
        scored.append({
            "product": product,
            "score": score_result,
            "hard_pass": True,
        })

    # Sort by score descending
    scored.sort(key=lambda x: x["score"]["total_score"], reverse=True)

    best = scored[0] if scored else None
    alternatives = scored[1:top_n] if len(scored) > 1 else []

    return {
        "best_match": best,
        "alternatives": alternatives,
        "total_candidates": len(products),
        "hard_filter_passed": len(passed),
        "relaxations_applied": relaxations_applied,
        "query_used": current_query,
    }
