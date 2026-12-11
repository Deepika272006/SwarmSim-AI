from copy import deepcopy

from backend.app.mapping.virtual_environment import (
    VirtualEnvironment
)

from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)

from backend.app.exploration.autonomous_exploration_mission import (
    AutonomousExplorationMission
)

from backend.app.storage.swarm_state_serializer import (
    capture, restore
)

from backend.app.storage.swarm_mission_progress import (
    MissionProgress
)

lat = 20.722450
lon = 79.189453

environment = VirtualEnvironment.from_deployment(
    lat, lon, "rural"
)

environment.source = "OpenStreetMap"
environment.geographical_available = True

environment.obstacles = [
    {
        "name": "TEST_BUILDING",
        "north_min": 40,
        "north_max": 50,
        "east_min": 30,
        "east_max": 40
    }
]

engine = UnifiedMissionEngine(
    CoordinateConverter(lat, lon),
    0.0,
    continuous_mode=True,
    autonomous_exploration=True,
    environment=environment
)

mission = AutonomousExplorationMission(engine)

state = capture(mission, MissionProgress())

assert state["environment_source"] == "OpenStreetMap"

print("PASS 1: Environment source captured")

restored, progress = restore(deepcopy(state))

env = restored.engine.environment

assert env.obstacles == environment.obstacles

print("PASS 2: Exact geographical geometry restored")

assert env.source == "OpenStreetMap"
assert env.geographical_available

print("PASS 3: Environment metadata restored")

assert restored.engine.sim.converter.origin_lat == lat
assert restored.engine.sim.converter.origin_lon == lon

print("PASS 4: Geographical origin preserved")

assert len(restored.engine.sim.states) == 10

print("PASS 5: All ten drones restored")

assert env.is_occupied(45, 35)
assert not env.is_occupied(80, 80)

print("PASS 6: Restored obstacle detection")

bad = deepcopy(state)

bad["environment_obstacles"][0]["north_min"] = 1000

try:

    restore(bad)

except ValueError:

    print("PASS 7: Invalid geometry rejected")

else:

    raise AssertionError("Invalid geometry accepted")

print("=" * 60)
print("ALL GEOGRAPHICAL CHECKPOINT TESTS PASSED")
print("=" * 60)
