import time

from tests.mission_supervisor_test import (
    create_swarm,
    MockConverter
)

from backend.app.mission.flight_supervisor import (
    FlightSupervisor
)


REFERENCE = 488.218


def setup():

    agents = create_swarm()

    now = time.monotonic()

    for agent in agents.values():

        agent.last_armed_update = now
        agent.last_in_air_update = now

    supervisor = FlightSupervisor(
        MockConverter(),
        REFERENCE
    )

    return agents, supervisor


def airborne(agent, altitude):

    agent.absolute_altitude = REFERENCE + altitude
    agent.armed = True
    agent.in_air = True


def main():

    print("="*60)
    print("SWARMSIM AI - FLIGHT SUPERVISOR TEST")
    print("="*60)

    print("\nTEST 1: SAFE PREFLIGHT")

    agents, s = setup()

    assert s.is_safe(agents)

    print("TEST 1 PASSED")

    print("\nTEST 2: STALE ARMED STATE")

    agents, s = setup()

    agents[4].last_armed_update = (
        time.monotonic() - 3
    )

    assert not s.is_safe(agents)

    print("TEST 2 PASSED")

    print("\nTEST 3: STALE AIRBORNE STATE")

    agents, s = setup()

    agents[7].last_in_air_update = 0

    assert not s.is_safe(agents)

    print("TEST 3 PASSED")

    print("\nTEST 4: VALID TAKEOFF")

    agents, s = setup()

    s.set_phase("TAKEOFF")

    airborne(agents[4], 2)

    assert s.is_safe(agents)

    print("TEST 4 PASSED")

    print("\nTEST 5: VALID NAVIGATION")

    agents, s = setup()

    s.set_phase("TAKEOFF")
    s.set_phase("NAVIGATION")

    airborne(agents[4], 10)

    assert s.is_safe(agents)

    print("TEST 5 PASSED")

    print("\nTEST 6: LOW NAVIGATION ALTITUDE")

    agents, s = setup()

    s.set_phase("TAKEOFF")
    s.set_phase("NAVIGATION")

    airborne(agents[4], 3)

    assert not s.is_safe(agents)

    print("TEST 6 PASSED")

    print("\nTEST 7: EXCESSIVE ALTITUDE")

    agents, s = setup()

    s.set_phase("TAKEOFF")
    s.set_phase("NAVIGATION")

    airborne(agents[4], 15)

    assert not s.is_safe(agents)

    print("TEST 7 PASSED")

    print("\nTEST 8: VALID LANDING")

    agents, s = setup()

    s.set_phase("TAKEOFF")
    s.set_phase("NAVIGATION")
    s.set_phase("LANDING")

    airborne(agents[4], 1)

    assert s.is_safe(agents)

    print("TEST 8 PASSED")

    print("\nTEST 9: UNEXPECTED ACTIVATION")

    agents, s = setup()

    agents[6].armed = True

    assert not s.is_safe(agents)

    print("TEST 9 PASSED")

    print("\nTEST 10: COMPLETE MISSION")

    agents, s = setup()

    for phase in [
        "TAKEOFF",
        "NAVIGATION",
        "LANDING",
        "COMPLETE"
    ]:
        s.set_phase(phase)

    assert s.is_safe(agents)

    print("TEST 10 PASSED")

    print("\nTEST 11: INVALID PHASE TRANSITION")

    agents, s = setup()

    try:
        s.set_phase("NAVIGATION")

    except ValueError:
        pass

    else:
        raise AssertionError(
            "Invalid transition accepted"
        )

    print("TEST 11 PASSED")

    print("\nTEST 12: ABORT REASON PERSISTENCE")

    agents, s = setup()

    agents[4].last_armed_update = 0

    assert not s.is_safe(agents)

    agents[4].last_armed_update = time.monotonic()

    result = s.evaluate(agents)

    assert not result["approved"]
    assert result["abort_reasons"]

    print("TEST 12 PASSED")

    print("\nALL TWELVE FLIGHT SUPERVISOR TESTS PASSED")
    print("NO SIMULATOR FLIGHT COMMANDS EXECUTED")


if __name__ == "__main__":
    main()
