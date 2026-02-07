// ================================================================
// NSL Lighting SKU Matcher — Frontend Logic
// ================================================================

document.addEventListener("DOMContentLoaded", () => {
  loadCatalogOptions();

  document.getElementById("matchForm").addEventListener("submit", handleSubmit);
  document.getElementById("showLogs").addEventListener("click", handleShowLogs);
  document.getElementById("showGapReport").addEventListener("click", handleShowGapReport);
});

// ----------------------------------------------------------------
// Load dropdown options from catalog
// ----------------------------------------------------------------

async function loadCatalogOptions() {
  try {
    const resp = await fetch("/api/catalog/options");
    const opts = await resp.json();

    populateSelect("product_type", opts.product_type);
    populateSelect("shape", opts.shape);
    populateSelect("mounting", opts.mounting);
    populateSelect("voltage", opts.voltage);
    populateSelect("dimming", opts.dimming);
    populateSelect("ip_rating", opts.ip_rating.map(v => ({ value: v, label: `IP${v}` })));
    populateSelect("environment", opts.environment);
    populateSelect("led_type", opts.led_type);
    populateSelect("driver_brand", opts.driver_brand);
    populateSelect("driver_origin", opts.driver_origin);
  } catch (e) {
    console.error("Failed to load catalog options:", e);
  }
}

function populateSelect(id, values) {
  const sel = document.getElementById(id);
  if (!sel) return;
  values.forEach(v => {
    const opt = document.createElement("option");
    if (typeof v === "object") {
      opt.value = v.value;
      opt.textContent = v.label;
    } else {
      opt.value = v;
      opt.textContent = v;
    }
    sel.appendChild(opt);
  });
}

// ----------------------------------------------------------------
// Submit query
// ----------------------------------------------------------------

async function handleSubmit(e) {
  e.preventDefault();
  const btn = document.getElementById("matchBtn");
  btn.disabled = true;
  btn.textContent = "Matching...";

  try {
    const fd = new FormData(e.target);
    const body = {};

    // Collect all form values
    for (const [key, val] of fd.entries()) {
      if (key.startsWith("hard_")) {
        // Checkboxes: presence = true
        body[key] = true;
      } else if (key.endsWith("_tol_pct")) {
        // Convert percentage tolerance to fraction
        body[key] = parseFloat(val) / 100;
      } else if (key.endsWith("_tol_mm") || key.endsWith("_tol_abs")) {
        body[key] = parseFloat(val);
      } else {
        body[key] = val;
      }
    }

    // Hard flags: explicitly set false for unchecked
    const hardFields = [
      "hard_product_type", "hard_mounting", "hard_shape", "hard_voltage",
      "hard_dimming", "hard_ip_rating", "hard_environment", "hard_led_type",
      "hard_driver_brand", "hard_driver_origin", "hard_emergency",
      "hard_wattage", "hard_lumens", "hard_cct",
      "hard_cutout", "hard_width", "hard_height", "hard_diameter", "hard_length",
      "hard_price",
    ];
    hardFields.forEach(f => {
      if (!(f in body)) body[f] = false;
    });

    const resp = await fetch("/api/match", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });

    const result = await resp.json();
    renderResults(result);
  } catch (err) {
    console.error("Match error:", err);
    alert("Error running match. Check console for details.");
  } finally {
    btn.disabled = false;
    btn.textContent = "Find Best Match";
  }
}

// ----------------------------------------------------------------
// Render results
// ----------------------------------------------------------------

function renderResults(result) {
  const section = document.getElementById("results");
  section.style.display = "block";

  // Meta
  const meta = document.getElementById("resultsMeta");
  meta.innerHTML = `
    <strong>${result.hard_filter_passed}</strong> of ${result.total_candidates} products passed hard filters
    &nbsp;|&nbsp; Request ID: <code>${result.request_id}</code>
  `;

  // Relaxations
  const relaxDiv = document.getElementById("relaxationNotice");
  if (result.relaxations_applied && result.relaxations_applied.length > 0) {
    relaxDiv.style.display = "block";
    relaxDiv.innerHTML = `
      <strong>Relaxations applied to find results:</strong>
      <ol>${result.relaxations_applied.map(r => `<li>${esc(r)}</li>`).join("")}</ol>
    `;
  } else {
    relaxDiv.style.display = "none";
  }

  // Best match
  const bestDiv = document.getElementById("bestMatch");
  if (result.best_match) {
    bestDiv.innerHTML = renderProductCard(result.best_match, true);
  } else {
    bestDiv.innerHTML = `<p>No matching product found even after relaxation.</p>`;
  }

  // Alternatives
  const altDiv = document.getElementById("alternatives");
  if (result.alternatives && result.alternatives.length > 0) {
    altDiv.innerHTML = `<h3 style="margin:0.5rem 0 0.5rem;font-size:1rem;">Alternatives</h3>` +
      result.alternatives.map(a => `<div class="result-card">${renderProductCard(a, false)}</div>`).join("");
  } else {
    altDiv.innerHTML = "";
  }

  section.scrollIntoView({ behavior: "smooth" });
}

function renderProductCard(item, isBest) {
  const scoreClass = item.score >= 85 ? "score-high" : item.score >= 60 ? "score-mid" : "score-low";
  const badge = isBest ? `<span class="badge">Best Match</span>` : "";

  const wattDisplay = item.wattage && item.wattage.values && item.wattage.values.length
    ? item.wattage.values.join("/") + "W" + (item.wattage.per_meter ? "/m" : "")
    : "N/A";

  const lumDisplay = item.lumens && item.lumens.values && item.lumens.values.length
    ? item.lumens.values.join("/") + "lm" + (item.lumens.per_meter ? "/m" : "")
    : "N/A";

  const cctDisplay = item.cct
    ? (item.cct.rgb ? "RGB" : (item.cct.selectable ? "Selectable" : "") +
       (item.cct.values && item.cct.values.length ? " " + item.cct.values.map(v=>v+"K").join("/") : ""))
    : "N/A";

  const specs = [
    ["Type", item.product_type],
    ["Series", item.series],
    ["Shape", item.shape],
    ["Mounting", item.mounting],
    ["Voltage", item.voltage],
    ["Dimming", item.dimming],
    ["IP", item.ip_rating_raw],
    ["Environment", item.environment],
    ["LED", item.led_type],
    ["Driver", `${item.driver_brand || "?"} (${item.driver_origin || "?"})`],
    ["Emergency", item.emergency ? "Yes" : "No"],
    ["Wattage", wattDisplay],
    ["Lumens", lumDisplay],
    ["CCT", cctDisplay.trim()],
    ["Cutout", item.cutout_mm != null ? item.cutout_mm + "mm" : "N/A"],
    ["Width", item.width_mm != null ? item.width_mm + "mm" : "N/A"],
    ["Height", item.height_mm != null ? item.height_mm + "mm" : "N/A"],
    ["Diameter", item.diameter_mm != null ? item.diameter_mm + "mm" : "N/A"],
    ["Length", item.length_mm != null ? item.length_mm + "mm" : "N/A"],
    ["Price", item.price != null ? item.price + " SAR" : "N/A"],
  ];

  // Delta highlights
  const deltas = item.deltas || {};
  const deltaEntries = Object.entries(deltas).filter(([, v]) => v && v !== "N/A");

  const penalties = item.penalties || {};

  return `
    <div class="card-header">
      <span>
        <span class="sku">${esc(item.sku)}</span>
        ${badge}
      </span>
      <span class="score ${scoreClass}">${item.score.toFixed(1)}%</span>
    </div>
    <div class="spec-grid">
      ${specs.map(([label, val]) => `
        <div class="spec-item">
          <span class="spec-label">${esc(label)}</span>
          <span class="spec-value">${esc(String(val ?? "N/A"))}</span>
        </div>
      `).join("")}
    </div>
    ${deltaEntries.length ? `
    <div class="delta-grid">
      ${deltaEntries.map(([key, val]) => {
        const p = penalties[key] || 0;
        const cls = p <= 0.05 ? "match" : p <= 0.3 ? "close" : "far";
        return `
          <div class="delta-item">
            <span class="delta-label">${esc(key)}</span>
            <span class="delta-value ${cls}">${esc(val)}</span>
          </div>`;
      }).join("")}
    </div>` : ""}
  `;
}

function esc(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}

// ----------------------------------------------------------------
// Logs & Gap Report
// ----------------------------------------------------------------

async function handleShowLogs(e) {
  e.preventDefault();
  const panel = document.getElementById("logPanel");
  if (panel.style.display !== "none") {
    panel.style.display = "none";
    return;
  }
  try {
    const resp = await fetch("/api/logs?limit=20");
    const data = await resp.json();
    panel.textContent = JSON.stringify(data.logs, null, 2);
    panel.style.display = "block";
  } catch (err) {
    panel.textContent = "Error loading logs: " + err.message;
    panel.style.display = "block";
  }
}

async function handleShowGapReport(e) {
  e.preventDefault();
  const panel = document.getElementById("logPanel");
  if (panel.style.display !== "none") {
    panel.style.display = "none";
    return;
  }
  try {
    const resp = await fetch("/api/gap-report");
    const data = await resp.json();
    panel.textContent = JSON.stringify(data, null, 2);
    panel.style.display = "block";
  } catch (err) {
    panel.textContent = "Error loading gap report: " + err.message;
    panel.style.display = "block";
  }
}
