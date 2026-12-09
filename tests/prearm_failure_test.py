import asyncio

from tests.autonomous_mission_runner_test import (
    MockManager,
    TestConverter,
    REFERENCE
)

from backend.app.mission.autonomous_mission_runner import (
    AutonomousMissionRunner
)


async def run_case(name, field=None):

    manager = MockManager()

    runner = AutonomousMissionRunner(
        manager,
        TestConverter(),
        REFERENCE
    )

    telemetry = manager.drones[4].telemetry

    if field:
        setattr(telemetry.health_state, field, False)

    if name == "HEALTH_TIMEOUT":

        async def unavailable_health():
            await asyncio.sleep(60)
            yield telemetry.health_state

        telemetry.health = unavailable_health

    if name == "MOVING_DRONE":
        manager.agents[4].velocity_north = 0.4

    task = asyncio.create_task(manager.update())

    try:

        rejected = False

        try:

            await asyncio.wait_for(
                runner.execute(),
                timeout=25
            )

        except (RuntimeError, TimeoutError) as error:

            rejected = True
            print("Rejection reason:", repr(error))

        assert rejected, "Unsafe mission accepted"

        commands = manager.action.commands

        for command in ("ARM", "TAKEOFF", "GOTO"):
            assert command not in commands, (
                f"Unsafe command executed: {command}"
            )

        assert not manager.agents[4].armed
        assert not manager.agents[4].in_air

        print("Commands:", commands)
        print("PASS:", name)

    finally:

        task.cancel()

        await asyncio.gather(
            task, return_exceptions=True
        )


async def main():

    fields = {
        "GYROSCOPE_FAILURE":
            "is_gyrometer_calibration_ok",

        "ACCELEROMETER_FAILURE":
            "is_accelerometer_calibration_ok",

        "MAGNETOMETER_FAILURE":
            "is_magnetometer_calibration_ok",

        "LOCAL_POSITION_FAILURE":
            "is_local_position_ok",

        "GLOBAL_POSITION_FAILURE":
            "is_global_position_ok",

        "HOME_POSITION_FAILURE":
            "is_home_position_ok",

        "NOT_ARMABLE":
            "is_armable"
    }

    for name, field in fields.items():

        print("\nTEST:", name)
        await run_case(name, field)

    print("\nTEST: HEALTH_TIMEOUT")
    await run_case("HEALTH_TIMEOUT")

    print("\nTEST: MOVING_DRONE")
    await run_case("MOVING_DRONE")

    print("\nALL NINE PRE-ARM FAILURE TESTS PASSED")
    print("NO ARM OR TAKEOFF COMMANDS ACCEPTED")
    print("NO SIMULATOR FLIGHT COMMANDS EXECUTED")


if __name__ == "__main__":
    asyncio.run(main())
