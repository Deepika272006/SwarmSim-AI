import subprocess
import sys
import json
import os
from pathlib import Path

root = Path.cwd()

tests = [
    "deployment_test.py",
    "batch3a_core_test.py",
    "coordinate_offline_test.py",
    "occupancy_grid_test.py",
    "frontier_detector_test.py",
    "frontier_clusterer_test.py",
    "information_gain_test.py",
    "entropy_engine_test.py",
    "astar_planner_test.py",
    "collision_predictor_test.py",
    "clearance_validator_test.py",
    "role_allocator_test.py",
    "replacement_selector_test.py",
    "distributed_map_test.py",
    "packet_engine_test.py",
    "mesh_network_test.py",
    "gossip_sync_test.py",
    "relay_planner_test.py",
    "checkpoint_store_test.py",
    "mission_configuration_test.py",
    "mission_planner_test.py",
    "swarm_drone_state_test.py",
    "swarm_map_state_test.py",
    "swarm_network_state_test.py",
    "swarm_role_state_test.py",
    "swarm_safety_state_test.py"
]

folder = root / "results/validation/regression"
folder.mkdir(parents=True, exist_ok=True)

env = os.environ.copy()
env["PYTHONPATH"] = str(root) + os.pathsep + env.get("PYTHONPATH", "")
env["MPLBACKEND"] = "Agg"

results = []

for name in tests:
    path = root / "tests" / name
    output = ""

    try:
        process = subprocess.run(
            [sys.executable, str(path)],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            timeout=90
        )

        output = process.stdout + process.stderr

        if process.returncode != 0:
            status = "FAIL"
        elif not output.strip():
            status = "UNVERIFIED"
        elif "NO TESTS RAN" in output.upper() or "RAN 0 TESTS" in output.upper():
            status = "UNVERIFIED"
        else:
            status = "EXIT_OK"

    except subprocess.TimeoutExpired:
        status = "TIMEOUT"
        output = "Exceeded 90-second limit"

    except Exception as e:
        status = "ERROR"
        output = str(e)

    (folder / (name + ".log")).write_text(output)

    results.append({
        "test": name,
        "status": status
    })

    print(f"{status:12} | {name}", flush=True)

print("\n" + "=" * 45)
print("FINAL REGRESSION SUMMARY")
print("=" * 45)

for status in [
    "EXIT_OK", "FAIL", "TIMEOUT",
    "ERROR", "UNVERIFIED"
]:
    print(
        status,
        sum(r["status"] == status for r in results)
    )

print("Total scripts:", len(results))

(folder / "summary.json").write_text(
    json.dumps(results, indent=2)
)

print("Reports:", folder)
