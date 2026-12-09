import asyncio
import time

from types import SimpleNamespace

from tests.mission_supervisor_test import (
    create_swarm,
    MockConverter
)

from backend.app.mission.autonomous_mission_runner import (
    AutonomousMissionRunner
)


REFERENCE = 488.218


class MockAction:

    def __init__(self, manager):

        self.manager = manager
        self.agent = manager.agents[4]
        self.commands = []
        self.takeoff_altitude = 10.0
        self.fail_navigation = False
        self.corridor_failure = False

    async def set_takeoff_altitude(self, altitude):

        self.commands.append("SET_ALTITUDE")
        self.takeoff_altitude = altitude

    async def arm(self):

        self.commands.append("ARM")
        self.agent.armed = True

    async def takeoff(self):

        self.commands.append("TAKEOFF")

        self.agent.in_air = True

        self.agent.absolute_altitude = (
            REFERENCE + self.takeoff_altitude
        )

    async def goto_location(
        self, latitude, longitude, altitude, yaw
    ):

        self.commands.append("GOTO")

        if self.fail_navigation:
            raise RuntimeError("Injected navigation failure")

        self.agent.latitude = latitude
        self.agent.longitude = longitude
        self.agent.absolute_altitude = altitude

        if self.corridor_failure:
            self.agent.longitude += 1.0

    async def hold(self):

        self.commands.append("HOLD")

    async def land(self):

        self.commands.append("LAND")

        self.agent.absolute_altitude = REFERENCE
        self.agent.armed = False
        self.agent.in_air = False


class MockTelemetry:

    def __init__(self, agent):

        self.agent = agent

        self.health_state = SimpleNamespace(
            is_gyrometer_calibration_ok=True,
            is_accelerometer_calibration_ok=True,
            is_magnetometer_calibration_ok=True,
            is_local_position_ok=True,
            is_global_position_ok=True,
            is_home_position_ok=True,
            is_armable=True
        )

    async def health(self):

        yield self.health_state

    async def position(self):

        while True:

            yield SimpleNamespace(
                latitude_deg=self.agent.latitude,
                longitude_deg=self.agent.longitude,
                absolute_altitude_m=self.agent.absolute_altitude
            )

            await asyncio.sleep(0.1)

    async def armed(self):

        yield self.agent.armed

    async def in_air(self):

        yield self.agent.in_air


class TestConverter(MockConverter):

    def local_to_global(self, north, east):

        return north, east


class MockManager:

    def __init__(self):

        self.agents = create_swarm()

        positions = {
            1: (8.5, 2.5),
            2: (-0.5, 2.5),
            3: (-6.5, 9.5),
            4: (20.5, 2.5),
            5: (14.5, 9.5),
            6: (20.5, 17.5),
            7: (4.5, 24.5),
            8: (5.5, 11.5),
            9: (-1.5, 17.5),
            10: (11.5, 18.5)
        }

        for drone_id, agent in self.agents.items():

            agent.latitude, agent.longitude = positions[drone_id]

            agent.absolute_altitude = REFERENCE
            agent.armed = False
            agent.in_air = False

            agent.velocity_north = 0.0
            agent.velocity_east = 0.0
            agent.velocity_down = 0.0

        self.action = MockAction(self)

        self.drones = {
            4: SimpleNamespace(
                action=self.action,
                telemetry=MockTelemetry(self.agents[4])
            )
        }

        self.refresh()

    def refresh(self):

        now = time.monotonic()

        for agent in self.agents.values():

            agent.last_heartbeat = now
            agent.heartbeat_age = (
                lambda a=agent:
                time.monotonic() - a.last_heartbeat
            )
            agent.last_velocity_update = now
            agent.last_armed_update = now
            agent.last_in_air_update = now

    async def update(self):

        while True:

            self.refresh()

            await asyncio.sleep(0.1)


async def run_case(case):

    manager = MockManager()

    runner = AutonomousMissionRunner(
        manager,
        TestConverter(),
        REFERENCE
    )

    runner.navigator.settling_time = 0.3

    telemetry_task = asyncio.create_task(
        manager.update()
    )

    try:

        if case == "PREFLIGHT_FAILURE":
            manager.agents[2].connected = False

        if case == "NAVIGATION_FAILURE":
            manager.action.fail_navigation = True

        if case == "CORRIDOR_FAILURE":
            manager.action.corridor_failure = True

        try:

            result = await asyncio.wait_for(
                runner.execute(),
                timeout=30
            )

        except RuntimeError:

            if case == "SUCCESS":
                raise

            if case == "PREFLIGHT_FAILURE":

                assert manager.action.commands == []

            else:

                assert runner.abort_controller.aborted

                assert "HOLD" in manager.action.commands
                assert "LAND" in manager.action.commands

                assert runner.abort_controller.result[
                    "landing_verified"
                ]

                assert not manager.agents[4].armed
                assert not manager.agents[4].in_air

                if case == "CORRIDOR_FAILURE":
                    assert runner.maximum_deviation > 0.5

        else:

            assert case == "SUCCESS"
            assert result["status"] == "MISSION_COMPLETED"

            assert runner.supervisor.phase == "COMPLETE"

            assert result[
                "maximum_corridor_deviation_m"
            ] <= 0.5

            assert result["navigation"][
                "horizontal_error_m"
            ] <= 0.25

            assert not manager.agents[4].armed
            assert not manager.agents[4].in_air

            assert manager.action.commands == [
                "SET_ALTITUDE",
                "ARM",
                "TAKEOFF",
                "GOTO",
                "LAND"
            ]

            print("Mission result:", result)

        commands_before = list(
            manager.action.commands
        )

        try:

            await runner.execute()

        except RuntimeError:

            pass

        else:

            raise AssertionError(
                "Mission restart was incorrectly allowed"
            )

        assert manager.action.commands == commands_before

        print("Commands:", manager.action.commands)
        print(case, "PASSED")

    finally:

        telemetry_task.cancel()

        await asyncio.gather(
            telemetry_task,
            return_exceptions=True
        )


async def main():

    print("="*60)
    print("SWARMSIM AI - AUTONOMOUS MISSION INTEGRATION")
    print("="*60)

    cases = [
        "SUCCESS",
        "PREFLIGHT_FAILURE",
        "NAVIGATION_FAILURE",
        "CORRIDOR_FAILURE"
    ]

    for index, case in enumerate(cases, 1):

        print(f"\nTEST {index}: {case}")

        await run_case(case)

    print("\nALL FOUR INTEGRATION TESTS PASSED")
    print("MISSION RESTART PROTECTION VERIFIED")
    print("NO REAL SIMULATOR FLIGHT COMMANDS EXECUTED")


if __name__ == "__main__":

    asyncio.run(main())
