import asyncio

from backend.app.mission.abort_controller import (
    AbortController
)


class MockAction:

    def __init__(
        self,
        hold_failure=False,
        land_failure=False
    ):

        self.commands = []
        self.hold_failure = hold_failure
        self.land_failure = land_failure

    async def hold(self):

        self.commands.append("HOLD")

        if self.hold_failure:
            raise RuntimeError("Mock hold failure")

    async def land(self):

        self.commands.append("LAND")

        if self.land_failure:
            raise RuntimeError("Mock landing failure")


class MockTelemetry:

    def __init__(self, landed=True):

        self.landed = landed

    async def armed(self):

        yield not self.landed

    async def in_air(self):

        yield not self.landed


class MockDrone:

    def __init__(
        self,
        hold_failure=False,
        land_failure=False,
        landed=True
    ):

        self.action = MockAction(
            hold_failure,
            land_failure
        )

        self.telemetry = MockTelemetry(landed)


async def main():

    print("="*60)
    print("SWARMSIM AI - ABORT CONTROLLER TEST")
    print("="*60)

    print("\nTEST 1: NORMAL ABORT")

    drone = MockDrone()
    controller = AbortController(drone)

    result = await controller.abort(
        "Separation warning"
    )

    assert result["status"] == "ABORT_COMPLETED"
    assert drone.action.commands == ["HOLD", "LAND"]
    assert result["landing_verified"]

    print("TEST 1 PASSED")

    print("\nTEST 2: HOLD FAILURE FALLBACK")

    drone = MockDrone(hold_failure=True)
    controller = AbortController(drone)

    result = await controller.abort(
        "Telemetry warning"
    )

    assert not result["hold_accepted"]
    assert result["land_accepted"]
    assert result["landing_verified"]

    print("TEST 2 PASSED")

    print("\nTEST 3: LAND COMMAND FAILURE")

    drone = MockDrone(
        land_failure=True,
        landed=False
    )

    controller = AbortController(drone)

    result = await controller.abort(
        "Navigation failure",
        landing_timeout=1
    )

    assert not result["land_accepted"]
    assert not result["landing_verified"]
    assert result["status"] == "RECOVERY_UNVERIFIED"

    print("TEST 3 PASSED")

    print("\nTEST 4: DUPLICATE ABORT PREVENTION")

    drone = MockDrone()
    controller = AbortController(drone)

    first = await controller.abort("First warning")
    second = await controller.abort("Second warning")

    assert first == second
    assert drone.action.commands == ["HOLD", "LAND"]

    print("TEST 4 PASSED")

    print("\nTEST 5: LANDING VERIFICATION TIMEOUT")

    drone = MockDrone(landed=False)
    controller = AbortController(drone)

    result = await controller.abort(
        "Emergency landing",
        landing_timeout=1
    )

    assert result["land_accepted"]
    assert not result["landing_verified"]
    assert result["status"] == "RECOVERY_UNVERIFIED"

    print("TEST 5 PASSED")

    print("\nTEST 6: RESTART PREVENTION")

    drone = MockDrone()
    controller = AbortController(drone)

    result = await controller.abort(
        "Geofence violation"
    )

    assert controller.aborted
    assert not result["restart_allowed"]

    print("TEST 6 PASSED")

    print("\nALL SIX ABORT CONTROLLER TESTS PASSED")
    print("MOCK TELEMETRY ONLY")
    print("NO SIMULATOR FLIGHT COMMANDS EXECUTED")


if __name__ == "__main__":
    asyncio.run(main())
