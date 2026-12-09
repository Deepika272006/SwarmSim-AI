import asyncio

from backend.app.mission.mission_guard import MissionGuard


class MockAbort:

    def __init__(self):
        self.aborted = False
        self.calls = 0

    async def abort(self, reason):

        self.aborted = True
        self.calls += 1

        return {
            "status": "ABORT_COMPLETED"
        }


async def main():

    print("="*60)
    print("SWARMSIM AI - MISSION GUARD TEST")
    print("="*60)

    print("\nTEST 1: NORMAL MISSION")

    abort = MockAbort()
    guard = MissionGuard(lambda: True, abort)

    async def normal():

        await asyncio.sleep(0.2)
        return "COMPLETED"

    assert await guard.execute(normal) == "COMPLETED"
    assert abort.calls == 0

    print("TEST 1 PASSED")

    print("\nTEST 2: PREFLIGHT REJECTION")

    abort = MockAbort()
    guard = MissionGuard(lambda: False, abort)

    try:
        await guard.execute(normal)

    except RuntimeError:
        assert guard.aborted
        assert abort.calls == 0

    else:
        raise AssertionError("Unsafe mission accepted")

    print("TEST 2 PASSED")

    print("\nTEST 3: ACTIVE MISSION INTERRUPTION")

    state = {"safe": True, "cancelled": False}

    abort = MockAbort()

    guard = MissionGuard(
        lambda: state["safe"],
        abort,
        interval=0.05
    )

    async def unsafe_mission():

        try:

            await asyncio.sleep(0.1)
            state["safe"] = False
            await asyncio.sleep(10)

        finally:

            state["cancelled"] = True

    try:
        await guard.execute(unsafe_mission)

    except RuntimeError:

        assert state["cancelled"]
        assert abort.calls == 1
        assert guard.aborted

    else:
        raise AssertionError("Safety interruption failed")

    print("TEST 3 PASSED")

    print("\nTEST 4: RESTART REJECTION")

    state["safe"] = True

    try:
        await guard.execute(normal)

    except RuntimeError:
        assert abort.calls == 1

    else:
        raise AssertionError("Unsafe restart accepted")

    print("TEST 4 PASSED")

    print("\nTEST 5: NAVIGATION FAILURE RECOVERY")

    abort = MockAbort()
    guard = MissionGuard(lambda: True, abort)

    async def failed_mission():

        raise RuntimeError("Navigation timeout")

    try:
        await guard.execute(failed_mission)

    except RuntimeError:
        assert abort.calls == 1
        assert guard.aborted

    else:
        raise AssertionError("Recovery failed")

    print("TEST 5 PASSED")

    print("\nALL FIVE INTEGRATION TESTS PASSED")
    print("NO SIMULATOR FLIGHT COMMANDS EXECUTED")


if __name__ == "__main__":
    asyncio.run(main())
