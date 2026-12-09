import asyncio
import math
import time

from backend.app.hybrid.core.contracts import (
    Cmd, Denial
)

from backend.app.hybrid.core.prediction import (
    evaluate_swarm
)


class HybridExecutor:

    def __init__(
        self, registry, governor,
        adapters, simulator
    ):

        self.registry = registry
        self.governor = governor

        self.adapters = {
            a.id: a for a in adapters
        }

        self.simulator = simulator
        self.governor.simulator = simulator
        self.previous = time.monotonic()

        self.events = []
        self.pairs_checked = 0
        self.minimum_gap = math.inf

    def record(self, event):

        self.events.append({
            "event": event,
            "timestamp": time.time()
        })

        print("HYBRID:", event)

    def refresh(self, recovery=False):

        current = time.monotonic()
        dt = current - self.previous
        self.previous = current

        if dt > 1.0 and not recovery:
            raise RuntimeError("Hybrid clock stalled")

        if dt > 0:
            self.simulator.step(min(dt, 0.1)
                                if recovery else dt)

        self.registry.publish_many([
            a.snapshot()
            for a in self.adapters.values()
        ])

        _, states = self.registry.snapshot()

        t = time.monotonic()

        if not self.registry.complete():
            raise RuntimeError("Incomplete swarm")

        if recovery:
            return states

        for s in states.values():

            if not s.fresh(t):
                raise RuntimeError(
                    f"{s.id}: stale telemetry"
                )

            if not self.governor.inside_fence(s.pos):
                raise RuntimeError(
                    f"{s.id}: geofence violation"
                )

        targets = {}

        for i, drone in self.simulator.states.items():

            if drone.armed and not drone.failed:

                targets[f"D{i:02d}"] = (
                    drone.target_east,
                    drone.target_north,
                    drone.target_altitude
                )

        result = evaluate_swarm(
            states, t, targets=targets,
            horizontal_speed=self.simulator.horizontal_speed,
            vertical_speed=self.simulator.vertical_speed
        )

        if result["pairs_checked"] != 45:
            raise RuntimeError("Incomplete pair checks")

        self.pairs_checked += 45

        gap = result["minimum_predicted_gap_m"]

        if gap is not None:
            self.minimum_gap = min(
                self.minimum_gap, gap
            )

        if not result["approved"]:
            raise RuntimeError(
                f"Collision risk: {result}"
            )

        return states

    async def command(self, cmd):

        adapter = self.adapters[cmd.drone_id]

        # PX4 movement remains disabled until
        # continuous RTF and final arm authorization
        # are implemented.

        if adapter.backend == "px4":
            raise RuntimeError(
                "PX4 movement not enabled"
            )

        self.refresh()

        auth = self.governor.authorize(cmd)

        if isinstance(auth, Denial):
            raise RuntimeError(str(auth.reasons))

        await adapter.execute(auth)

        self.record(
            f"{cmd.drone_id}_{cmd.kind}_ACCEPTED"
        )

    async def wait_until(
        self, condition,
        timeout=60, settle=2
    ):

        deadline = time.monotonic() + timeout
        stable_since = None

        while time.monotonic() < deadline:

            states = self.refresh()

            if condition(states):

                if stable_since is None:
                    stable_since = time.monotonic()

                if time.monotonic()-stable_since >= settle:
                    return

            else:
                stable_since = None

            await asyncio.sleep(0.1)

        raise TimeoutError("Movement verification timeout")

    async def recover(self, drone_id):

        self.governor.abort()

        adapter = self.adapters[drone_id]

        await adapter.emergency_land()

        deadline = time.monotonic() + 120

        while time.monotonic() < deadline:

            self.refresh(recovery=True)

            if adapter.confirm_landing():

                self.record(
                    f"{drone_id}_RECOVERY_VERIFIED"
                )

                return True

            await asyncio.sleep(0.1)

        self.record(
            f"{drone_id}_RECOVERY_UNVERIFIED"
        )

        return False

    async def run_lite_mission(self, drone_id):

        adapter = self.adapters[drone_id]

        if adapter.backend != "lite":
            raise RuntimeError("Lite mission only")

        try:

            self.refresh()

            adapter.prepare()

            start = adapter.snapshot().pos

            target = (
                start[0],
                start[1]+1,
                10.0
            )

            await self.command(
                Cmd(
                    drone_id,
                    "TAKEOFF",
                    (start[0], start[1], 10.0)
                )
            )

            await self.wait_until(
                lambda states: (
                    states[drone_id].armed
                    and states[drone_id].in_air
                    and abs(
                        states[drone_id].pos[2]-10
                    ) <= 0.2
                    and math.hypot(
                        *states[drone_id].vel
                    ) <= 0.3
                )
            )

            adapter.confirm_hover(10)

            self.record("STABLE_HOVER_VERIFIED")

            await self.command(
                Cmd(drone_id, "GOTO", target)
            )

            await self.wait_until(
                lambda states: (
                    states[drone_id].armed
                    and states[drone_id].in_air
                    and math.dist(
                        states[drone_id].pos,
                        target
                    ) <= 0.2
                    and math.hypot(
                        *states[drone_id].vel
                    ) <= 0.3
                )
            )

            self.record("WAYPOINT_VERIFIED")

            await self.command(
                Cmd(
                    drone_id,
                    "LAND",
                    (target[0], target[1], 0)
                )
            )

            await self.wait_until(
                lambda states: (
                    not states[drone_id].armed
                    and not states[drone_id].in_air
                    and abs(
                        states[drone_id].pos[2]
                    ) <= 0.1
                    and math.hypot(
                        *states[drone_id].vel
                    ) <= 0.3
                ),
                timeout=120
            )

            if not adapter.confirm_landing():
                raise RuntimeError(
                    "Landing not verified"
                )

            self.record("LANDED_AND_DISARMED")

            return {
                "status": "MISSION_COMPLETED",
                "drone_id": drone_id,
                "pairs_checked": self.pairs_checked,
                "minimum_predicted_gap_m":
                    self.minimum_gap,
                "events": self.events
            }

        except BaseException:

            if adapter.recovery_required:
                await self.recover(drone_id)

            raise
