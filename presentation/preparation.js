/* Team setup, speaking scripts, final-hour revision guide & 8-domain viva preparation bank */

window.speakerBriefs = [
  "Slides 1–5 (4:10 total): Sets the research narrative, connects Cian (SAR), Cabrera & Lee (AHP), and Liu et al. (terrain limits) honestly, presents all 6 study reaches & dataset scales, and proves radar triage queues never depend on synthetic ML predictions.",
  "Slides 6–9 (5:15 total): Delivers the methodological backbone—Sentinel-1 VV change rules, AHP weighted overlay (41.1%, CR = 0.0041), Priority-Flood D8 HAND portability, tree ranking formulation, and the 5 km² (5,555-cell) tie-respecting budget metric.",
  "Slides 10–12 (4:15 total): Presents core benchmark gains (4,463 → 10,962 detections) plus multi-budget curves & small-rise reversals, diagnoses the Hamirpur Betwa confluence failure candidly, and quantifies Sentinel-2 cloud blocks vs permanent water margins.",
  "Slides 13–15 (3:50 total): Connects spatial evidence to Rasūlpur & Tari Bulanda, runs the tight 4-step live (or instant fallback) Web Atlas walkthrough, and delivers a scientifically defensible conclusion & next-step roadmap well inside 20:00.",
];

window.handoffs = [
  "Hemant → Aangir (after Slide 5): 'Now that we see how radar evidence and terrain features form two distinct tracks, Aangir will explain exactly how our Sentinel-1 backscatter detector, AHP overlay, HAND feature engineering, and 5 km² budget test work.'",
  "Aangir → Vraj (after Slide 9): 'Setting Agra July 2023 strictly aside leaves eleven transfer comparisons across five downstream reaches and multiple episodes—Vraj will walk us through our quantitative results, the Hamirpur confluence test, and optical label reliability.'",
  "Vraj → Ayush (after Slide 12): 'Recognizing both where terrain boosts capture and where radar labels carry uncertainty, Ayush will show how historical evidence maps onto settlement triage, road access checks, our live atlas demo, and conclusions.'",
  "Ayush → Professor Q&A (after Slide 15): 'Thank you very much for your time, sir. Our team is ready for questions across any technical aspect of the GIS pipeline, remote sensing, machine learning, or web platform.'",
];

// High-yield Final-Hour Revision Modules
window.revision = [
  [
    "1. Whole Project in 60 Seconds",
    "<p>We mapped historical surface-water change and terrain flood susceptibility across <strong>six sampled Lower Yamuna reaches</strong> (Agra → Bateshwar → Etawah → Auraiya → Kalpi → Hamirpur) on a unified <strong>30 m × 30 m EPSG:32644 (UTM 44N)</strong> grid. Instead of relying solely on proximity to the river or unattainable riverbed cross-sections for HEC-RAS, we combined: (a) <strong>Sentinel-1A VV change detection</strong> (1 = possible new water), (b) interpretable <strong>5-factor AHP</strong> weighted overlay (<code>CR = 0.0041</code>) alongside <strong>Priority-Flood D8 HAND</strong> &amp; 11 portable morphometric predictors trained solely on <strong>Agra July 2023</strong>, and (c) equal-area <strong>5 km² (5,555-cell)</strong> budget evaluation—lifting pooled captures across 11 comparisons <strong>2.46× (4,463 → 10,962)</strong> while honestly confronting Hamirpur's Betwa confluence failure, cloud-limited Sentinel-2 checks, and WorldPop/OSM settlement triage assumptions in an interactive Web Atlas.</p>",
  ],
  [
    "2. Core GIS & Remote Sensing Terms",
    "<table><thead><tr><th>Term</th><th>Precise Definition & Role in This Project</th></tr></thead><tbody>" +
      "<tr><td><strong>EPSG:32644</strong></td><td>UTM Zone 44N projected CRS (units in metres); avoids lat/lon degree distortion and ~507 m Agra corner skew.</td></tr>" +
      "<tr><td><strong>SAR Backscatter (σ⁰ in dB)</strong></td><td>Normalized microwave radar return. Smooth water scatters energy away (dark &lt; −17 dB); dB = 10 log₁₀(σ⁰).</td></tr>" +
      "<tr><td><strong>DSM vs DTM vs DEM</strong></td><td>DEM = generic grid; DTM = bare earth; <strong>DSM (Copernicus GLO-30)</strong> includes tree canopies &amp; roofs (+0.6 to +2.5 m bias).</td></tr>" +
      "<tr><td><strong>HAND</strong></td><td>Height Above Nearest Drainage (<code>max(0, z − z_D)</code>): vertical drop in m to D8-connected stream, removing downstream elevation drift.</td></tr>" +
      "<tr><td><strong>TPI / TWI / GFI</strong></td><td>TPI = elevation minus local 150 m / 450 m neighborhood mean; TWI = ln(a/tan β); GFI = ln(1+flow) − ln(1+hand_river).</td></tr>" +
      "<tr><td><strong>Possible New Water (0/1/255)</strong></td><td><code>1</code> = passed SAR change screen (NOT ground truth); <code>0</code> = valid observed non-change / permanent river; <code>255</code> = excluded missing cell.</td></tr>" +
      "</tbody></table>",
  ],
  [
    "3. Seven Essential Formulas to Know Cleanly",
    "<table><thead><tr><th>Formula</th><th>Meaning, Variables &amp; Numerical Check</th></tr></thead><tbody>" +
      "<tr><td><code>dB = 10 log₁₀(σ⁰_smooth)</code></td><td>Linear σ⁰ is 3×3 median-filtered first; a &gt;3 dB drop means linear echo fell below half (&lt; 0.501×).</td></tr>" +
      "<tr><td><code>before ≥ −17 ∧ during &lt; −17 ∧ (during − before) &lt; −3</code></td><td>All 3 must hold on observed pixels for Mask = 1; filters pre-existing dark river channels (&lt; −17 before).</td></tr>" +
      "<tr><td><code>S = Σ wᵢ rᵢ</code> &amp; <code>CR = (λ_max − 5) / (4 × 1.12)</code></td><td>Weights sum to 1 (41.12%, 25.29%, 13.33%, 13.33%, 6.94%); <code>CR = 0.00406 &lt; 0.10</code> proves matrix consistency, not accuracy.</td></tr>" +
      "<tr><td><code>K = ⌊5 km² / 0.0009 km²⌋ = 5,555 cells</code></td><td>Each 30 m cell covers 900 m² = 0.09 ha; complete tie-score groups kept descending without label tie-breaking.</td></tr>" +
      "<tr><td><code>Precision = TP/(TP+FP)</code> · <code>Recall = TP/(TP+FN)</code></td><td>At Kalpi 7-feat RF: <code>TP=582, FP=3,913</code> → Precision <code>12.95%</code>, Recall <code>75.29%</code> despite <code>AUC=0.9687</code>.</td></tr>" +
      "<tr><td><code>r = (rank − 1)/(N − 1)</code> · <code>s_ens = ⅓(r_RF+r_LGB+r_XGB)</code></td><td>Reach-wise percentile rank normalization prevents uncalibrated logit mismatch when combining tree models.</td></tr>" +
      "<tr><td><code>E = Σ Pⱼ × area(pixel j ∩ Z₅₀₀ ∩ D) / Aⱼ</code></td><td>WorldPop polygon apportionment in m²; yields Rasūlpur <code>499.1</code> inside 500 m (`~78.5 ha`) &amp; <code>1.5</code> overlap ('About 2').</td></tr>" +
      "</tbody></table>",
  ],
  [
    "4. Headline Quantitative Evidence Summary",
    "<ul>" +
      "<li><strong>Agra training set (<code>hand_and_tributaries.py</code>):</strong> <code>315,240</code> valid 30 m cells, <code>6,025</code> SAR positives (<code>1.91%</code> prevalence).</li>" +
      "<li><strong>AHP weights (<code>susceptibility/agra/results.json</code>):</strong> River Dist <code>41.12%</code>, Elev <code>25.29%</code>, Slope <code>13.33%</code>, TWI <code>13.33%</code>, Flow <code>6.94%</code>; <code>CR = 0.00406</code>; <code>92.0%</code> ±20% high-tier stability (<code>90–93%</code> across 4 reaches); Kalpi standalone AUC <code>0.9044</code>.</li>" +
      "<li><strong>11 non-training benchmark hits @ 5 km² (<code>20,323</code> positives total):</strong> Nearest Yamuna <code>4,463</code> (<code>21.96%</code>), Yamuna RF <code>10,052</code>, HAND+Rivers RF <code>10,613</code> (<code>2.38×</code>), 11-feat RF <code>9,796</code>, Rank Ensemble <code>10,825</code>, LightGBM <code>10,956</code>, XGBoost <code>10,962</code> (<code>53.94%</code>, <strong><code>2.46×</code></strong>), expected random <code>651</code>. Across all 12 events with <code>1 m</code> Stage-Hybrid gate: <strong><code>15,395</code></strong> vs <code>15,276</code>.</li>" +
      "<li><strong>Small-rise reversals:</strong> Proximity beats pure terrain ML on all 3 small rises (<code>&lt; +0.6 m</code>): Agra Jul 2024 (<code>+0.17 m</code>: <code>78</code> vs <code>27</code>), Bateshwar Jul 2024 (<code>+0.55 m</code>: <code>382</code> vs <code>222</code>), Bateshwar Aug 2022 (<code>+0.21 m</code>: <code>15</code> vs <code>5</code>).</li>" +
      "<li><strong>Hamirpur Betwa Confluence:</strong> Frozen Jul 2023 Either-River <code>111 + 209 − 80 = 240</code>; Frozen Aug 2022 <code>46</code> (RF), <code>39</code> (Either) &lt; <code>93.4</code> expected random; Retrospective 11-feat XGBoost <code>232</code> (Aug) &amp; <code>402</code> (Jul), still missing <code>92.9%</code> of Aug 2022.</li>" +
      "<li><strong>Sentinel-2 Optical Check (Hamirpur Jul 2023):</strong> <code>201</code> Land→Water / <code>230</code> clear = <strong><code>87.39%</code></strong> clear corroboration, yet <code>807</code> (<code>77.8%</code>) cloud/shadow unresolved → <code>201/1,037 = 19.38%</code> of all SAR alerts; Aug 2022 primary pair <code>3,269/3,269</code> (<code>100%</code>) cloud-blocked.</li>" +
      "<li><strong>Kalpi Response &amp; Routing:</strong> <code>Rasūlpur</code> (<code>27</code> cells = <code>2.43 ha</code>, <code>499.1</code> pop, <code>1.5</code> overlap) vs <code>Tari Bulanda</code> (<code>133</code> cells, <code>0.0</code> overlap); <code>Rasūlpur → Tari Bulanda</code> = <code>6.48 km</code> + <code>2,092 m</code> gaps; <code>Tari Bulanda → Kalpi Tehsil</code> baseline = <code>7.65 km</code> + <code>641/671 m</code> gaps.</li>" +
      "</ul>",
  ],
  [
    "5. Top 8 Viva Traps & Scientifically Honest Phrasing",
    "<ul>" +
      "<li><strong>Trap 1:</strong> Saying 'Sentinel-1 detected 1,037 confirmed flooded pixels.' → <em>Correct:</em> '1,037 pixels showed qualifying backscatter drops (possible open water), with 807 cloud-obscured on optical follow-up.'</li>" +
      "<li><strong>Trap 2:</strong> Saying 'An ML score of 0.85 means 85% flood probability.' → <em>Correct:</em> 'Balanced class weights and rank averaging create an uncalibrated priority score, so 0.85 ranks high for inspection without calibrated probability.'</li>" +
      "<li><strong>Trap 3:</strong> Saying '12 reach-events prove 12 independent blind tests.' → <em>Correct:</em> '11 non-training comparisons share 4 radar date pairs and static reach terrain, and expanded HAND/TPI features reflect insights after inspecting earlier failures.'</li>" +
      "<li><strong>Trap 4:</strong> Saying '87.4% of our detections are proven floods.' → <em>Correct:</em> '87.39% refers strictly to the 230 clear July pixels (19.38% of 1,037); the other 807 cells are unresolved under cloud.'</li>" +
      "<li><strong>Trap 5:</strong> Saying 'Summing settlement queue overlaps gives reach affected residents.' → <em>Correct:</em> 'Overlapping 500 m circles double-count WorldPop cells; only a dissolved union gives non-overlapping estimates.'</li>" +
      "<li><strong>Trap 6:</strong> Saying 'AHP CR = 0.0041 validates accuracy.' → <em>Correct:</em> 'CR measures internal coherence of expert pairwise judgments; predictive accuracy requires separate spatial/label checks.'</li>" +
      "<li><strong>Trap 7:</strong> Confusing <code>73,621</code>-cell Kalpi AUC benchmark (<code>train_advanced_ml_and_benchmark.py</code>) with 11-case <code>hand_transfer_benchmark.json</code> pooled counts. Keep separate experiments distinct.</li>" +
      "<li><strong>Trap 8:</strong> Treating Kalpi stage inundation (<code>95–111 m</code>) or road severance as hydraulic forecasts. Always label them 'uncalibrated DSM bathtub-connectivity scenarios'.</li>" +
      "</ul>",
  ],
];

// Top 20 High-Priority Slide+Index pointers `[slideNum, qaIndex]`
window.priority = [
  [4, 0],  // Why EPSG:32644 vs WGS84
  [4, 1],  // Copernicus DSM vs DTM
  [4, 3],  // 12 rows vs 4 shared acquisitions
  [5, 0],  // Does queue depend on ML?
  [6, 0],  // Average linear before dB
  [6, 1],  // Does 0 mean dry land?
  [6, 4],  // Flooded vegetation/urban double bounce
  [7, 0],  // Does CR prove accuracy?
  [7, 3],  // hand_d8_river fix for 250-cell zero ties
  [8, 0],  // Calibration / ranking vs 85% probability
  [8, 3],  // Percentile rank ensemble rationale
  [9, 0],  // High ROC-AUC vs low precision (12.95%)
  [9, 1],  // Budget tie exclusion rule
  [10, 0], // Any universal ML winner?
  [10, 1], // Why 11-feat RF trailed 4-feat HAND RF
  [11, 1], // Betwa +209 / -80 reallocation tradeoff
  [11, 2], // Retrospective vs blind SHA-256 manifest
  [12, 0], // 807 unresolved cloud pixels vs false alarms
  [13, 1], // Double-counting overlapping 500 m circles
  [15, 0], // Single biggest improvement with more time
];

// Complete 8-Domain Viva Bank covering all Section 10 professor question categories
window.topics = [
  {
    title: "1. GIS Fundamentals",
    slides: [1, 4, 5],
    extra: [
      {
        q: "How does GIS add value here beyond running a Python sklearn script?",
        a: "GIS provides spatial projection fidelity (EPSG:32644 metric grid), exact raster coregistration (`geotransform` + identical pixel bounds across elevation, flow, SAR, optical), topological D8 drainage trees, Euclidean/cost proximity transforms, polygon area-weighting (`WorldPop` clipping), and cartographically accurate symbol/scale communication.",
        evidence: "analysis/geo_io.py, analysis/export_map_geometries.py, frontend/src/lib/crs.ts",
        caveat: "Never conflate pixel grid resampling with physically finer spatial measurement accuracy.",
        slide: 4,
      },
      {
        q: "Why did you choose a 30 m grid size, and how could resolution change findings?",
        a: "30 m matches Copernicus GLO-30 native posting (`0.09 ha/cell`), balancing catchment extent processing across 6 reaches against sub-village detail. Embankments, narrow culverts (< 10 m wide), and alleys smaller than 30 m average out into mixed pixels, which limits street-level depth or route certainty.",
        evidence: "regional/study-design.txt, regional/label_cleanup_and_dem_audit.json",
        caveat: "Resampling 100 m WorldPop or 20 m SCL onto 30 m aligns indices cleanly only if area conservation or nearest-neighbour categorical rules are enforced.",
        slide: 4,
      },
      {
        q: "What does strict raster alignment require besides matching CRS?",
        a: "Two GeoTIFFs sharing EPSG:32644 can still be shifted by half a pixel or differ in cell spacing. True alignment requires exact equality of spatial reference, pixel size (`dx, -dy = 30 m`), origin offset (`x0, y0`), and grid rows/columns (`RasterYSize, RasterXSize`)—explicitly asserted inside `susceptibility/build.py` and `verify_outputs.py`.",
        evidence: "susceptibility/build.py lines 20-26, analysis/verify_outputs.py",
        caveat: "Unaligned rasters cause off-by-one river/bank displacement across steep flood margins.",
        slide: 4,
      },
    ],
  },
  {
    title: "2. Remote Sensing (Sentinel-1 SAR & Sentinel-2 Optical)",
    slides: [6, 12],
    extra: [
      {
        q: "What does backscatter measured in decibels (dB) physically mean?",
        a: "Linear σ⁰ measures dimensionless radar reflectivity per unit horizontal ground area. Because natural returns span orders of magnitude, values are expressed logarithmically as dB = 10 log₁₀(σ⁰): −5 dB represents strong urban/rough scattering, while < −17 dB marks smooth mirror-like water reflecting pulses away.",
        evidence: "analysis/prepare_radar.py lines 47-56",
        caveat: "Wind-roughened floodwater can jump back above −17 dB via Bragg scattering and escape detection.",
        slide: 6,
      },
      {
        q: "Why were −17 dB and a 3 dB drop selected rather than Otsu adaptive thresholding per scene?",
        a: "In low-flood events where water occupies < 0.1% of cells (e.g. Bateshwar Aug 2022: 19 cells), bimodal histogram splitters like Otsu hallucinate artificial valleys inside bright soil histograms. Fixed physical screening (−17 dB and > 3 dB fall) behaves deterministically across sparse and severe flood regimes, though fixed rules still require validation.",
        evidence: "analysis/prepare_radar.py line 56, regional/hand_transfer_benchmark.json",
        caveat: "Threshold values were not site-calibrated against ground surveys.",
        slide: 6,
      },
    ],
  },
  {
    title: "3. Terrain Engineering & AHP Susceptibility",
    slides: [7],
    extra: [
      {
        q: "Explain how Priority-Flood HAND differs mathematically from plain elevation.",
        a: "Plain elevation `z` drops steadily from Agra (~146 m MSL) to Hamirpur (~88 m MSL), breaking cross-reach rules immediately. Priority-Flood (Barnes et al. 2014) fills sink depressions cleanly with `1e-4` gradients, traces D8 steepest-descent parent chains downstream to mapped river channels (`z_D`), and evaluates `HAND = max(0, z - z_D)` in local metres above the connected outlet.",
        evidence: "analysis/hand_and_tributaries.py lines 103-190",
        caveat: "D8 connectivity routes onto channel elevation in the DEM, which can sit slightly high where trees/water reflect off surface in DSMs.",
        slide: 7,
      },
      {
        q: "Why did standard AHP include distance, slope, TWI & flow alongside elevation—and what are AHP's limits?",
        a: "AHP lets domain reasoning score complementary physical mechanisms transparently: proximity (`41.12%`) captures lateral overbank reach, low elevation (`25.29%`) marks basins, flat slope (`13.33%`) retains slow ponding, TWI (`13.33%`) tracks runoff convergence, and flow magnitude (`6.94%`) marks major channels. Its limitation is subjective weight elicitation—even consistent matrices (`CR = 0.00406`) cannot capture non-linear feature thresholds or tributary omissions automatically.",
        evidence: "susceptibility/agra.json, susceptibility/build.py, regional/advanced_ml_benchmark_results.json",
        caveat: "AHP scores depend strictly on the analyst's pairwise matrix.",
        slide: 7,
      },
    ],
  },
  {
    title: "4. Machine Learning & Portability",
    slides: [8],
    extra: [
      {
        q: "How do Random Forest and gradient boosting (LightGBM/XGBoost) differ conceptually here?",
        a: "Random Forest grows independent deep randomized trees (`n_estimators=50..100`, `max_depth=10..12`) over bootstrapped/subset features and averages predictions to minimize variance. LightGBM and XGBoost fit shallow additive trees sequentially (`200` rounds, `lr=0.04`) targeting gradient residuals of weighted log-loss, allowing sharper separation around extreme class imbalance (1.91% positives in Agra) without losing minority patterns.",
        evidence: "analysis/hand_and_tributaries.py lines 430-450",
        caveat: "Because boosting can sharpen on noisy spatial textures, cross-reach ensemble averaging helps stabilize intermediate budgets.",
        slide: 8,
      },
      {
        q: "Why did you not simply pool all 6 reaches and train via 5-fold random pixel CV?",
        a: "Neighboring 30 m flood pixels are heavily spatially autocorrelated. Random pixel splitting places near-identical neighbors across train and test folds, producing artificially inflated ~0.99 AUCs that vanish on unseen reaches. Training solely on Agra forces true spatial portability (relative/HAND coordinates rather than Agra elevation constants).",
        evidence: "analysis/hand_and_tributaries.py, regional/study-design.txt",
        caveat: "Even geographically split models can suffer subtle retrospective feature selection when model upgrades follow inspecting earlier transfer errors.",
        slide: 8,
      },
    ],
  },
  {
    title: "5. Accuracy Assessment & Methodological Rigor",
    slides: [9],
    extra: [
      {
        q: "How many 30 m cells fit in 5 km², and how do you guard against threshold cherry-picking?",
        a: "1 cell = 30 m × 30 m = 0.0009 km², so `floor(5.0 / 0.0009) = 5,555 cells` (occupying `4.9995 km²`). Sorting scores cleanly downward and keeping complete tie strata up to 5,555 cells ensures every competing algorithm gets an exact equal-area allowance rather than cherry-picking separate probability cutoffs.",
        evidence: "analysis/geo_io.py (area_limited_recall), regional/hand_transfer_benchmark.json",
        caveat: "5,555 selected grid cells can be spatially scattered rather than forming one contiguous easy-to-drive polygon.",
        slide: 9,
      },
      {
        q: "What are you *actually* measuring accuracy against?",
        a: "Strictly against **Sentinel-1 VV possible-new-water change masks**, NOT field-surveyed water depths or official disaster claims. That proxy captures bare open-water backscatter transitions faithfully under cloud, while omitting flooded closed-canopy crops/urban blocks and flagged shore noise.",
        evidence: "analysis/prepare_radar.py, regional/hamirpur_optical_audit.json",
        caveat: "Always describe model metrics as 'agreement with Sentinel-1 historical change screening'.",
        slide: 9,
      },
    ],
  },
  {
    title: "6. Experimental Findings & Reversals",
    slides: [10, 11, 12],
    extra: [
      {
        q: "Which findings are strongly established versus remaining tentative?",
        a: "Established: (1) Under 1–10 km² limits in overbank monsoon rises, terrain + HAND ML captures ~2.4×–5.5× more radar detections than Yamuna proximity; (2) Omitting major tributaries like Betwa degrades confluence transfer catastrophically; (3) ROC-AUC hides precision collapse in rare events. Remaining hypotheses / open work: Why ~93% of Hamirpur Aug 2022 detections fell outside terrain rankings, and how well frozen rankings generalize to brand-new unseen dates verified with stratified ground observations.",
        evidence: "regional/hand_transfer_benchmark.json, regional/hamirpur_experiment_manifest.json, regional/stage_hybrid_benchmark.json",
        caveat: "Stage-hybrid thresholding near `1.0 m` fits historical behavior on 12 episodes with only 3 low-rise samples and needs fresh low-rise validation.",
        slide: 10,
      },
    ],
  },
  {
    title: "7. Practical Exposure, Routing & Scenario Modeling",
    slides: [13, 14],
    extra: [
      {
        q: "Explain how your water-level slider works in Kalpi and why it isn't a flood forecast.",
        a: "Given gauge height `H` across 22 levels (`95.0–111.0 m MSL`), `stage_inundation_simulator.py` projects a sloped hydraulic gradient surface (`0.267 m/km` longitudinal slope) through the bridge station, selects DSM pixels below that plane, and runs an 8-neighbour flood-fill strictly touching the main channel seed within 40 m. It assumes static frictionless bathtub equilibration without breach levees, bathymetry, or incoming discharge curves, so it visualizes plausible topographic exposure corridors—not a calibrated hydrodynamic forecast.",
        evidence: "analysis/stage_inundation_simulator.py, exposure/gauge_stage_inundation_curves.json",
        caveat: "Never extrapolate stage-curve road closures without surveying actual embankment heights and bridge decks.",
        slide: 14,
      },
      {
        q: "How cleanly verified are the facility & GeoNames layers on the web atlas?",
        a: "Overpass OSM facilities (`114` inside Agra raster bounds, `16` Etawah, `3` Hamirpur, `2` Auraiya, `0` Bateshwar/Kalpi) are clipped strictly inside raster boxes and clustered cleanly below zoom 15 (`>= 15` expands 100% of SVG symbols). Locally uploaded shelters are styled distinctly as hollow dashed icons ('Unverified import') so field teams never confuse user uploads with verified government relief camps, and missing CWC station coordinates are intentionally left unplotted rather than invented.",
        evidence: "frontend/src/lib/mapSymbols.ts, frontend/src/lib/markerCluster.ts, exposure/live_cwc_alert_status.json",
        caveat: "Absence of facilities in Overpass for Bateshwar/Kalpi reflects sparse OSM tagging in smaller towns, not absence of clinics on the ground.",
        slide: 13,
      },
    ],
  },
  {
    title: "8. Critical Evaluation & Research Novelty",
    slides: [2, 3, 15],
    extra: [
      {
        q: "How does your work differ from routine student AHP + flood-mapping projects?",
        a: "Typical projects compute AHP and report one in-sample AUC > 0.85 without stress testing transfer. We (1) replaced heuristic probability cutoffs with equal-area 5 km² budget benchmarking matching field capacity, (2) enforced cryptographic SHA-256 frozen manifests on holdout tests, (3) diagnosed and fixed an exact tributary failure (Yamuna–Betwa confluence) + upland HAND zero-tie bug, (4) audited label limitations via Sentinel-2 cloud checks & DSM canopy bias, and (5) linked outputs to exact Shapely-clipped WorldPop exposure & OSM graph routing in a production-grade GIS atlas.",
        evidence: "analysis/verify_outputs.py, analysis/test_extensions.py, frontend/, presentation/",
        caveat: "All unit/artifact tests verify mathematical reproducibility of saved results; full external ground truth still awaits pre-registered fieldwork.",
        slide: 15,
      },
    ],
  },
];
