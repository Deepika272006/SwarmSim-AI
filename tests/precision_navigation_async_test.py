import asyncio
import time

from types import SimpleNamespace

from backend.app.mission.precision_navigation import (
    PrecisionNavigation
)


class MockConverter:

    def local_to_global(self, north, east):
        return north, east

    def global_to_local(self, latitude, longitude):
        return latitude, longitude


class MockAction:

    def __init__(self):
        self.commands = []

    async def goto_location(self, lat, lon, alt, yaw):
        self.commands.append((lat, lon, alt, yaw))


class MockTelemetry:

    def __init__(self, samples):
        self.samples = samples
        self.count = 0

    async def position(self):

        for north, east, altitude in self.samples:

            await asyncio.sleep(0.1)

            self.count += 1

            yield SimpleNamespace(
                latitude_deg=north,
                longitude_deg=east,
                absolute_altitude_m=488.218 + altitude
            )


class MockDrone:

    def __init__(self, samples):
        self.action = MockAction()
        self.telemetry = MockTelemetry(samples)


def create_controller(samples):

    drone = MockDrone(samples)

    nav = PrecisionNavigation(
        drone=drone,
        converter=MockConverter(),
        reference_altitude=488.218,
        settling_time=0.3
    )

    return drone, nav


async def main():

    print("="*60)
    print("SWARMSIM AI - ASYNC NAVIGATION VALIDATION")
    print("="*60)

    print("\nTEST 1: SUCCESSFUL NAVIGATION")

    samples = [
        (20.5, 2.5, 10),
        (21.0, 2.5, 10),
        (21.3, 2.5, 10)
    ] + [(21.5, 2.5, 10)] * 8

    drone, nav = create_controller(samples)

    result = await nav.goto_waypoint(
        21.5, 2.5, 10,
        safety_check=lambda: True,
        timeout=5
    )

    assert result["status"] == "WAYPOINT_REACHED"
    assert len(drone.action.commands) == 1
    assert result["horizontal_error_m"] <= 0.25

    print("TEST 1 PASSED")

    print("\nTEST 2: SETTLING TIME ENFORCEMENT")

    drone, nav = create_controller(
        [(21.5, 2.5, 10)] * 10
    )

    start = time.monotonic()

    await nav.goto_waypoint(
        21.5, 2.5, 10,
        safety_check=lambda: True,
        timeout=5
    )

    assert time.monotonic() - start >= 0.3

    print("TEST 2 PASSED")

    print("\nTEST 3: SAFETY REJECTION BEFORE COMMAND")

    drone, nav = create_controller(samples)

    try:

        await nav.goto_waypoint(
            21.5, 2.5, 10,
            safety_check=lambda: False
        )

    except RuntimeError:
        assert len(drone.action.commands) == 0

    else:
        raise AssertionError("Unsafe command accepted")

    print("TEST 3 PASSED")

    print("\nTEST 4: SAFETY INTERRUPTION")

    drone, nav = create_controller(samples)

    try:

        await nav.goto_waypoint(
            21.5, 2.5, 10,
            safety_check=lambda: (
                drone.telemetry.count < 2
            ),
            timeout=5
        )

    except RuntimeError:
        assert len(drone.action.commands) == 1

    else:
        raise AssertionError("Safety interruption failed")

    print("TEST 4 PASSED")

    print("\nTEST 5: NAVIGATION TIMEOUT")

    drone, nav = create_controller(
        [(20.5, 2.5, 10)] * 100
    )

    try:

        await nav.goto_waypoint(
            21.5, 2.5, 10,
            safety_check=lambda: True,
            timeout=0.5
        )

    except asyncio.TimeoutError:
        pass

    else:
        raise AssertionError("Timeout failed")

    print("TEST 5 PASSED")

    print("\nTEST 6: INVALID WAYPOINT")

    drone, nav = create_controller(samples)

    try:

        await nav.goto_waypoint(
            float("nan"), 2.5, 10,
            safety_check=lambda: True
        )

    except ValueError:
        assert len(drone.action.commands) == 0

    else:
        raise AssertionError("Invalid waypoint accepted")

    print("TEST 6 PASSED")

    print("\nALL SIX ASYNC TESTS PASSED")
    print("MOCK TELEMETRY ONLY")
    print("NO REAL SIMULATOR FLIGHT COMMANDS")


if __name__ == "__main__":
    asyncio.run(main())
