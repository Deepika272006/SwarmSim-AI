import time

from types import SimpleNamespace

from backend.app.mission.mission_supervisor import (
    MissionSupervisor
)


class MockConverter:

    def global_to_local(self, latitude, longitude):
        return latitude, longitude


def create_swarm():

    agents = {}

    for i in range(1, 11):

        agents[i] = SimpleNamespace(
            connected=True,
            latitude=float((i-1)//5)*10,
            longitude=float((i-1)%5)*10,
            absolute_altitude=488.218,
            velocity_north=0.0,
            velocity_east=0.0,
            velocity_down=0.0,
            last_velocity_update=time.monotonic(),
            heartbeat_age=lambda: 0.1,
            armed=False,
            in_air=False
        )

    return agents


def supervisor():

    return MissionSupervisor(
        MockConverter(),
        488.218
    )


def main():

    print("="*60)
    print("SWARMSIM AI - MISSION SAFETY SUPERVISOR")
    print("="*60)

    print("\nTEST 1: HEALTHY SWARM")

    agents = create_swarm()
    s = supervisor()

    result = s.evaluate(agents)

    assert result["approved"]
    assert result["validated_pairs"] == 45
    assert result["minimum_separation_m"] == 10

    print("TEST 1 PASSED")

    print("\nTEST 2: DISCONNECTED DRONE")

    agents = create_swarm()
    agents[3].connected = False

    assert not supervisor().is_safe(agents)

    print("TEST 2 PASSED")

    print("\nTEST 3: STALE TELEMETRY")

    agents = create_swarm()
    agents[5].heartbeat_age = lambda: 3.0

    assert not supervisor().is_safe(agents)

    print("TEST 3 PASSED")

    print("\nTEST 4: SEPARATION WARNING")

    agents = create_swarm()
    agents[2].longitude = 5.5

    result = supervisor().evaluate(agents)

    assert not result["approved"]
    assert result["minimum_separation_m"] == 5.5

    print("TEST 4 PASSED")

    print("\nTEST 5: GEOFENCE VIOLATION")

    agents = create_swarm()
    agents[4].latitude = 110.0

    assert not supervisor().is_safe(agents)

    print("TEST 5 PASSED")

    print("\nTEST 6: UNEXPECTED DRONE ACTIVATION")

    agents = create_swarm()
    agents[7].armed = True

    assert not supervisor().is_safe(agents)

    print("TEST 6 PASSED")

    print("\nTEST 7: INVALID TELEMETRY")

    agents = create_swarm()
    agents[4].latitude = float("nan")

    assert not supervisor().is_safe(agents)

    print("TEST 7 PASSED")

    print("\nTEST 8: ABORT LATCH")

    agents = create_swarm()
    s = supervisor()

    agents[3].connected = False
    assert not s.is_safe(agents)

    agents[3].connected = True

    assert not s.is_safe(agents)
    assert s.aborted

    print("TEST 8 PASSED")

    print("\nALL EIGHT SUPERVISOR TESTS PASSED")
    print("NO FLIGHT COMMANDS EXECUTED")


if __name__ == "__main__":
    main()
