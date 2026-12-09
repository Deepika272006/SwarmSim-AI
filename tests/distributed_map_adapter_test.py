import json
import math
import numpy as np

from pathlib import Path

from backend.app.communication.distributed_map import (
    DistributedMap
)

from backend.app.exploration.distributed_map_adapter import (
    DistributedMapAdapter
)

from backend.app.exploration.entropy_engine import (
    EntropyEngine
)

from backend.app.exploration.frontier_detector import (
    FrontierDetector
)

from backend.app.exploration.information_gain import (
    InformationGain
)


results = []


def passed(name):

    results.append(name)

    print("PASSED:", name)


print("=" * 60)
print("SWARMSIM AI - DISTRIBUTED EXPLORATION ADAPTER")
print("=" * 60)


local_map = DistributedMap(1)

adapter = DistributedMapAdapter(local_map)

entropy = EntropyEngine()

frontier = FrontierDetector()

gain = InformationGain()


# TEST 1: MAP DIMENSIONS

p = adapter.get_probability_map()

assert p.shape == (200, 200)

passed("Distributed map dimensions")


# TEST 2: UNKNOWN PROBABILITY

assert np.all(p == 0.5)

assert adapter.get_unknown_mask().all()

passed("Unknown cell probability preservation")


# TEST 3: FREE AND OCCUPIED EVIDENCE

local_map.observe(
    70, 70, False, 0.8
)

local_map.observe(
    71, 70, True, 0.8
)

p = adapter.get_probability_map()

assert math.isclose(p[70, 70], 0.2)

assert math.isclose(p[71, 70], 0.8)

assert p[72, 70] == 0.5

passed("Free and occupied evidence conversion")


# TEST 4: CONFLICTING EVIDENCE

local_map.observe(
    72, 72, True, 0.8
)

local_map.observe(
    72, 72, False, 0.8
)

p = adapter.get_probability_map()

assert math.isclose(p[72, 72], 0.5)

assert adapter.get_observed_mask()[72, 72]

assert not adapter.get_unknown_mask()[72, 72]

passed("Observed uncertainty distinguished from unknown space")


# TEST 5: COORDINATE CONVERSION

north, east = adapter.grid_to_world(
    70, 70
)

assert (north, east) == (20.5, 20.5)

assert adapter.world_to_grid(
    north, east
) == (70, 70)

assert adapter.world_to_grid(
    -50.1, 0
) is None

assert adapter.world_to_grid(
    150, 0
) is None

assert adapter.world_to_grid(
    float("nan"), 0
) is None

passed("Coordinate conversion and boundary protection")


# TEST 6: ENTROPY COMPATIBILITY

entropy_map = entropy.get_entropy_map(
    adapter
)

assert entropy_map.shape == (200, 200)

assert math.isclose(
    entropy_map[0, 0],
    1.0
)

assert entropy_map[70, 70] < 1.0

assert entropy_map[71, 70] < 1.0

passed("Entropy engine compatibility")


# TEST 7: FRONTIER COMPATIBILITY

frontier_mask = frontier.detect(
    adapter.get_probability_map()
)

assert frontier_mask[70, 70]

assert not frontier_mask[71, 70]

assert not frontier_mask[0, 0]

candidates = frontier.get_candidates(
    adapter.get_probability_map(),
    adapter
)

assert any(
    item["row"] == 70
    and item["col"] == 70
    for item in candidates
)

passed("Frontier detection compatibility")


# TEST 8: INFORMATION GAIN

gain_map = gain.get_gain_map(adapter)

assert gain_map.shape == (200, 200)

assert np.all(gain_map >= 0)

assert gain_map[0, 0] > gain_map[70, 70]

region = gain.estimate_region_gain(
    adapter,
    north=20.5,
    east=20.5,
    radius=20.0
)

assert region["estimated_gain_bits"] > 0

assert region["cells_in_range"] > 0

passed("Information gain estimation compatibility")


# TEST 9: INDEPENDENT DRONE KNOWLEDGE

remote_map = DistributedMap(2)

remote_adapter = DistributedMapAdapter(
    remote_map
)

assert remote_adapter.get_probability_map()[
    70, 70
] == 0.5

assert math.isclose(
    adapter.get_probability_map()[70, 70],
    0.2
)

passed("Independent drone map isolation")


# TEST 10: RECEIVED EVIDENCE UPDATE

payload = local_map.export_missing(
    remote_map.known_ids()
)

remote_map.merge(payload)

assert np.array_equal(
    adapter.get_probability_map(),
    remote_adapter.get_probability_map()
)

assert np.array_equal(
    adapter.get_observed_mask(),
    remote_adapter.get_observed_mask()
)

passed("Automatic adaptation after distributed map merge")


# TEST 11: READ-ONLY MAP PROTECTION

before = local_map.snapshot()

matrix = adapter.get_probability_map()

matrix[70, 70] = 1.0

assert local_map.snapshot() == before

assert math.isclose(
    adapter.get_probability_map()[70, 70],
    0.2
)

passed("Probability matrix isolation from stored evidence")


# TEST 12: LIVE MAP UPDATE

local_map.observe(
    80, 80, False, 0.8
)

assert math.isclose(
    adapter.get_probability_map()[80, 80],
    0.2
)

assert remote_adapter.get_probability_map()[
    80, 80
] == 0.5

passed("Live local map update without shared-state leakage")


# GENERATE REPORT

report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "map_dimensions": [200, 200],
    "map_statistics": adapter.get_statistics(),
    "entropy_statistics":
        entropy.get_statistics(adapter),
    "frontier_candidates": len(
        frontier.get_candidates(
            adapter.get_probability_map(),
            adapter
        )
    ),
    "information_gain": region,
    "tests": results
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/distributed_map_adapter_report.json"
).write_text(
    json.dumps(
        report,
        indent=2,
        allow_nan=False
    )
)

print("\n" + "=" * 60)
print("ALL TWELVE MAP ADAPTER TESTS PASSED")
print("=" * 60)

print("Map dimensions:", p.shape)
print("Total cells:", p.size)
print("Entropy:", report["entropy_statistics"])
print("Frontier candidates:", report["frontier_candidates"])
print("Estimated regional gain:", region)
print("Independent local maps: VERIFIED")
print("Report: data/distributed_map_adapter_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
