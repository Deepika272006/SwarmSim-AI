from types import SimpleNamespace

from backend.app.swarm.collision_predictor import CollisionPredictor
from backend.app.swarm.avoidance_controller import AvoidanceController


predictor = CollisionPredictor()
controller = AvoidanceController()

positions = {
    1: {
        "north": 0,
        "east": 0,
        "altitude": 10,
        "vn": 2,
        "ve": 0,
        "vd": 0
    },
    2: {
        "north": 20,
        "east": 0,
        "altitude": 10,
        "vn": -2,
        "ve": 0,
        "vd": 0
    }
}

agents = {
    1: SimpleNamespace(in_air=True, connected=True),
    2: SimpleNamespace(in_air=True, connected=True)
}

predictions = predictor.predict(positions)

decisions = controller.evaluate(predictions, agents)

print("SCENARIO 1: AIRBORNE CONFLICT")

for decision in decisions:

    print(f"Priority drone: D{decision['priority_drone']:02d}")
    print(f"Yielding drone: D{decision['drone_id']:02d}")
    print(f"Action: {decision['action']}")
    print(f"Predicted distance: {decision['predicted_distance']:.2f} m")
    print(f"CPA time: {decision['cpa_time']:.2f} s")

assert len(decisions) == 1
assert decisions[0]["drone_id"] == 2

print("TEST PASSED")

print("\nSCENARIO 2: BOTH DRONES GROUNDED")

agents[1].in_air = False
agents[2].in_air = False

decisions = controller.evaluate(predictions, agents)

assert len(decisions) == 0

print("No flight avoidance requested")
print("TEST PASSED")

print("\nSCENARIO 3: ONE AIRBORNE DRONE")

agents[1].in_air = True

decisions = controller.evaluate(predictions, agents)

assert len(decisions) == 1
assert decisions[0]["drone_id"] == 1

print("Airborne drone selected to yield")
print("TEST PASSED")

print("\nSCENARIO 4: SAFE SEPARATION")

positions[2]["altitude"] = 20

predictions = predictor.predict(positions)
decisions = controller.evaluate(predictions, agents)

assert len(decisions) == 0

print("No avoidance required")
print("TEST PASSED")

print("\nALL AVOIDANCE DECISION TESTS PASSED")
