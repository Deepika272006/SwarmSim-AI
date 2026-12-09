import asyncio
import math
import time

from itertools import combinations

from backend.app.hybrid.core.contracts import (
    Cmd, Denial, Phase
)

from backend.app.hybrid.mission.executor import (
    HybridExecutor
)


class ConcurrentExecutor(HybridExecutor):

    def __init__(self, *args, rtf_monitor, **kwargs):

        super().__init__(*args, **kwargs)

        self.rtf_monitor = rtf_monitor

        self.active_ids = {"D01", "D04"}

        self.origins = {}
        self.targets = {}

        self.samples = 0
        self.overlap_samples = 0
        self.minimum_separation = math.inf
        self.minimum_rtf = math.inf

        self.recovery_results = {}

    def refresh(self, recovery=False):

        states = super().refresh(recovery)

        if recovery:
            return states

        rtf = self.rtf_monitor.value()

        if rtf is None or rtf < 0.9:
            raise RuntimeError(
                f"RTF safety violation: value={rtf}, "
                f"stream_error={self.rtf_monitor.error}, "
                f"window_samples={len(self.rtf_monitor.samples)}, "
                f"last_sample_age="
                f"{time.monotonic()-self.rtf_monitor.last_sample if self.rtf_monitor.last_sample is not None else None}"
            )

        self.minimum_rtf = min(
            self.minimum_rtf, rtf
        )

        self.samples += 1

        self.minimum_separation = min(
            self.minimum_separation,
            min(
                math.dist(a.pos, b.pos)
                for a, b in combinations(
                    states.values(), 2
                )
            )
        )

        for drone_id, s in states.items():

            if math.hypot(*s.vel) > 5:
                raise RuntimeError(
                    f"{drone_id}: speed violation"
                )

            if drone_id not in self.active_ids:

                if (
                    s.armed
                    or s.in_air
                    or abs(s.pos[2]) > 0.5
                    or math.hypot(*s.vel) > 0.3
                ):
                    raise RuntimeError(
                        f"{drone_id}: standby violation"
                    )

            if drone_id in self.origins:

                origin = self.origins[drone_id]
                target = self.targets[drone_id]

                if drone_id in self.active_ids:

                    nearest = max(
                        origin[1],
                        min(target[1], s.pos[1])
                    )

                    deviation = math.hypot(
                        s.pos[0]-origin[0],
                        s.pos[1]-nearest
                    )

                    if deviation > 0.5:
                        raise RuntimeError(
                            f"{drone_id}: corridor violation"
                        )

                    if not -0.5 <= s.pos[2] <= 12:
                        raise RuntimeError(
                            f"{drone_id}: altitude violation"
                        )

                elif math.dist(s.pos, origin) > 0.5:

                    raise RuntimeError(
                        f"{drone_id}: standby displacement"
                    )

        if all(
            states[i].armed and states[i].in_air
            for i in self.active_ids
        ):
            self.overlap_samples += 1

        return states

    def reserve_corridors(self):

        states = self.refresh()

        for i, s in states.items():

            if (
                s.armed or s.in_air
                or abs(s.pos[2]) > 0.5
                or math.hypot(*s.vel) > 0.3
            ):
                raise RuntimeError(
                    f"{i}: unsafe initial state"
                )

            self.origins[i] = s.pos

            self.targets[i] = (
                (s.pos[0], s.pos[1]+1, 10)
                if i in self.active_ids
                else s.pos
            )

            if not self.governor.inside_fence(
                self.targets[i]
            ):
                raise RuntimeError("Target outside fence")

        # Conservative horizontal reservations:
        # active route radius = 1.5m
        # standby tolerance = 0.5m

        for a, b in combinations(states, 2):

            ra = 1.5 if a in self.active_ids else 0.5
            rb = 1.5 if b in self.active_ids else 0.5

            gap = (
                math.dist(
                    self.origins[a][:2],
                    self.origins[b][:2]
                ) - ra - rb
            )

            if gap < 5:
                raise RuntimeError(
                    f"Reservation conflict: {a}/{b}"
                )

        self.record("ALL_CORRIDORS_RESERVED")

    async def guarded(self, operation):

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

        task = asyncio.create_task(
            self.adapters[cmd.drone_id].execute(auth)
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

    def hover_ready(self, states):

        return all(
            states[i].armed
            and states[i].in_air
            and abs(states[i].pos[2]-10) <= 0.5
            and math.hypot(*states[i].vel) <= 0.3
            for i in self.active_ids
        )

    def waypoint_ready(self, states):

        return (
            self.hover_ready(states)
            and all(
                math.dist(
                    states[i].pos,
                    self.targets[i]
                ) <= 0.25
                for i in self.active_ids
            )
        )

    def grounded(self, states):

        return all(
            states[i].fresh(time.monotonic())
            and not states[i].armed
            and not states[i].in_air
            and abs(states[i].pos[2]) <= 0.5
            and math.hypot(*states[i].vel) <= 0.3
            for i in states
        )

    async def recover_all(self):

        self.governor.abort()

        self.record("SWARM_EMERGENCY_RECOVERY")

        tasks = [
            asyncio.create_task(
                self.adapters[i].emergency_land()
            )
            for i in sorted(self.active_ids)
        ]

        deadline = time.monotonic()+180

        try:

            while time.monotonic() < deadline:

                self.refresh(recovery=True)

                if all(t.done() for t in tasks):

                    self.recovery_results = {
                        i: self.adapters[i].confirm_landing()
                        for i in sorted(self.active_ids)
                    }

                    if all(self.recovery_results.values()):
                        self.record("SWARM_RECOVERY_VERIFIED")
                        return True

                await asyncio.sleep(0.1)

            self.record("SWARM_RECOVERY_UNVERIFIED")

            return False

        finally:

            for task in tasks:

                if not task.done():
                    task.cancel()

            await asyncio.gather(
                *tasks, return_exceptions=True
            )

    async def run_concurrent_mission(self):

        px4 = self.adapters["D01"]
        lite = self.adapters["D04"]

        try:

            self.reserve_corridors()

            px4.prepare()
            lite.prepare()

            await self.guarded(
                px4.action(
                    px4.drone.action.set_takeoff_altitude(10)
                )
            )

            await self.guarded(
                px4.verify_health()
            )

            p = self.origins["D01"]

            takeoff = Cmd(
                "D01", "TAKEOFF",
                (p[0], p[1], 10),
                speed=1.0
            )

            await self.command(takeoff)

            await self.wait_until(
                lambda s: (
                    s["D01"].armed
                    and not s["D01"].in_air
                    and abs(s["D01"].pos[2]) <= 0.5
                ),
                timeout=10,
                settle=0.3
            )

            px4.phase = Phase.PREFLIGHT

            self.refresh()

            auth = self.governor.authorize(
                takeoff,
                self.rtf_monitor.value()
            )

            if isinstance(auth, Denial):
                raise RuntimeError(str(auth.reasons))

            if not self.governor.consume(auth):
                raise RuntimeError(
                    "Takeoff authorization rejected"
                )

            px4.phase = Phase.TAKEOFF

            await self.guarded(
                px4.action(
                    px4.drone.action.takeoff()
                )
            )

            self.record("D01_PX4_TAKEOFF_ACCEPTED")

            p = self.origins["D04"]

            await self.command(
                Cmd(
                    "D04", "TAKEOFF",
                    (p[0], p[1], 10),
                    speed=1.0
                )
            )

            await self.wait_until(
                self.hover_ready,
                timeout=120,
                settle=3
            )

            px4.confirm_hover(10)
            lite.confirm_hover(10)

            self.record("DUAL_HOVER_VERIFIED")

            for i in sorted(self.active_ids):

                await self.command(
                    Cmd(
                        i, "GOTO",
                        self.targets[i],
                        speed=2.0
                    )
                )

            await self.wait_until(
                self.waypoint_ready,
                timeout=90,
                settle=3
            )

            self.record("DUAL_WAYPOINT_VERIFIED")

            for i in sorted(self.active_ids):

                p = self.adapters[i].snapshot().pos

                await self.command(
                    Cmd(
                        i, "LAND",
                        (p[0], p[1], 0),
                        speed=0.7 if i == "D01" else 1.0
                    )
                )

            await self.wait_until(
                self.grounded,
                timeout=180,
                settle=3
            )

            for i in self.active_ids:

                if not self.adapters[i].confirm_landing():
                    raise RuntimeError(
                        f"{i}: landing not verified"
                    )

            if self.overlap_samples < 10:
                raise RuntimeError(
                    "Insufficient concurrent flight evidence"
                )

            self.record("DUAL_LANDING_VERIFIED")

            return {
                "status": "CONCURRENT_HYBRID_PASSED",
                "active_drones": sorted(self.active_ids),
                "samples": self.samples,
                "overlap_samples": self.overlap_samples,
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

            if any(
                self.adapters[i].recovery_required
                for i in self.active_ids
            ):

                recovered = await self.recover_all()

                print("RECOVERY VERIFIED:", recovered)
                print(self.recovery_results)

            raise
