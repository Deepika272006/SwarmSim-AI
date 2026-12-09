import asyncio
import math
import time

from dataclasses import replace

from backend.app.hybrid.core.contracts import (
    DroneAdapter, Phase
)

from backend.app.hybrid.adapters.telemetry_adapters import (
    PX4TelemetryAdapter,
    LiteTelemetryAdapter
)


class MovementAdapter(DroneAdapter):

    def __init__(self, telemetry, governor):

        self.telemetry = telemetry
        self.governor = governor

        self.id = telemetry.id
        self.backend = telemetry.backend

        self.phase = Phase.GROUNDED
        self.recovery_required = False

    async def connect(self):

        if not self.snapshot().fresh(time.monotonic()):
            raise RuntimeError(
                f"{self.id}: telemetry not ready"
            )

    def snapshot(self):

        return replace(
            self.telemetry.snapshot(),
            phase=self.phase
        )

    def prepare(self):

        s = self.snapshot()

        if self.phase != Phase.GROUNDED:
            raise RuntimeError("Invalid preparation phase")

        if not s.fresh(time.monotonic()):
            raise RuntimeError("Stale telemetry")

        if s.armed or s.in_air:
            raise RuntimeError("Drone not grounded")

        if abs(s.pos[2]) > 0.5:
            raise RuntimeError("Invalid ground altitude")

        if math.hypot(*s.vel) > 0.3:
            raise RuntimeError("Drone not stationary")

        self.phase = Phase.PREFLIGHT

    def validate(self, auth):

        if auth.cmd.drone_id != self.id:
            raise RuntimeError("Wrong drone authorization")

        if not self.governor.consume(auth):
            raise RuntimeError("Invalid authorization")

        return auth.cmd

    def confirm_hover(self, target_altitude):

        s = self.snapshot()

        if (
            not s.fresh(time.monotonic())
            or not s.armed
            or not s.in_air
            or abs(s.pos[2]-target_altitude) > 0.5
            or math.hypot(*s.vel) > 0.3
        ):
            raise RuntimeError("Hover not verified")

        self.phase = Phase.NAVIGATION

    def confirm_landing(self):

        s = self.snapshot()

        if (
            s.fresh(time.monotonic())
            and not s.armed
            and not s.in_air
            and abs(s.pos[2]) <= 0.5
            and math.hypot(*s.vel) <= 0.3
        ):

            self.phase = Phase.LANDED
            self.recovery_required = False
            return True

        return False

    async def disconnect(self):

        # Shared backend lifecycle is managed centrally.
        pass


class LiteMovementAdapter(MovementAdapter):

    def __init__(self, drone_id, simulator, governor):

        super().__init__(
            LiteTelemetryAdapter(drone_id, simulator),
            governor
        )

        self.simulator = simulator
        self.drone_id = drone_id

    async def execute(self, auth):

        cmd = self.validate(auth)

        sim = self.simulator
        i = self.drone_id

        if cmd.kind == "TAKEOFF":

            self.phase = Phase.TAKEOFF
            self.recovery_required = True

            sim.arm(i)
            sim.takeoff(i, cmd.target[2])

        elif cmd.kind == "GOTO":

            east, north, altitude = cmd.target

            sim.goto(i, north, east, altitude)

            self.phase = Phase.NAVIGATION

        elif cmd.kind == "HOLD":

            sim.hold(i)
            self.phase = Phase.HOLD

        elif cmd.kind == "LAND":

            sim.land(i)
            self.phase = Phase.LANDING

        else:
            raise RuntimeError("Unsupported command")

    async def emergency_land(self):

        self.governor.abort()

        if self.confirm_landing():
            return True

        try:

            self.simulator.land(self.drone_id)
            self.phase = Phase.LANDING

        except Exception:

            self.phase = Phase.FAILED
            return False

        # Landing must be verified by the central
        # executor while simulation stepping continues.

        return self.confirm_landing()


class PX4MovementAdapter(MovementAdapter):

    def __init__(
        self, drone_id, manager,
        converter, reference_altitude,
        governor
    ):

        super().__init__(
            PX4TelemetryAdapter(
                drone_id,
                manager,
                converter,
                reference_altitude
            ),
            governor
        )

        self.drone_id = drone_id
        self.manager = manager
        self.converter = converter
        self.reference_altitude = reference_altitude

    @property
    def drone(self):

        return self.manager.drones[self.drone_id]

    async def action(self, operation, timeout=15):

        return await asyncio.wait_for(
            operation, timeout
        )

    async def verify_health(self):

        stream = self.drone.telemetry.health()

        try:
            health = await asyncio.wait_for(
                anext(stream), 5
            )
        finally:
            await stream.aclose()

        fields = (
            "is_gyrometer_calibration_ok",
            "is_accelerometer_calibration_ok",
            "is_magnetometer_calibration_ok",
            "is_local_position_ok",
            "is_global_position_ok",
            "is_home_position_ok",
            "is_armable"
        )

        if not all(
            getattr(health, f, False)
            for f in fields
        ):
            raise RuntimeError("PX4 health rejected")

        print(self.id, "HEALTH VERIFIED")

    async def execute(self, auth):

        cmd = self.validate(auth)

        if cmd.kind == "TAKEOFF":

            self.phase = Phase.TAKEOFF
            self.recovery_required = True

            await self.action(
                self.drone.action.arm()
            )

        elif cmd.kind == "GOTO":

            east, north, altitude = cmd.target

            latitude, longitude = (
                self.converter.local_to_global(
                    north, east
                )
            )

            await self.action(
                self.drone.action.goto_location(
                    latitude,
                    longitude,
                    self.reference_altitude + altitude,
                    0.0
                )
            )

            self.phase = Phase.NAVIGATION

        elif cmd.kind == "HOLD":

            await self.action(
                self.drone.action.hold()
            )

            self.phase = Phase.HOLD

        elif cmd.kind == "LAND":

            await self.action(
                self.drone.action.land()
            )

            self.phase = Phase.LANDING

        else:
            raise RuntimeError("Unsupported command")

    async def emergency_land(self):

        self.governor.abort()

        if self.confirm_landing():
            return True

        try:

            await self.action(
                self.drone.action.hold(), 5
            )

        except Exception:
            pass

        try:

            await self.action(
                self.drone.action.land(), 10
            )

            self.phase = Phase.LANDING

        except Exception:

            self.phase = Phase.FAILED
            return False

        return self.confirm_landing()
