import math

from tests.mission_supervisor_test import (
    create_swarm,
    MockConverter
)

from backend.app.mission.predictive_supervisor import (
    PredictiveSupervisor
)


def supervisor():

    return PredictiveSupervisor(
        MockConverter(),
        488.218
    )


def main():

    print("="*60)
    print("SWARMSIM AI - PREDICTIVE SAFETY TEST")
    print("="*60)

    print("\nTEST 1: STATIONARY SAFE SWARM")

    agents = create_swarm()
    s = supervisor()

    result = s.evaluate(agents)

    assert result["approved"]
    assert result["predicted_pairs"] == 45
    assert result["minimum_predicted_separation_m"] == 10

    print("TEST 1 PASSED")

    print("\nTEST 2: APPROACHING DRONE")

    agents = create_swarm()

    agents[4].velocity_east = -1.0

    result = supervisor().evaluate(agents)

    assert result["minimum_separation_m"] == 10
    assert result["minimum_predicted_separation_m"] < 6
    assert not result["approved"]

    print("Current separation:",
          result["minimum_separation_m"])

    print("Predicted separation:",
          result["minimum_predicted_separation_m"])

    print("TEST 2 PASSED")

    print("\nTEST 3: EARLY WARNING MARGIN")

    agents = create_swarm()

    agents[4].velocity_east = -0.45

    result = supervisor().evaluate(agents)

    assert math.isclose(
        result["minimum_predicted_separation_m"],
        5.5,
        abs_tol=0.001
    )

    assert not result["approved"]

    print("TEST 3 PASSED")

    print("\nTEST 4: SAFE SLOW MOVEMENT")

    agents = create_swarm()

    agents[4].velocity_east = -0.2

    result = supervisor().evaluate(agents)

    assert result["approved"]

    assert math.isclose(
        result["minimum_predicted_separation_m"],
        8.0,
        abs_tol=0.001
    )

    print("TEST 4 PASSED")

    print("\nTEST 5: VERTICAL APPROACH")

    agents = create_swarm()

    agents[4].latitude = agents[3].latitude
    agents[4].longitude = agents[3].longitude

    agents[4].absolute_altitude = 498.218
    agents[4].velocity_down = 1.0

    agents[4].armed = True
    agents[4].in_air = True

    result = supervisor().evaluate(agents)

    assert result["minimum_separation_m"] >= 9.99
    assert result["minimum_predicted_separation_m"] < 6
    assert not result["approved"]

    print("TEST 5 PASSED")

    print("\nTEST 6: STALE TELEMETRY REJECTION")

    agents = create_swarm()

    agents[4].heartbeat_age = lambda: 3.0

    result = supervisor().evaluate(agents)

    assert not result["approved"]
    assert result["predicted_pairs"] == 0

    print("TEST 6 PASSED")

    print("\nTEST 7: PREDICTIVE ABORT LATCH")

    agents = create_swarm()
    s = supervisor()

    agents[4].velocity_east = -1.0

    assert not s.is_safe(agents)

    agents[4].velocity_east = 0.0

    assert not s.is_safe(agents)
    assert s.aborted

    print("TEST 7 PASSED")

    print("\nALL SEVEN PREDICTIVE TESTS PASSED")
    print("NO SIMULATOR FLIGHT COMMANDS EXECUTED")


if __name__ == "__main__":
    main()
