import asyncio
import math
import time

from backend.app.hybrid.core.contracts import (
    Cmd, Denial, Phase
)

from backend.app.hybrid.mission.executor import (
    HybridExecutor
)


class PX4HybridExecutor(HybridExecutor):

    def __init__(self, *args, rtf_monitor, **kwargs):

        super().__init__(*args, **kwargs)

        self.rtf_monitor = rtf_monitor
        self.minimum_rtf = math.inf
        self.minimum_separation = math.inf
        self.samples = 0
        self.active_id = None
        self.start_position = None
        self.target_position = None

    def refresh(self, recovery=False):

        states = super().refresh(recovery)

        if recovery:
            return states

        rtf = self.rtf_monitor.value()

        if rtf is None or rtf < 0.9:
            raise RuntimeError(
                f"RTF safety violation: {rtf}"
            )

        self.minimum_rtf = min(
            self.minimum_rtf, rtf
        )

        self.samples += 1

        from itertools import combinations

        separation = min(
            math.dist(a.pos, b.pos)
            for a,b in combinations(
                states.values(), 2
            )
        )

        self.minimum_separation = min(
            self.minimum_separation,
            separation
        )

        for s in states.values():

            if math.hypot(*s.vel) > 5:
                raise RuntimeError(
                    f"{s.id}: velocity bound exceeded"
                )

            if s.id != self.active_id:

                if s.armed or s.in_air:
                    raise RuntimeError(
                        f"{s.id}: standby violation"
                    )

                if abs(s.pos[2]) > 0.5:
                    raise RuntimeError(
                        f"{s.id}: standby altitude"
                    )

            elif self.start_position is not None:

                x, y, z = s.pos

                sx, sy, _ = self.start_position

                ty = (
                    self.target_position[1]
                    if self.target_position
                    else sy
                )

                low = min(sy, ty)
                high = max(sy, ty)

                nearest_y = max(
                    low, min(high, y)
                )

                deviation = math.hypot(
                    x-sx, y-nearest_y
                )

                if deviation > 0.5:
                    raise RuntimeError(
                        "Flight corridor violation"
                    )

                if not -0.5 <= z <= 12:
                    raise RuntimeError(
                        "Flight altitude violation"
                    )

        return states

    async def guarded_action(self, operation):

        task = asyncio.create_task(operation)

        try:

            while not task.done():

                self.refresh()

                await asyncio.sleep(0.1)

            result = task.result()

            self.refresh()

            return result

        finally:

            if not task.done():

                task.cancel()

                await asyncio.gather(
                    task,
                    return_exceptions=True
                )

    async def command(self, cmd):

        self.refresh()

        auth = self.governor.authorize(
            cmd,
            self.rtf_monitor.value()
        )

        if isinstance(auth, Denial):
            raise RuntimeError(str(auth.reasons))

        # Start execution before publishing another
        # registry revision.
        adapter = self.adapters[cmd.drone_id]

        task = asyncio.create_task(
            adapter.execute(auth)
        )

        try:

            await asyncio.sleep(0)

            while not task.done():

                self.refresh()

                await asyncio.sleep(0.1)

            task.result()

            self.refresh()

        finally:

            if not task.done():

                task.cancel()

                await asyncio.gather(
                    task,
                    return_exceptions=True
                )

        self.record(
            f"{cmd.drone_id}_{cmd.kind}_ACCEPTED"
        )

    async def run_px4_mission(self, drone_id):

        adapter = self.adapters[drone_id]

        if adapter.backend != "px4":
            raise RuntimeError("PX4 adapter required")

        self.active_id = drone_id

        try:

            self.refresh()

            adapter.prepare()

            start = adapter.snapshot().pos

            self.start_position = start

            target = (
                start[0],
                start[1]+1,
                10.0
            )

            await self.guarded_action(
                adapter.action(
                    adapter.drone.action
                    .set_takeoff_altitude(10)
                )
            )

            await self.guarded_action(
                adapter.verify_health()
            )

            await self.command(
                Cmd(
                    drone_id,
                    "TAKEOFF",
                    (start[0], start[1], 10),
                    speed=1.0
                )
            )

            await self.wait_until(
                lambda states: (
                    states[drone_id].armed
                    and not states[drone_id].in_air
                    and abs(
                        states[drone_id].pos[2]
                    ) <= 0.5
                ),
                timeout=10,
                settle=0.3
            )

            # Recheck authorization for takeoff
            # after the arm operation.
            adapter.phase = Phase.PREFLIGHT

            self.refresh()

            auth = self.governor.authorize(
                Cmd(
                    drone_id,
                    "TAKEOFF",
                    (start[0], start[1], 10),
                    speed=1.0
                ),
                self.rtf_monitor.value()
            )

            if isinstance(auth, Denial):
                raise RuntimeError(str(auth.reasons))

            if not self.governor.consume(auth):
                raise RuntimeError(
                    "Final takeoff authorization rejected"
                )

            adapter.phase = Phase.TAKEOFF

            await self.guarded_action(
                adapter.action(
                    adapter.drone.action.takeoff()
                )
            )

            self.record("PX4_TAKEOFF_ACCEPTED")

            await self.wait_until(
                lambda states: (
                    states[drone_id].armed
                    and states[drone_id].in_air
                    and abs(
                        states[drone_id].pos[2]-10
                    ) <= 0.5
                    and math.hypot(
                        *states[drone_id].vel
                    ) <= 0.3
                ),
                timeout=120,
                settle=3
            )

            adapter.confirm_hover(10)

            self.record("PX4_HOVER_VERIFIED")

            self.target_position = target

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
                    ) <= 0.25
                    and math.hypot(
                        *states[drone_id].vel
                    ) <= 0.3
                ),
                timeout=90,
                settle=3
            )

            self.record("PX4_WAYPOINT_VERIFIED")

            current = adapter.snapshot().pos

            await self.command(
                Cmd(
                    drone_id,
                    "LAND",
                    (current[0], current[1], 0),
                    speed=0.7
                )
            )

            await self.wait_until(
                lambda states: (
                    not states[drone_id].armed
                    and not states[drone_id].in_air
                    and abs(
                        states[drone_id].pos[2]
                    ) <= 0.5
                    and math.hypot(
                        *states[drone_id].vel
                    ) <= 0.3
                ),
                timeout=120,
                settle=3
            )

            if not adapter.confirm_landing():
                raise RuntimeError(
                    "Landing not verified"
                )

            self.record("PX4_LANDED_AND_DISARMED")

            return {
                "status": "PX4_HYBRID_PASSED",
                "drone_id": drone_id,
                "samples": self.samples,
                "pairs_checked": self.pairs_checked,
                "minimum_separation_m":
                    self.minimum_separation,
                "minimum_predicted_gap_m":
                    self.minimum_gap,
                "minimum_rolling_rtf":
                    self.minimum_rtf,
                "events": self.events
            }

        except BaseException:

            if adapter.recovery_required:

                recovered = await self.recover(
                    drone_id
                )

                print(
                    "RECOVERY VERIFIED:",
                    recovered
                )

            raise
