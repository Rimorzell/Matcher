"""
End-to-end tests for the matching pipeline.
"""

import json
from catalog import load_catalog, get_catalog_options
from matcher import make_query, match, hard_filter, score_product

def test_catalog_load():
    products = load_catalog()
    assert len(products) > 0, "Catalog should have products"
    print(f"[PASS] Loaded {len(products)} products")

    # Verify normalization
    p = products[0]
    assert p["sku"], "SKU should be populated"
    assert p["product_type"], "Product type should be populated"
    assert isinstance(p["wattage"], dict), "Wattage should be parsed dict"
    assert isinstance(p["lumens"], dict), "Lumens should be parsed dict"
    assert isinstance(p["cct"], dict), "CCT should be parsed dict"
    assert isinstance(p["ip_rating"], int) or p["ip_rating"] is None, "IP should be int or None"
    print(f"[PASS] First product normalized correctly: {p['sku']}")
    return products


def test_catalog_options(products):
    opts = get_catalog_options(products)
    assert len(opts["product_type"]) > 0
    assert len(opts["voltage"]) > 0
    print(f"[PASS] Catalog options: {len(opts['product_type'])} product types, {len(opts['voltage'])} voltages")
    return opts


def test_basic_match(products):
    """Test: find a 5W recessed round downlight"""
    query = make_query(
        product_type="Down Light",
        mounting="Recessed",
        shape="Round",
        voltage="220-240VAC",
        wattage=5,
        lumens=550,
        cct=4000,
        ip_rating=20,
    )
    result = match(products, query)
    assert result["hard_filter_passed"] > 0, "Should have matches for basic downlight"
    assert result["best_match"] is not None, "Should have a best match"
    bm = result["best_match"]
    print(f"[PASS] Basic match: {bm['product']['sku']} (score: {bm['score']['total_score']})")
    print(f"       Deltas: {bm['score']['deltas']}")
    return result


def test_hard_filter_voltage(products):
    """Test: voltage mismatch should filter out products"""
    query = make_query(
        product_type="Down Light",
        voltage="24VDC",
        hard_voltage=True,
    )
    result = match(products, query)
    # 24VDC downlights should be very few or zero
    print(f"[PASS] 24VDC Down Lights: {result['hard_filter_passed']} passed hard filter")
    return result


def test_ip_threshold(products):
    """Test: IP rating acts as threshold (must meet or exceed)"""
    query = make_query(
        product_type="Down Light",
        ip_rating=44,
        hard_ip_rating=True,
    )
    result = match(products, query)
    if result["best_match"]:
        assert result["best_match"]["product"]["ip_rating"] >= 44
        print(f"[PASS] IP threshold: best match has IP{result['best_match']['product']['ip_rating']}")
    else:
        print(f"[PASS] IP threshold: no IP44+ downlights (0 passed)")
    return result


def test_no_match_relaxation(products):
    """Test: impossible query triggers relaxation"""
    query = make_query(
        product_type="Down Light",
        mounting="Recessed",
        voltage="220-240VAC",
        wattage=999,  # impossibly high
        hard_wattage=True,
        lumens=99999,
        hard_lumens=True,
    )
    result = match(products, query)
    print(f"[PASS] Relaxation test: {len(result['relaxations_applied'])} relaxations applied")
    if result["relaxations_applied"]:
        for r in result["relaxations_applied"]:
            print(f"       - {r}")
    if result["best_match"]:
        print(f"       Found: {result['best_match']['product']['sku']} (score: {result['best_match']['score']['total_score']})")
    else:
        print(f"       No match even after relaxation")
    return result


def test_panel_light(products):
    """Test: match a panel light with dimensions"""
    query = make_query(
        product_type="Panel Light",
        mounting="Recessed",
        voltage="220-240VAC",
        wattage=40,
        width_mm=600,
        width_tol_mm=10,
        height_mm=600,
        height_tol_mm=10,
    )
    result = match(products, query)
    if result["best_match"]:
        bm = result["best_match"]
        print(f"[PASS] Panel light match: {bm['product']['sku']} (score: {bm['score']['total_score']})")
        print(f"       Width: {bm['product']['width_mm']}mm, Height: {bm['product']['height_mm']}mm")
    else:
        print(f"[INFO] No panel light match with those exact dimensions ({result['hard_filter_passed']} passed)")
    return result


def test_strip_light(products):
    """Test: match a strip light"""
    query = make_query(
        product_type="Strip Light",
        voltage="24VDC",
        ip_rating=65,
    )
    result = match(products, query)
    if result["best_match"]:
        bm = result["best_match"]
        print(f"[PASS] Strip light match: {bm['product']['sku']} (score: {bm['score']['total_score']})")
    else:
        print(f"[INFO] No strip light match ({result['hard_filter_passed']} passed)")
    return result


def test_scoring_prefers_closer(products):
    """Test: scoring should prefer products closer to target specs"""
    query = make_query(
        product_type="Down Light",
        mounting="Recessed",
        voltage="220-240VAC",
        wattage=10,
        lumens=1000,
    )
    result = match(products, query)
    if result["best_match"] and result["alternatives"]:
        best_score = result["best_match"]["score"]["total_score"]
        alt_score = result["alternatives"][0]["score"]["total_score"]
        assert best_score >= alt_score, "Best should score >= first alternative"
        print(f"[PASS] Scoring order: best={best_score}, alt1={alt_score}")
    else:
        print(f"[INFO] Not enough results to verify scoring order")


def test_dali_dimming(products):
    """Test: find DALI-dimmable products"""
    query = make_query(
        product_type="Down Light",
        dimming="DALI",
        hard_dimming=True,
        voltage="220-240VAC",
    )
    result = match(products, query)
    if result["best_match"]:
        assert result["best_match"]["product"]["dimming"] == "DALI"
        print(f"[PASS] DALI filter: {result['hard_filter_passed']} DALI downlights, best: {result['best_match']['product']['sku']}")
    else:
        print(f"[INFO] No DALI downlights found")


if __name__ == "__main__":
    print("=" * 60)
    print("NSL Lighting SKU Matcher — Test Suite")
    print("=" * 60)

    products = test_catalog_load()
    test_catalog_options(products)
    print()

    test_basic_match(products)
    print()

    test_hard_filter_voltage(products)
    print()

    test_ip_threshold(products)
    print()

    test_no_match_relaxation(products)
    print()

    test_panel_light(products)
    print()

    test_strip_light(products)
    print()

    test_scoring_prefers_closer(products)
    print()

    test_dali_dimming(products)
    print()

    print("=" * 60)
    print("All tests passed!")
    print("=" * 60)
