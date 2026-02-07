# NSL Lighting SKU Matcher

Deterministic matching engine that maps lighting requirements to the best SKU(s) from the NSL product catalog, with explainable results.

## Architecture

```
catalog.py   — Catalog normalization (Excel → canonical units, parsed ranges/variants)
matcher.py   — Two-stage matching engine (hard filter + weighted scoring + relaxation)
logger.py    — Query logging (JSONL) and gap reporting
app.py       — Flask web server (API + static frontend)
static/      — Web UI (structured form with dropdowns, tolerances, hard/soft toggles)
test_matcher.py — End-to-end test suite
```

## Quick Start

```bash
pip install -r requirements.txt
python app.py
# Open http://localhost:5000
```

## How It Works

### Stage A — Hard Filter (Compatibility Gate)
Eliminates products that violate hard constraints:
- Product type, mounting, voltage class (safety-critical, never relaxed)
- IP rating as threshold (must meet or exceed)
- Environment implies minimum IP (outdoor → IP65+)
- Dimensional fit within tolerance

### Stage B — Scoring (Weighted Ranking)
Ranks remaining products by closeness of fit:
- Target specs: minimize deviation (lumens, CCT, wattage) with asymmetric penalties
- Threshold specs: IP/CRI — no penalty if above requirement
- Dimensions: too-large penalized more than too-small
- Per-field configurable weights

### No-Match Handling (Relaxation Ladder)
If Stage A returns zero results, progressively relaxes constraints:
1. Widen soft numeric tolerances (lumens, wattage, CCT)
2. Relax soft categorical (shape, LED type)
3. Widen fit tolerances (dimensions)
4. Drop non-safety hard constraints
5. Never relaxes voltage, mounting, or minimum IP

All relaxations are recorded and displayed in results.

## API

| Endpoint | Method | Description |
|---|---|---|
| `/api/catalog/options` | GET | Dropdown values for all categorical fields |
| `/api/match` | POST | Run matching pipeline (JSON body) |
| `/api/logs` | GET | Recent query logs |
| `/api/gap-report` | GET | Gap analysis (no-match patterns) |

## Catalog

907 products from `NSL_Catalog_Normalized_Clean (1).xlsx`, covering:
- 26 product types (Down Light, Panel, Track, Strip, Linear, etc.)
- 5 dimming types (Non-Dimmable, DALI, 0-10V, Phase Cut, DMX512)
- 9 IP ratings (IP20–IP68)
- 4 voltage classes
