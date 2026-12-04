// Regenerate all publication-grade vector SVG diagrams & benchmark charts directly from saved repository JSONs.
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const read = (name) => JSON.parse(fs.readFileSync(path.join(root, name), "utf8"));
const assets = path.join(__dirname, "assets");
fs.mkdirSync(assets, { recursive: true });

const ink = "#162936";
const teal = "#0f6d6e";
const steel = "#3b6e8c";
const slate = "#586d7a";
const pale = "#d6ded9";
const cardBg = "#edf3ee";
const ochre = "#a45429";
const missing = "#b6c0c4";

const esc = (text) =>
  String(text).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");

const txt = (x, y, value, fs = 20, color = ink, weight = 400, anchor = "start") =>
  `<text x="${x}" y="${y}" fill="${color}" font-size="${fs}" font-weight="${weight}" text-anchor="${anchor}">${esc(value)}</text>`;

const rect = (x, y, w, h, fill, stroke = "none", rx = 3) =>
  `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${rx}" fill="${fill}"${stroke !== "none" ? ` stroke="${stroke}" stroke-width="1.8"` : ""}/>`;

const line = (x, y, x2, y2, c = pale, w = 2, dash = "") =>
  `<path d="M ${x} ${y} L ${x2} ${y2}" fill="none" stroke="${c}" stroke-width="${w}"${dash ? ` stroke-dasharray="${dash}"` : ""}/>`;

function write(name, w, h, title, contents) {
  fs.writeFileSync(
    path.join(assets, `${name}.svg`),
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" role="img" font-family="'Source Sans 3','IBM Plex Sans','Segoe UI',Arial,sans-serif"><title>${esc(title)}</title>${contents.join("")}</svg>\n`
  );
}

// 1. Slide 5: Upgraded End-to-End GIS Architecture Diagram (Zero box-text overflow)
{
  const c = [
    `<defs><marker id="arr" markerUnits="userSpaceOnUse" markerWidth="11" markerHeight="11" refX="9" refY="5.5" orient="auto"><path d="M0 0 10 5.5 0 11" fill="none" stroke="#0f6d6e" stroke-width="2"/></marker></defs>`,
    txt(12, 24, "OBSERVATION TRACK (PER EPISODE)", 15.5, teal, 700),
    txt(12, 224, "STATIC GIS & MODELLING TRACK", 15.5, teal, 700),
    txt(910, 24, "DECISION & ASSESSMENT OUTPUTS", 15.5, teal, 700),

    // Top observation track
    rect(12, 40, 246, 88, cardBg, "#a9bfb8", 4),
    txt(26, 76, "Sentinel-1A VV Pairs", 19.5, ink, 700),
    txt(26, 105, "Before & during GRD (4 pairs)", 15.5, slate),

    rect(294, 40, 290, 88, cardBg, "#a9bfb8", 4),
    txt(308, 76, "SNAP + 30 m Change Mask", 19.5, ink, 700),
    txt(308, 105, "1 = change · 0 = none · 255 = missing", 15.5, slate),

    rect(616, 134, 260, 74, "#f7f2eb", "#cfb89f", 4),
    txt(630, 165, "Sentinel-2 L2A SCL (±72 h)", 18, ochre, 700),
    txt(630, 191, "Independent optical check", 15, slate),

    // Bottom static GIS track
    rect(12, 240, 246, 92, cardBg, "#a9bfb8", 4),
    txt(26, 276, "Copernicus GLO-30 + OSM", 19.5, ink, 700),
    txt(26, 305, "DEM, river vectors, CWC gauges", 15.5, slate),

    rect(294, 240, 290, 92, cardBg, "#a9bfb8", 4),
    txt(308, 276, "Terrain & Full-River HAND", 19.5, ink, 700),
    txt(308, 305, "5 AHP criteria + 11 features", 15.5, slate),

    rect(616, 240, 260, 92, cardBg, "#a9bfb8", 4),
    txt(630, 276, "Susceptibility Rankings", 19.5, ink, 700),
    txt(630, 305, "AHP tiers + RF/LGB/XGB ensemble", 15.5, slate),

    // Output track
    rect(910, 40, 358, 96, "#132a38", "none", 4),
    txt(928, 78, "Settlement Queue & Access", 19.5, "#ffffff", 700),
    txt(928, 107, "500 m radar overlap + WorldPop + OSM", 15.5, "#cfe0da"),

    rect(910, 234, 358, 102, "#132a38", "none", 4),
    txt(928, 273, "Equal-Area 5 km² Evaluation", 19.5, "#ffffff", 700),
    txt(928, 303, "Up to 5,555 cells/case + ROC-AUC & AP", 15.5, "#cfe0da"),

    // Arrows
    `<g stroke="#0f6d6e" stroke-width="2.3" fill="none" marker-end="url(#arr)">`,
    `<path d="M258 84 H284"/>`,
    `<path d="M258 286 H284"/>`,
    `<path d="M584 286 H606"/>`,
    `<path d="M584 84 H898"/>`,
    `<path d="M439 128 V230"/>`,
    `<path d="M876 286 H898"/>`,
    `<path d="M892 84 V260 H898"/>`,
    `<path d="M616 170 H592 V98" stroke="${ochre}"/>`,
    `</g>`,

    // Label pill cleanly framing Agra labels supervision arrow
    rect(344, 160, 190, 42, "#f8f6ef", "#c4d0c7", 3),
    txt(439, 179, "Agra Jul 2023 labels", 15.5, teal, 700, "middle"),
    txt(439, 196, "(ML supervision only)", 13.5, slate, 400, "middle"),

    txt(12, 376, "Note: Historical settlement queues read dated radar detections directly; ML scores never create queue detections.", 17.5, ink, 400),
  ];
  write("workflow", 1280, 396, "End-to-end Lower Yamuna GIS and ML pipeline dependencies", c);
}

// 2. Slide 7 Inset: HAND Elevation vs Connected Channel Diagram (Generous right padding)
{
  const c = [
    txt(0, 26, "Why HAND improves over absolute elevation", 23, ink, 700),
    txt(0, 52, "Height Above Nearest Drainage:  HAND = max(0, z − z_D)", 18, teal, 600),
    `<path d="M 18 228 L 118 118 L 240 124 L 315 212 L 385 245 L 435 245 L 478 216 L 548 202 L 642 208 L 642 278 L 18 278 Z" fill="#e2e8e2" stroke="#85978d" stroke-width="2"/>`,
    `<path d="M 385 245 L 435 245 L 430 256 L 390 256 Z" fill="#187078"/>`,
    txt(410, 271, "Connected Channel z_D = 102 m", 15, "#0d4f56", 700, "middle"),
    `<circle cx="52" cy="242" r="5" fill="${steel}"/>`,
    txt(62, 264, "Lower valley z_D = 90 m", 14, steel, 600),
    line(18, 121, 646, 121, slate, 1.5, "6 4"),
    txt(22, 111, "Identical DEM elevation z = 104 m MSL", 16, slate, 600),
    `<circle cx="178" cy="121" r="6" fill="${teal}"/>`,
    txt(178, 92, "Point A · Upland Terrace", 16, ink, 700, "middle"),
    line(178, 121, 178, 242, teal, 2, "3 3"),
    txt(188, 185, "HAND = 14 m", 16, teal, 700),
    `<circle cx="516" cy="204" r="6" fill="${ochre}"/>`,
    txt(524, 170, "Point B · Floodplain Bank", 16, ochre, 700, "middle"),
    line(516, 204, 516, 245, ochre, 2.2),
    txt(526, 231, "HAND = 2 m", 16, ochre, 700),
    rect(12, 294, 636, 40, cardBg, "#b8c7be", 3),
    txt(26, 320, "Downstream baseline drop: Agra ≈146 m → Kalpi ≈94 m → Hamirpur ≈88 m", 16, ink, 600),
  ];
  write("hand_diagram", 672, 344, "HAND relative vertical distance versus raw MSL elevation", c);
}

// 3. Slide 8: 3 -> 4 -> 11 Feature Evolution & Rank Ensemble Diagram
{
  const c = [
    txt(0, 28, "Portable Terrain Feature Hierarchy & Rank Ensemble", 24, ink, 700),
    txt(0, 56, "Trained exclusively on Agra July 2023 (315,240 valid cells; 6,025 radar positives)", 17, teal, 600),
    rect(0, 76, 680, 72, cardBg, "#b7c6bf", 4),
    txt(16, 106, "Tier 1 · Yamuna Baseline (3 features)", 19, slate, 700),
    txt(16, 134, "Yamuna-relative elevation · log(1 + Yamuna dist) · log(1 + slope)", 17, ink),

    rect(0, 162, 680, 72, cardBg, "#8eb0be", 4),
    txt(16, 192, "Tier 2 · HAND + Full River Network (4 features)", 19, steel, 700),
    txt(16, 220, "Nearest-river relief · D8 drainage HAND · log(dist full rivers) · log(slope)", 17, ink),

    rect(0, 248, 680, 92, "#e5f0ee", teal, 4),
    txt(16, 278, "Tier 3 · Portable Morphometry (11 features)", 19, teal, 700),
    txt(16, 306, "Adds river-only D8 HAND, TPI (150 m / 450 m), 3×3 & 5×5 local relief,", 16.5, ink),
    txt(16, 328, "3×3 mean slope, effective slope to river, and Geomorphic Flood Index (GFI)", 16.5, ink),

    `<path d="M 340 340 L 340 368" stroke="${teal}" stroke-width="2.5"/>`,
    rect(0, 368, 680, 96, "#132a38", "none", 4),
    txt(20, 400, "Multi-Model Equal-Weight Rank Ensemble", 20, "#ffffff", 700),
    txt(20, 428, "Convert RF (100 trees), LightGBM (200 trees) & XGBoost (200 trees) scores", 16.5, "#dbe9e4"),
    txt(20, 450, "into reach-wise percentile ranks (rank−1)/(N−1), then average equally", 16.5, "#cfe0da"),
  ];
  write("features", 684, 474, "Feature tiers and reach-wise rank ensemble design", c);
}

// 4. Slide 9: Budget Ties & Core Evaluation Strip (Wider viewBox so nothing clips)
{
  const c = [
    txt(0, 32, "Equal-Area Inspection Budget: Tie-Handling Rule", 26, ink, 700),
    txt(0, 64, "30 m × 30 m = 900 m²/cell  →  5 km² caps at K = ⌊5 / 0.0009⌋ = 5,555 cells", 18.5, teal, 600),
    txt(0, 108, "Illustration (budget k = 4 cells): sorted descending scores", 18.5, slate, 600),
    ...["0.90", "0.80", "0.80", "0.70", "0.70"].flatMap((s, i) => {
      const x = i * 134;
      const sel = i < 3;
      return [
        rect(x, 124, 120, 74, sel ? teal : "#d9e1dd", sel ? ink : "#9eb0aa", 4),
        txt(x + 60, 170, s, 26, sel ? "#ffffff" : ink, 700, "middle"),
      ];
    }),
    line(0, 214, 388, 214, teal, 3),
    txt(0, 246, "Selected = 3 cells", 20, teal, 700),
    txt(230, 246, "Tied 0.70 group excluded (adding both = 5 > 4)", 18, ochre, 600),
    rect(0, 272, 668, 108, cardBg, "#bac7bf", 4),
    txt(16, 302, "Precision = TP / (TP + FP)   ·   Recall = TP / (TP + FN)", 18, ink, 700),
    txt(16, 332, "AP = Σ (Rₖ − Rₖ₋₁) Pₖ   (rewards ranking rare positives near top)", 17, ink),
    txt(16, 360, "Uniform random baseline: expected hits = k × (P / N) in valid cells", 17, slate),
  ];
  write("budget", 688, 388, "Budget cell tie handling and core evaluation formulas", c);
}

// 5 & 6. Slide 10: Dual Benchmark Charts from hand_transfer_benchmark.json
const bench = read("regional/hand_transfer_benchmark.json").evaluations.filter((r) => !r.is_training_event);
const models = [
  ["Nearest Yamuna", "nearest_yamuna", slate],
  ["Nearest all rivers", "nearest_full_rivers", "#8a98a2"],
  ["Yamuna RF (3 feat)", "baseline_yamuna_rf", "#6b889c"],
  ["HAND + Rivers RF (4)", "hand_full_river_rf", steel],
  ["11-feat RF", "portable_morph_rf", "#4f839c"],
  ["Rank Ensemble (11)", "portable_morph_ensemble", "#2b5b78"],
  ["LightGBM (11)", "portable_morph_lgb", teal],
  ["XGBoost (11)", "portable_morph_xgb", "#0d5758"],
];

{
  const rows = [
    txt(0, 30, "A · Captured Detections at 5 km² Budget", 25, ink, 700),
    txt(0, 56, "11 non-training comparisons · 20,323 total radar positives", 18, teal, 600),
  ];
  const x0 = 232;
  const scale = 0.044;
  for (const value of [0, 5000, 10000]) {
    const x = x0 + value * scale;
    rows.push(line(x, 76, x, 396, pale, 1.5), txt(x, 422, value.toLocaleString("en-US"), 17, slate, 600, "middle"));
  }
  models.forEach(([label, key, color], i) => {
    const hits = bench.reduce((s, r) => s + r.models[key].hits_5km2, 0);
    const y = 92 + i * 38;
    rows.push(
      txt(0, y + 17, label, 18.5, ink, 600),
      rect(x0, y, hits * scale, 22, color, "none", 2),
      txt(x0 + hits * scale + 8, y + 17, hits.toLocaleString("en-US"), 18.5, ink, 700)
    );
  });
  write("results", 805, 434, "Pooled 5 km2 radar-positive hits across 11 transfer comparisons", rows);
}

{
  const curveModels = [
    ["XGBoost (11 feat)", "portable_morph_xgb", teal, ""],
    ["Rank Ensemble (11)", "portable_morph_ensemble", "#2b5b78", "6 3"],
    ["HAND + Rivers RF (4)", "hand_full_river_rf", steel, ""],
    ["Yamuna RF (3 feat)", "baseline_yamuna_rf", "#6b889c", "3 3"],
    ["Nearest Yamuna", "nearest_yamuna", ochre, ""],
  ];
  const budgets = [1, 2, 5, 10, 20];
  const xMap = { 1: 88, 2: 185, 5: 325, 10: 465, 20: 625 };
  const y0 = 335;
  const yMax = 78;
  const maxVal = 20000;
  const yPos = (v) => y0 - (v / maxVal) * (y0 - yMax);

  const c = [
    txt(0, 30, "B · Inspection-Budget Sensitivity (1 to 20 km²)", 25, ink, 700),
    txt(0, 56, "Relative terrain advantage peaks under strict ≤5 km² field limits", 18, teal, 600),
  ];
  for (const yv of [0, 5000, 10000, 15000, 20000]) {
    const yy = yPos(yv);
    c.push(line(76, yy, 645, yy, yv === 0 ? "#8da099" : pale, yv === 0 ? 2 : 1.3));
    c.push(txt(66, yy + 5, `${yv / 1000}k`, 15, slate, 600, "end"));
  }
  budgets.forEach((b) => {
    const xx = xMap[b];
    c.push(line(xx, yMax, xx, y0, b === 5 ? "#9ab5ad" : "#e5ebe7", b === 5 ? 2 : 1.2, b === 5 ? "4 3" : ""));
    c.push(txt(xx, y0 + 24, `${b} km²`, 16.5, b === 5 ? teal : slate, b === 5 ? 700 : 600, "middle"));
  });

  curveModels.forEach(([, key, col, dash]) => {
    const pts = budgets.map((b) => {
      const val = bench.reduce((s, r) => s + r.models[key][`hits_${b}km2`], 0);
      return [xMap[b], yPos(val), val];
    });
    const d = pts.map(([px, py], idx) => `${idx === 0 ? "M" : "L"} ${px.toFixed(1)} ${py.toFixed(1)}`).join(" ");
    c.push(`<path d="${d}" fill="none" stroke="${col}" stroke-width="3"${dash ? ` stroke-dasharray="${dash}"` : ""}/>`);
    pts.forEach(([px, py]) => {
      c.push(`<circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="4.2" fill="${col}" stroke="#faf9f4" stroke-width="1.2"/>`);
    });
  });

  // Compact callout pushed properly into array
  c.push(
    rect(438, 250, 220, 68, "#fbf4ed", ochre, 3),
    txt(448, 272, "Small-rise reversals (5 km²):", 14.5, ochre, 700),
    txt(448, 293, "Agra Jul 24: Prox. 78 vs XGB 27", 14, ink),
    txt(448, 311, "Bateshwar Aug 22: Prox. 15 vs 5", 14, ink)
  );

  curveModels.forEach(([label, , col, dash], i) => {
    const lx = i < 3 ? 82 + i * 195 : 82 + (i - 3) * 215;
    const ly = i < 3 ? 388 : 416;
    c.push(line(lx, ly - 5, lx + 24, ly - 5, col, 3, dash), txt(lx + 32, ly, label, 15.5, ink, 600));
  });

  write("budget_curve", 672, 434, "Multi-budget hits across 1 to 20 km2 inspection limits", c);
}

// 7. Slide 11: Hamirpur Separated Experiment Comparison (Wide columns, zero overlap)
{
  const froz = [read("reaches/hamirpur/either_river_comparison_2022.json"), read("reaches/hamirpur/event-2023/evaluation.json")];
  const htb = read("regional/hand_transfer_benchmark.json").evaluations;
  const h22 = htb.find((r) => r.reach === "hamirpur" && r.episode === "August 2022");
  const h23 = htb.find((r) => r.reach === "hamirpur" && r.episode === "July 2023");

  const c = [
    txt(0, 28, "Hamirpur Hits at 5 km² Budget", 26, ink, 700),
    txt(0, 56, "Separated experiments shown independently (do not pool)", 17.5, ochre, 600),
    rect(0, 74, 616, 214, cardBg, "#b7c6bf", 4),
    txt(16, 102, "Exp. A · Original Frozen Manifests", 18, teal, 700),
    txt(425, 102, "Aug 2022", 17.5, ink, 700, "middle"),
    txt(550, 102, "Jul 2023", 17.5, ink, 700, "middle"),
    txt(425, 122, "(3,269 pos)", 14, slate, 400, "middle"),
    txt(550, 122, "(1,037 pos)", 14, slate, 400, "middle"),
  ];
  const frozRows = [
    ["Nearest Yamuna baseline", "nearest_yamuna", ink],
    ["Nearest Either (Yamuna / Betwa)", "nearest_either", teal],
    ["Original Terrain RF (Agra-frozen)", "terrain_forest", slate],
  ];
  frozRows.forEach(([lbl, key, col], i) => {
    const y = 156 + i * 38;
    const v22 = froz[0].area_budgets[key].find((x) => x.area_limit_km2 === 5).hits;
    const v23 = froz[1].area_budgets[key].find((x) => x.area_limit_km2 === 5).hits;
    c.push(
      line(16, y - 22, 600, y - 22, "#ccd7d1", 1.2),
      txt(16, y, lbl, 17.5, col, 600),
      txt(425, y, v22, 22, col, 700, "middle"),
      txt(550, y, v23, 22, col, 700, "middle")
    );
  });
  c.push(
    line(16, 248, 600, 248, "#ccd7d1", 1.2),
    txt(16, 272, "Nominal uniform random expectation", 16, slate),
    txt(425, 272, froz[0].expected_random_hits_at_5km2.toFixed(1), 18, slate, 600, "middle"),
    txt(550, 272, froz[1].expected_random_hits_at_5km2.toFixed(1), 18, slate, 600, "middle")
  );

  c.push(
    rect(0, 304, 616, 122, "#eef3f6", "#a8bcc8", 4),
    txt(16, 332, "Exp. B · Expanded Full-River Benchmark (Retrospective)", 18, steel, 700),
    line(16, 344, 600, 344, "#c6d3dc", 1.2),
    txt(16, 373, "4-feature HAND + Full-River RF", 17.5, ink, 600),
    txt(425, 373, h22.models.hand_full_river_rf.hits_5km2, 21, steel, 700, "middle"),
    txt(550, 373, h23.models.hand_full_river_rf.hits_5km2, 21, steel, 700, "middle"),
    txt(16, 407, "11-feature XGBoost (Ens. 248 / 368)", 17.5, teal, 700),
    txt(425, 407, h22.models.portable_morph_xgb.hits_5km2, 21, teal, 700, "middle"),
    txt(550, 407, h23.models.portable_morph_xgb.hits_5km2, 21, teal, 700, "middle")
  );
  write("frozen", 624, 434, "Separated Hamirpur frozen vs expanded tributary experiments", c);
}

// 8. Slide 12: Optical Corroboration Audit (Unclipped concise labels)
{
  const obs = read("regional/hamirpur_optical_corroboration_summary.json").july_2023.primary_evaluation.groups.all_radar_positive;
  const obs22 = read("regional/hamirpur_optical_corroboration_summary.json").august_2022.primary_evaluation.groups.all_radar_positive;
  const outcomes = [
    ["Land → water (optical confirms)", obs.land_to_water, teal],
    ["Water on both dates (margin)", obs.water_both_dates, "#476785"],
    ["Clear land on both dates", obs.clear_land_both, ochre],
    ["Cloud / shadow (unresolved)", obs.unresolved, missing],
  ];
  const c = [
    txt(0, 32, "Sentinel-2 L2A SCL Cross-Check · Hamirpur", 27, ink, 700),
    txt(0, 64, "July 2023 primary pair (17 Jun → 12 Jul 2023): 1,037 radar detections", 20, teal, 600),
  ];
  let start = 0;
  for (const [, n, col] of outcomes) {
    const width = (760 * n) / obs.total_cells;
    c.push(rect(start, 84, width, 64, col, "none", 0));
    start += width;
  }
  outcomes.forEach(([lbl, n, col], i) => {
    const x = (i % 2) * 392;
    const y = 184 + Math.floor(i / 2) * 38;
    const pct = ((100 * n) / obs.total_cells).toFixed(1);
    c.push(
      rect(x, y - 15, 16, 16, col, "none", 2),
      txt(x + 24, y, lbl, 16.5, ink, 600),
      txt(x + 368, y, `${n} (${pct}%)`, 17, ink, 700, "end")
    );
  });

  c.push(
    txt(0, 274, `August 2022 primary pair: ${obs22.unresolved.toLocaleString("en-US")} of ${obs22.total_cells.toLocaleString("en-US")} detections (100%) cloud/shadow unresolved`, 18, ochre, 600),
    rect(0, 288, 760, 24, missing, "none", 2),
    rect(0, 326, 760, 88, cardBg, "#b7c6bf", 4),
    txt(16, 355, "Clear subset denominator: 201 / 230 = 87.39% agreement", 17.5, ink, 700),
    txt(16, 380, "All-detection denominator: 201 / 1,037 = 19.38% (77.8% unresolved cloud)", 16.5, teal, 600),
    txt(16, 404, "WorldCover 2021 Class-80 margin check: 79.8% (Kalpi Jul 23) vs 12.0% (Aug 22)", 15.5, slate)
  );
  write("optical", 775, 424, "Sentinel-2 optical classification and cloud gap audit at Hamirpur", c);
}

console.log("Regenerated clean unclipped vector SVG diagrams.");
