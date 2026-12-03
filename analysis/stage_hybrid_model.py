"""Stage-Conditioned Hybrid Switching Model across all 6 reaches and 12 reach-episodes.

Combines:
- Low-stage regime (small gauge rise): Bank-Proximity ranking (-dist_full_rivers / near-channel)
- High-stage regime (major flood rise): Floodplain HAND + Full-River-Network Random Forest

Uses Leave-One-Reach-Out (LORO) training for the Random Forest (or fixed Agra 2023 RF for Agra)
and evaluates both a physically anchored stage gate (H0 = 1.0 m, scale = 0.25 m) and LORO-fitted gates.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from scipy.stats import rankdata
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score, roc_auc_score

from analysis.geo_io import area_limited_recall, read_geotiff
from analysis.hand_and_tributaries import _load_reach_terrain

ROOT = Path(__file__).resolve().parents[1]

EPISODES = [
    ("agra", "July 2023", 5.48, ROOT / "pilot-data/agra-possible-new-water.tif"),
    ("agra", "July 2024", 0.17, ROOT / "pilot-data/event-2024/agra-possible-new-water.tif"),
    ("bateshwar", "July 2023", 6.00, ROOT / "reaches/bateshwar/bateshwar-possible-new-water.tif"),
    ("bateshwar", "July 2024", 0.55, ROOT / "reaches/bateshwar/event-2024/bateshwar-possible-new-water.tif"),
    ("bateshwar", "August 2022", 0.21, ROOT / "reaches/bateshwar/event-2022/bateshwar-possible-new-water.tif"),
    ("etawah", "July 2023", 5.49, ROOT / "reaches/etawah/etawah-possible-new-water.tif"),
    ("auraiya", "July 2023", 1.55, ROOT / "reaches/auraiya/auraiya-possible-new-water.tif"),
    ("auraiya", "August 2022", 4.55, ROOT / "reaches/auraiya/event-2022/auraiya-possible-new-water.tif"),
    ("kalpi", "July 2023", 1.62, ROOT / "regional/kalpi-possible-new-water.tif"),
    ("kalpi", "August 2022", 5.25, ROOT / "regional/event-2022/kalpi-possible-new-water.tif"),
    ("hamirpur", "August 2022", 6.63, ROOT / "reaches/hamirpur/hamirpur-possible-new-water.tif"),
    ("hamirpur", "July 2023", 1.68, ROOT / "reaches/hamirpur/event-2023/hamirpur-possible-new-water.tif"),
]


def logistic_gate(rise_m: float, h0: float = 1.0, scale: float = 0.25) -> float:
    """Smooth weight in [0, 1] shifting from bank-proximity (0) to floodplain-terrain (1)."""
    z = max(-40.0, min(40.0, (rise_m - h0) / max(scale, 1e-6)))
    return 1.0 / (1.0 + math.exp(-z))


def _pct_rank(arr: np.ndarray) -> np.ndarray:
    if len(arr) <= 1:
        return np.zeros_like(arr, dtype=np.float32)
    return ((rankdata(arr) - 1.0) / (len(arr) - 1.0)).astype(np.float32)


def run_stage_hybrid_benchmark() -> dict:
    settings = json.loads((ROOT / "analysis/model-settings.json").read_text())
    rf_params = settings["random_forest"]
    seed = settings["seed"]

    reaches = ["agra", "bateshwar", "etawah", "auraiya", "kalpi", "hamirpur"]
    terrains = {r: _load_reach_terrain(r) for r in reaches}

    # Build base feature matrices & labels for each episode
    ep_cache = []
    for reach, ep, rise, mask_path in EPISODES:
        tr = terrains[reach]
        labels = read_geotiff(mask_path, as_float=False)["array"]
        v = (
            np.isfinite(tr["hand_river"])
            & np.isfinite(tr["hand_d8"])
            & np.isfinite(tr["dist_full_rivers"])
            & np.isfinite(tr["slope"])
            & np.isin(labels, [0, 1])
        )
        X = np.column_stack([
            tr["hand_river"][v],
            tr["hand_d8"][v],
            np.log1p(np.maximum(tr["dist_full_rivers"][v], 0.0)),
            np.log1p(np.maximum(tr["slope"][v], 0.0)),
        ])
        y = (labels[v] == 1).astype(int)
        bank_rank = _pct_rank(-tr["dist_full_rivers"][v])
        yam_rank = _pct_rank(-tr["yamuna_dist"][v])
        ep_cache.append({
            "reach": reach,
            "episode": ep,
            "rise": rise,
            "area": tr["cell_area_km2"],
            "X": X,
            "y": y,
            "bank_rank": bank_rank,
            "yam_rank": yam_rank,
        })

    # Pre-train Agra July 2023 model (used for non-Agra reaches, plus LORO multi-reach model!)
    agra_tr = [e for e in ep_cache if e["reach"] == "agra" and e["episode"] == "July 2023"][0]
    rf_agra = RandomForestClassifier(**rf_params, class_weight="balanced", random_state=seed, n_jobs=-1)
    rf_agra.fit(agra_tr["X"], agra_tr["y"])

    # Also train Leave-One-Reach-Out (LORO) multi-reach HAND RF models (sampled 8:1 per reach-episode to balance)
    rng = np.random.default_rng(seed)
    loro_models = {}
    for held_reach in reaches:
        Xs, ys = [], []
        for e in ep_cache:
            if e["reach"] == held_reach:
                continue
            pos_i = np.where(e["y"] == 1)[0]
            neg_i = np.where(e["y"] == 0)[0]
            n_neg = min(len(neg_i), max(len(pos_i) * 8, 500))
            sel = np.concatenate([pos_i, rng.choice(neg_i, size=n_neg, replace=False)])
            Xs.append(e["X"][sel])
            ys.append(e["y"][sel])
        m = RandomForestClassifier(**rf_params, class_weight="balanced", random_state=seed, n_jobs=-1)
        m.fit(np.vstack(Xs), np.concatenate(ys))
        loro_models[held_reach] = m

    # First pass: collect base scores for each episode to allow LORO tuning of (H0, scale) too
    scored_eps = []
    for e in ep_cache:
        # Strict out-of-reach prediction for terrain RF: LORO model for held-out reach
        rf_loro = loro_models[e["reach"]]
        p_loro = rf_loro.predict_proba(e["X"])[:, 1]
        p_agra = rf_agra.predict_proba(e["X"])[:, 1]
        scored_eps.append({
            **e,
            "loro_rank": _pct_rank(p_loro),
            "agra_rank": _pct_rank(p_agra),
            "p_loro": p_loro,
            "p_agra": p_agra,
        })

    # Tune (H0, scale) via Leave-One-Reach-Out maximizing total 5 km2 hits across training reaches
    grid_h0 = [0.6, 0.8, 1.0, 1.2, 1.5]
    grid_s = [0.15, 0.25, 0.4]
    evaluations = []
    totals = {"nearest_yamuna": 0, "nearest_full_rivers": 0, "agra_hand_rf": 0, "loro_hand_rf": 0, "hybrid_fixed_gate": 0, "hybrid_loro_gate": 0}

    for e in scored_eps:
        best_cfg = (1.0, 0.25)
        best_hits = -1
        for h0 in grid_h0:
            for sc in grid_s:
                tot = 0
                for tr_e in scored_eps:
                    if tr_e["reach"] == e["reach"]:
                        continue
                    w = logistic_gate(tr_e["rise"], h0, sc)
                    comb = (1.0 - w) * tr_e["bank_rank"] + w * tr_e["loro_rank"]
                    tot += area_limited_recall(comb, tr_e["y"], [5.0], tr_e["area"])[0]["hits"]
                if tot > best_hits:
                    best_hits = tot
                    best_cfg = (h0, sc)

        w_fixed = logistic_gate(e["rise"], 1.0, 0.25)
        w_loro = logistic_gate(e["rise"], best_cfg[0], best_cfg[1])

        s_hybrid_fixed = (1.0 - w_fixed) * e["bank_rank"] + w_fixed * e["loro_rank"]
        s_hybrid_loro = (1.0 - w_loro) * e["bank_rank"] + w_loro * e["loro_rank"]

        candidates = {
            "nearest_yamuna": e["yam_rank"],
            "nearest_full_rivers": e["bank_rank"],
            "agra_hand_rf": e["p_agra"],
            "loro_hand_rf": e["p_loro"],
            "hybrid_fixed_gate": s_hybrid_fixed,
            "hybrid_loro_gate": s_hybrid_loro,
        }
        m_out = {}
        for cname, sc_arr in candidates.items():
            b5 = area_limited_recall(sc_arr, e["y"], [5.0], e["area"])[0]
            totals[cname] += b5["hits"]
            m_out[cname] = {
                "roc_auc": round(float(roc_auc_score(e["y"], sc_arr)), 4),
                "average_precision": round(float(average_precision_score(e["y"], sc_arr)), 4),
                "hits_5km2": b5["hits"],
                "recall_5km2": b5["recall"],
            }
        evaluations.append({
            "reach": e["reach"],
            "episode": e["episode"],
            "gauge_rise_m": e["rise"],
            "positives": int(e["y"].sum()),
            "fixed_gate_terrain_weight": round(w_fixed, 4),
            "loro_gate_params": {"h0_m": best_cfg[0], "scale_m": best_cfg[1], "terrain_weight": round(w_loro, 4)},
            "models": m_out,
        })

    out = {
        "description": "Stage-Conditioned Hybrid Model blending Bank-Proximity (low rise) and Multi-Reach HAND RF (high rise) under strict Leave-One-Reach-Out validation",
        "total_5km2_hits_across_12_events": totals,
        "evaluations": evaluations,
    }
    (ROOT / "regional/stage_hybrid_benchmark.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    res = run_stage_hybrid_benchmark()
    print("Total 5 km2 Hits across all 12 reach-episodes:", res["total_5km2_hits_across_12_events"])
    print(f"{'Reach':10s} | {'Episode':11s} | {'Rise':6s} | {'GateW':5s} | {'NearFull':8s} | {'AgraHAND':8s} | {'LOROHAND':8s} | {'HybFixed':8s} | {'HybLORO':8s}")
    print("-" * 92)
    for ev in res["evaluations"]:
        m = ev["models"]
        print(
            f"{ev['reach']:10s} | {ev['episode']:11s} | {ev['gauge_rise_m']:+5.2f}m | {ev['fixed_gate_terrain_weight']:.2f}  | "
            f"{m['nearest_full_rivers']['hits_5km2']:8d} | {m['agra_hand_rf']['hits_5km2']:8d} | "
            f"{m['loro_hand_rf']['hits_5km2']:8d} | {m['hybrid_fixed_gate']['hits_5km2']:8d} | {m['hybrid_loro_gate']['hits_5km2']:8d}"
        )
