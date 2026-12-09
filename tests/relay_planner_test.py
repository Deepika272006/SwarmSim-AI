import json
import math

from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

from backend.app.communication.mesh_network import MeshNetwork
from backend.app.communication.relay_planner import RelayPlanner


def node(north, east, battery=100):

    return SimpleNamespace(
        north=north,
        east=east,
        altitude=10.0,
        battery=battery,
        armed=True,
        failed=False
    )


def create_scenario():

    return {
        1: node(0, 10),
        2: node(0, 20),
        3: node(25, 10),
        4: node(25, 20),
        5: node(0, 30, 95)
    }


planner = RelayPlanner(
    communication_range=15.0,
    minimum_separation=5.0,
    minimum_battery=30.0
)

mesh = MeshNetwork(15.0)

results = []


def passed(name):

    results.append({
        "test": name,
        "passed": True
    })

    print("PASSED:", name)


print("=" * 60)
print("SWARMSIM AI - INTELLIGENT RELAY PLANNER")
print("=" * 60)


# TEST 1: PARTITION DETECTION

states = create_scenario()

baseline = mesh.update(states)

assert baseline["partition_count"] == 2
assert not baseline["connected"]

print("Initial partitions:", baseline["partitions"])

passed("Disconnected network detection")


# TEST 2: RELAY SELECTION

plan = planner.plan(
    states,
    workloads={5: 0},
    eligible_ids={5}
)

assert plan["status"] == "RELAY_PLAN_FOUND"

selected = plan["selected_relay"]

assert selected["drone_id"] == 5

assert selected["predicted_network"]["connected"]

print("Selected relay:", selected["drone_id"])
print("Target:", selected["target"])
print("Travel distance:", selected["travel_distance_m"])
print("Score:", selected["score"])

passed("Intelligent relay selection")


# TEST 3: CONNECTIVITY IMPROVEMENT

assert selected["reachable_pair_gain"] > 0

assert selected["predicted_network"][
    "reachable_pairs"
] == 10

print(
    "Reachable pair gain:",
    selected["reachable_pair_gain"]
)

passed("Predicted connectivity improvement")


# TEST 4: DESTINATION SEPARATION

target = selected["target"]

position = (
    target["north"],
    target["east"],
    target["altitude"]
)

distances = []

for drone_id, state in states.items():

    if drone_id == 5:
        continue

    distance = math.dist(
        position,
        (
            state.north,
            state.east,
            state.altitude
        )
    )

    distances.append(distance)

    assert distance >= 5.0

print("Minimum target separation:", min(distances))

passed("Relay destination separation")


# TEST 5: LOW BATTERY REJECTION

low_battery = create_scenario()

low_battery[5].battery = 20

result = planner.plan(
    low_battery,
    eligible_ids={5}
)

assert result["status"] == "NO_FEASIBLE_RELAY"

passed("Low battery relay rejection")


# TEST 6: FAILED DRONE REJECTION

failed = create_scenario()

failed[5].failed = True

result = planner.plan(
    failed,
    eligible_ids={5}
)

assert result["status"] == "NO_FEASIBLE_RELAY"

passed("Failed relay rejection")


# TEST 7: GROUNDED DRONE REJECTION

grounded = create_scenario()

grounded[5].armed = False
grounded[5].altitude = 0.0

result = planner.plan(
    grounded,
    eligible_ids={5}
)

assert result["status"] == "NO_FEASIBLE_RELAY"

passed("Grounded relay rejection")


# TEST 8: NETWORK RECONNECTION

restored = deepcopy(states)

restored[5].north = target["north"]
restored[5].east = target["east"]
restored[5].altitude = target["altitude"]

recovered = mesh.update(restored)

assert recovered["connected"]
assert recovered["partition_count"] == 1

assert recovered[
    "pair_reachability_percent"
] == 100.0

print("Recovered network:", recovered)

passed("Network reconnection at planned position")


# TEST 9: UNNECESSARY MOVEMENT PREVENTION

result = planner.plan(restored)

assert result["status"] == "NETWORK_ALREADY_CONNECTED"

passed("Unnecessary relay movement prevention")


# TEST 10: ORIGINAL STATE PRESERVATION

original = create_scenario()

for drone_id in states:

    assert vars(states[drone_id]) == vars(
        original[drone_id]
    )

passed("Original drone state preservation")


report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "initial_network": baseline,
    "selected_relay": selected,
    "minimum_target_separation_m": min(distances),
    "recovered_network": recovered,
    "evaluated_candidates": plan["evaluated_candidates"],
    "feasible_candidates": plan["feasible_candidates"],
    "tests": results
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/relay_planner_report.json"
).write_text(
    json.dumps(report, indent=2)
)

print("\n" + "=" * 60)
print("ALL TEN RELAY PLANNER TESTS PASSED")
print("=" * 60)

print("Initial partitions:", baseline["partition_count"])
print("Final partitions:", recovered["partition_count"])

print(
    "Initial reachability:",
    baseline["pair_reachability_percent"]
)

print(
    "Final reachability:",
    recovered["pair_reachability_percent"]
)

print("Candidates evaluated:", plan["evaluated_candidates"])
print("Feasible candidates:", plan["feasible_candidates"])

print("Report: data/relay_planner_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
