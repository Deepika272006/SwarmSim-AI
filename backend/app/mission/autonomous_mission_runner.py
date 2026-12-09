import asyncio
import math
import time

from backend.app.mission.flight_supervisor import FlightSupervisor
from backend.app.mission.mission_guard import MissionGuard
from backend.app.mission.abort_controller import AbortController
from backend.app.mission.precision_navigation import PrecisionNavigation


class AutonomousMissionRunner:

    def __init__(self, manager, converter, reference_altitude):

        self.manager = manager
        self.converter = converter
        self.reference_altitude = reference_altitude

        self.drone_id = 4
        self.drone = manager.drones[self.drone_id]

        self.start = (20.5, 2.5)
        self.target = (21.5, 2.5)

        self.target_altitude = 10.0
        self.corridor_limit = 0.5
        self.prediction_horizon = 1.0

        self.nominal_positions = {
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

        self.maximum_deviation = 0.0
        self.events = []
        self.started = False
        self.arm_attempted = False

        self.supervisor = FlightSupervisor(
            converter, reference_altitude
        )

        self.abort_controller = AbortController(
            self.drone,
            safe_prearm_rejection=self.safe_prearm_rejection
        )

        self.navigator = PrecisionNavigation(
            self.drone,
            converter,
            reference_altitude
        )

        self.guard = MissionGuard(
            self.safety_check,
            self.abort_controller,
            interval=0.25
        )

    def safe_prearm_rejection(self):

        if self.arm_attempted:
            return False

        agent = self.manager.agents[self.drone_id]

        now = time.monotonic()

        samples = (
            agent.last_heartbeat,
            agent.last_velocity_update,
            agent.last_armed_update,
            agent.last_in_air_update
        )

        fresh = all(
            math.isfinite(sample)
            and sample > 0
            and 0 <= now - sample <= 2.0
            for sample in samples
        )

        return fresh and self.stationary_before_arm()

    def record(self, event):

        self.events.append({
            "event": event,
            "timestamp": time.time()
        })

        print("MISSION:", event)

    def position(self):

        agent = self.manager.agents[self.drone_id]

        north, east = self.converter.global_to_local(
            agent.latitude,
            agent.longitude
        )

        altitude = (
            agent.absolute_altitude
            - self.reference_altitude
        )

        return north, east, altitude

    def corridor_deviation(self, north, east):

        phase = self.supervisor.phase

        if phase in ("PREFLIGHT", "TAKEOFF"):

            return math.hypot(
                north - self.start[0],
                east - self.start[1]
            )

        if phase in ("LANDING", "COMPLETE"):

            return math.hypot(
                north - self.target[0],
                east - self.target[1]
            )

        sn, se = self.start
        tn, te = self.target

        dn = tn - sn
        de = te - se

        length_squared = dn*dn + de*de

        t = (
            (north-sn)*dn + (east-se)*de
        ) / length_squared

        t = max(0.0, min(1.0, t))

        nearest_n = sn + t*dn
        nearest_e = se + t*de

        return math.hypot(
            north-nearest_n,
            east-nearest_e
        )

    def safety_check(self):

        result = self.supervisor.evaluate(
            self.manager.agents,
            active_drone=self.drone_id
        )

        if not result["approved"]:
            return False

        north, east, altitude = self.position()

        deviation = self.corridor_deviation(
            north, east
        )

        if not math.isfinite(deviation):
            return False

        self.maximum_deviation = max(
            self.maximum_deviation,
            deviation
        )

        if deviation > self.corridor_limit:

            reason = (
                f"Corridor violation: {deviation:.3f} m"
            )

            self.supervisor.aborted = True
            self.supervisor.abort_reasons.append(reason)

            print(reason)

            return False

        for drone_id, agent in self.manager.agents.items():

            if drone_id == self.drone_id:
                continue

            n, e = self.converter.global_to_local(
                agent.latitude, agent.longitude
            )

            expected_n, expected_e = self.nominal_positions[drone_id]

            error = math.hypot(
                n-expected_n, e-expected_e
            )

            speed = math.sqrt(
                agent.velocity_north**2
                + agent.velocity_east**2
                + agent.velocity_down**2
            )

            if not math.isfinite(error) or error > 0.5 or speed > 0.3:

                reason = f"D{drone_id:02d} standby violation"

                self.supervisor.aborted = True
                self.supervisor.abort_reasons.append(reason)

                print(reason)
                return False

        active = self.manager.agents[self.drone_id]

        predicted_n = north + active.velocity_north * self.prediction_horizon
        predicted_e = east + active.velocity_east * self.prediction_horizon

        predicted_deviation = self.corridor_deviation(
            predicted_n, predicted_e
        )

        if not math.isfinite(predicted_deviation) or predicted_deviation > self.corridor_limit:

            reason = f"Predicted corridor violation: {predicted_deviation:.3f} m"

            self.supervisor.aborted = True
            self.supervisor.abort_reasons.append(reason)

            print(reason)
            return False

        return True

    async def wait_until(
        self,
        condition,
        timeout,
        settling_time=0.0
    ):

        started = time.monotonic()
        deadline = started + timeout

        settled_since = None
        previous_samples = (started,) * 4
        sample_count = 0

        while time.monotonic() < deadline:

            if not self.safety_check():
                raise RuntimeError("Safety violation")

            agent = self.manager.agents[self.drone_id]

            samples = (
                agent.last_heartbeat,
                agent.last_velocity_update,
                agent.last_armed_update,
                agent.last_in_air_update
            )

            now = time.monotonic()

            fresh = all(
                math.isfinite(sample)
                and sample > 0
                and 0 <= now - sample <= 2.0
                for sample in samples
            )

            if not fresh:
                raise RuntimeError(
                    "Stale telemetry during settling"
                )

            if not condition():

                settled_since = None
                sample_count = 0
                previous_samples = (now,) * 4

            elif all(
                current > previous
                for current, previous in zip(
                    samples, previous_samples
                )
            ):

                if any(
                    current - previous > 2.0
                    for current, previous in zip(
                        samples, previous_samples
                    )
                ):
                    settled_since = None
                    sample_count = 0

                previous_samples = samples
                sample_count += 1

                if settled_since is None:
                    settled_since = now

                if (
                    sample_count >= 2
                    and now - settled_since >= settling_time
                ):
                    return

            await asyncio.sleep(0.25)

        raise TimeoutError("Mission condition timed out")

    def hover_ready(self):

        agent = self.manager.agents[self.drone_id]

        _, _, altitude = self.position()

        speed = math.sqrt(
            agent.velocity_north**2
            + agent.velocity_east**2
            + agent.velocity_down**2
        )

        return (
            agent.armed
            and agent.in_air
            and abs(altitude-self.target_altitude) <= 0.5
            and speed <= 0.3
        )

    def grounded(self):

        agent = self.manager.agents[self.drone_id]

        _, _, altitude = self.position()

        return (
            not agent.armed
            and not agent.in_air
            and abs(altitude) <= 0.5
        )

    def stationary_before_arm(self):

        agent = self.manager.agents[self.drone_id]

        speed = math.sqrt(
            agent.velocity_north**2
            + agent.velocity_east**2
            + agent.velocity_down**2
        )

        _, _, altitude = self.position()

        return (
            agent.connected
            and not agent.armed
            and not agent.in_air
            and math.isfinite(speed)
            and speed <= 0.3
            and math.isfinite(altitude)
            and abs(altitude) <= 0.5
        )

    async def verify_prearm_health(self):

        fields = (
            "is_gyrometer_calibration_ok",
            "is_accelerometer_calibration_ok",
            "is_magnetometer_calibration_ok",
            "is_local_position_ok",
            "is_global_position_ok",
            "is_home_position_ok",
            "is_armable"
        )

        stream = self.drone.telemetry.health()

        try:

            health = await asyncio.wait_for(
                anext(stream),
                timeout=5.0
            )

        finally:

            await stream.aclose()

        failed = [
            field for field in fields
            if getattr(health, field, False) is not True
        ]

        if failed:

            raise RuntimeError(
                "Pre-arm health rejected: "
                + ", ".join(failed)
            )

        print("ALL SEVEN PX4 HEALTH CHECKS PASSED")

    async def operation(self):

        self.record("PREFLIGHT_APPROVED")

        self.supervisor.set_phase("TAKEOFF")

        await asyncio.wait_for(
            self.drone.action.set_takeoff_altitude(
                self.target_altitude
            ),
            timeout=10
        )

        if not self.safety_check():
            raise RuntimeError("Unsafe before arming")

        await self.wait_until(
            self.stationary_before_arm,
            timeout=15,
            settling_time=2.0
        )

        await self.verify_prearm_health()

        if (
            not self.safety_check()
            or not self.stationary_before_arm()
        ):
            raise RuntimeError(
                "Final pre-arm verification rejected"
            )

        self.record("PREARM_HEALTH_VERIFIED")

        self.arm_attempted = True

        await asyncio.wait_for(
            self.drone.action.arm(),
            timeout=15
        )

        self.record("ARM_ACCEPTED")

        if not self.safety_check():
            raise RuntimeError("Unsafe after arming")

        await self.wait_until(
            lambda: (
                self.manager.agents[self.drone_id].armed
                and not self.manager.agents[self.drone_id].in_air
            ),
            timeout=10
        )

        if not self.safety_check():
            raise RuntimeError("Unsafe before takeoff")

        await asyncio.wait_for(
            self.drone.action.takeoff(),
            timeout=15
        )

        self.record("TAKEOFF_ACCEPTED")

        await self.wait_until(
            self.hover_ready,
            timeout=180,
            settling_time=3.0
        )

        self.record("STABLE_HOVER")

        north, east, _ = self.position()

        initial_error = math.hypot(
            north-self.target[0],
            east-self.target[1]
        )

        if initial_error <= 0.5:
            raise RuntimeError(
                "Insufficient initial waypoint distance"
            )

        self.supervisor.set_phase("NAVIGATION")

        navigation = await self.navigator.goto_waypoint(
            self.target[0],
            self.target[1],
            self.target_altitude,
            self.safety_check
        )

        arrived_n, arrived_e, _ = self.position()

        actual_displacement = math.hypot(
            arrived_n - north,
            arrived_e - east
        )

        if actual_displacement < 0.5:
            raise RuntimeError(
                "Insufficient actual horizontal displacement"
            )

        navigation["actual_displacement_m"] = actual_displacement

        self.record("WAYPOINT_REACHED")

        def arrival_stable():

            n, e, _ = self.position()

            return (
                self.hover_ready()
                and math.hypot(
                    n-self.target[0],
                    e-self.target[1]
                ) <= 0.25
            )

        await self.wait_until(
            arrival_stable,
            timeout=60,
            settling_time=3.0
        )

        self.record("ARRIVAL_STABILIZED")

        self.supervisor.set_phase("LANDING")

        await asyncio.wait_for(
            self.drone.action.land(),
            timeout=15
        )

        self.record("LAND_ACCEPTED")

        await self.wait_until(
            self.grounded,
            timeout=300,
            settling_time=3.0
        )

        self.supervisor.set_phase("COMPLETE")

        if not self.safety_check():
            raise RuntimeError("Final verification failed")

        self.record("LANDED_AND_DISARMED")

        return {
            "status": "MISSION_COMPLETED",
            "drone_id": self.drone_id,
            "navigation": navigation,
            "initial_waypoint_error_m": initial_error,
            "maximum_corridor_deviation_m":
                self.maximum_deviation,
            "minimum_separation_m":
                self.supervisor.minimum_observed,
            "minimum_predicted_separation_m":
                self.supervisor.minimum_predicted,
            "events": self.events
        }

    async def execute(self):

        if self.started:
            raise RuntimeError("Mission restart prohibited")

        self.started = True

        return await self.guard.execute(
            self.operation
        )
