import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STAGES = (
    "transfer_ahp.py",
    "check_grids.py",
    "train_advanced_ml_and_benchmark.py",
    "ahp",
    "evaluate_frozen_event.py",
    "stage_aware_modeling.py",
    "compare_gauge_models.py",
    "check_optical_corroboration.py",
    "vectorize_sar_flooding.py",
    "fetch_real_osm_roads.py",
    "compute_water_depth.py",
    "export_exposed_roads.py",
    "stage_inundation_simulator.py",
    "network_evacuation_routing.py",
    "compute_exposure.py",
    "generate_probe_grids.py",
    "build_all_reaches_map.py",
    "build_kalpi_response.py",
    "build_response_queues.py",
    "update_qgis_projects.py",
    "verify_outputs.py"
)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--from-raw-radar', action='store_true')
    raw = parser.parse_args().from_raw_radar
    
    stages_to_run = (('prepare_radar.py',) if raw else ()) + STAGES
    total_stages = len(stages_to_run)
    
    print("******************************************************************")
    print("   MASTER GIS CAPSTONE WORKFLOW PIPELINE: YAMUNA BASIN STUDY      ")
    print("******************************************************************")
    print(f"Project Working Directory: {ROOT}")
    print(f"Active Python Environment: {sys.executable}\n")

    for idx, stage in enumerate(stages_to_run, 1):
        print(f"\n[{idx}/{total_stages}] Running {stage}...", flush=True)
        command = (
            [sys.executable, "susceptibility/build.py", "susceptibility/agra.json", "pilot-data", "susceptibility/agra"]
            if stage == "ahp" else [sys.executable, str(ROOT / "analysis" / stage)]
        )
        if stage == "evaluate_frozen_event.py" and not raw:
            command.append("--reuse-radar")
        subprocess.run(
            command,
            cwd=ROOT,
            env={**os.environ, "PYTHONIOENCODING": "utf-8",
                 "PYTHONPATH": os.pathsep.join(filter(None, (str(ROOT), os.environ.get("PYTHONPATH"))))},
            check=True
        )

    print("All configured analysis stages completed.")
