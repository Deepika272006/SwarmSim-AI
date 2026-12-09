import asyncio
import time
from types import SimpleNamespace

from backend.app.mission.abort_controller import AbortController


class MockTelemetry:

    def __init__(self, scenario):

        self.scenario = scenario
        self.calls = 0
        self.closed = 0

    async def armed(self):

        self.calls += 1

        try:

            if self.scenario == "temporary_timeout":
                if self.calls == 1:
                    await asyncio.sleep(60)

            elif self.scenario == "repeated_errors":
                if self.calls <= 2:
                    raise ConnectionError("Injected telemetry failure")

            elif self.scenario == "permanent_loss":
                await asyncio.sleep(60)

            elif self.scenario == "delayed_disarm":
                yield self.calls <= 3
                return

            elif self.scenario == "armed_grounded":
                yield True
                return

            yield False

        finally:
            self.closed += 1

    async def in_air(self):
        yield False


class MockAction:

    def __init__(self):
        self.commands = []

    async def hold(self):
        self.commands.append("HOLD")

    async def land(self):
        self.commands.append("LAND")


async def run_case(scenario, timeout, expected):

    print("\n" + "=" * 55)
    print("TEST:", scenario.upper())

    telemetry = MockTelemetry(scenario)
    action = MockAction()

    drone = SimpleNamespace(
        telemetry=telemetry,
        action=action
    )

    controller = AbortController(drone)

    started = time.monotonic()

    result = await controller.abort(
        "Injected recovery test",
        landing_timeout=timeout
    )

    elapsed = time.monotonic() - started

    retries = sum(
        event["event"] == "RECOVERY_TELEMETRY_RETRY"
        for event in result["events"]
    )

    assert result["landing_verified"] is expected
    assert result["restart_allowed"] is False
    assert action.commands == ["HOLD", "LAND"]
    assert telemetry.closed == telemetry.calls

    if scenario in (
        "temporary_timeout",
        "repeated_errors"
    ):
        assert retries >= 1
        assert telemetry.calls >= 2

    if scenario == "temporary_timeout":
        assert elapsed >= 5

    if scenario == "delayed_disarm":
        assert telemetry.calls >= 4

    if not expected:
        assert result["status"] == "RECOVERY_UNVERIFIED"
        assert elapsed >= timeout - 0.1

    else:
        assert result["status"] == "ABORT_COMPLETED"

    assert elapsed <= timeout + 1

    print("Attempts:", telemetry.calls)
    print("Retries:", retries)
    print("Elapsed:", round(elapsed, 3), "seconds")
    print("Status:", result["status"])
    print("TEST PASSED")


async def main():

    await run_case("temporary_timeout", 8, True)
    await run_case("repeated_errors", 5, True)
    await run_case("delayed_disarm", 5, True)
    await run_case("permanent_loss", 6, False)
    await run_case("armed_grounded", 2, False)

    print("\nALL FIVE RECOVERY RETRY TESTS PASSED")
    print("MOCK TELEMETRY ONLY")
    print("NO SIMULATOR FLIGHT COMMANDS EXECUTED")


if __name__ == "__main__":
    asyncio.run(main())
