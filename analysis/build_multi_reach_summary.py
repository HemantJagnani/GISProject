"""Generate comprehensive summary across all spatial and multi-event transfers, including Hamirpur tributary investigations."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def collect_summary():
    cross = json.loads((ROOT / "regional/cross_reach_transfer_comparison.json").read_text())
    fresh = json.loads((ROOT / "regional/fresh_episode_evaluation_results.json").read_text())
    hamirpur_22 = json.loads((ROOT / "reaches/hamirpur/evaluation.json").read_text())
    hamirpur_22_either = json.loads((ROOT / "reaches/hamirpur/either_river_comparison_2022.json").read_text())
    hamirpur_23 = json.loads((ROOT / "reaches/hamirpur/event-2023/evaluation.json").read_text())

    summary = {
        "title": "Lower Yamuna Spatial Transfer and Multi-Event Evaluation Summary",
        "fixed_model": "3-input Agra July 2023 Random Forest (river_relative_height, log1p(dist), log1p(slope)) vs Nearest River First",
        "spatial_transfer_new_reach": {
            "reach": hamirpur_22["reach"],
            "episode": hamirpur_22["episode"],
            "orbit": hamirpur_22["orbit"],
            "pass_direction": hamirpur_22["pass_direction"],
            "station": hamirpur_22["station"],
            "gauge_rise_m": json.loads((ROOT / "reaches/hamirpur/gauge-matches.json").read_text())["stage_change_m"],
            "valid_cells": hamirpur_22["valid_cells"],
            "radar_positive_cells": hamirpur_22["radar_positive_cells"],
            "prevalence_pct": hamirpur_22["prevalence_pct"],
            "five_km2_budget": {
                "terrain_rf_hits": hamirpur_22["five_km2_disagreement_breakdown"]["terrain_forest_hits"],
                "nearest_river_hits": hamirpur_22["five_km2_disagreement_breakdown"]["nearest_river_hits"],
                "both_found": hamirpur_22["five_km2_disagreement_breakdown"]["both_found"],
                "only_terrain_found": hamirpur_22["five_km2_disagreement_breakdown"]["only_terrain_found"],
                "only_nearest_river_found": hamirpur_22["five_km2_disagreement_breakdown"]["only_river_distance_found"],
                "both_missed": hamirpur_22["five_km2_disagreement_breakdown"]["both_missed"]
            },
            "roc_auc": hamirpur_22["roc_auc"],
            "average_precision": hamirpur_22["average_precision"]
        },
        "hamirpur_tributary_investigation": {
            "august_2022": {
                "episode": "August 2022",
                "stage_change_m": json.loads((ROOT / "reaches/hamirpur/gauge-matches.json").read_text())["stage_change_m"],
                "radar_positive_cells": hamirpur_22_either["radar_positive_cells"],
                "expected_random_hits_at_5km2": hamirpur_22_either["expected_random_hits_at_5km2"],
                "hits_5km2": {
                    "nearest_yamuna": hamirpur_22_either["five_km2_gain_loss_vs_yamuna"]["hits_nearest_yamuna"],
                    "nearest_either": hamirpur_22_either["five_km2_gain_loss_vs_yamuna"]["hits_nearest_either"],
                    "terrain_forest": hamirpur_22_either["five_km2_gain_loss_vs_yamuna"]["hits_terrain_forest"]
                },
                "river_proximity_groups": hamirpur_22_either["river_proximity_groups"],
                "gain_loss_5km2": hamirpur_22_either["five_km2_gain_loss_vs_yamuna"]
            },
            "july_2023": {
                "episode": "July 2023",
                "stage_change_m": hamirpur_23["stage_change_m"],
                "radar_positive_cells": hamirpur_23["radar_positive_cells"],
                "expected_random_hits_at_5km2": hamirpur_23["expected_random_hits_at_5km2"],
                "hits_5km2": {
                    "nearest_yamuna": hamirpur_23["five_km2_gain_loss_vs_yamuna"]["hits_nearest_yamuna"],
                    "nearest_either": hamirpur_23["five_km2_gain_loss_vs_yamuna"]["hits_nearest_either"],
                    "terrain_forest": hamirpur_23["five_km2_gain_loss_vs_yamuna"]["hits_terrain_forest"]
                },
                "river_proximity_groups": hamirpur_23["river_proximity_groups"],
                "gain_loss_5km2": hamirpur_23["five_km2_gain_loss_vs_yamuna"]
            }
        },
        "all_evaluations_ordered": []
    }
    rows = summary["all_evaluations_ordered"]
    def append(name, episode, rise, positive, terrain, river):
        rows.append(dict(reach=name, episode=episode, gauge_rise_m=rise,
                         radar_positive_cells=positive, terrain_rf_5km2_hits=terrain,
                         nearest_river_5km2_hits=river, terrain_advantage=terrain > river))

    for name, data in cross["reaches"].items():
        append(name, "July 2023", data["gauge_rise_m"], data["radar_positive_cells"],
               data["terrain_forest"]["5km2_budget"]["hits"], data["nearest_river"]["5km2_budget"]["hits"])
    for data in fresh.values():
        name = data["reach"]
        episode = data["event"]
        folder = ROOT / "reaches" / name / ("event-" + episode.split()[-1])
        rise = json.loads((folder / "gauge-matches.json").read_text())["gauge_rise_m"]
        counts = data["five_km2_disagreement_breakdown"]
        append(name, episode, rise, data["radar_positive_cells"], counts["terrain_forest_hits"], counts["nearest_river_hits"])
    section = summary["spatial_transfer_new_reach"]
    append(section["reach"], section["episode"], section["gauge_rise_m"], section["radar_positive_cells"],
           section["five_km2_budget"]["terrain_rf_hits"], section["five_km2_budget"]["nearest_river_hits"])
    append("hamirpur", "July 2023", hamirpur_23["stage_change_m"], hamirpur_23["radar_positive_cells"],
           hamirpur_23["five_km2_gain_loss_vs_yamuna"]["hits_terrain_forest"],
           hamirpur_23["five_km2_gain_loss_vs_yamuna"]["hits_nearest_yamuna"])
    return summary


def build_summary():
    summary = collect_summary()
    out_path = ROOT / "regional/multi_reach_transfer_summary.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Multi-reach transfer summary written to {out_path}")

if __name__ == "__main__":
    build_summary()
