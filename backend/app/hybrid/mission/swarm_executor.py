import asyncio
import math
import time

from backend.app.hybrid.core.contracts import (
    Cmd, Denial, Phase
)

from backend.app.hybrid.mission.concurrent_executor import (
    ConcurrentExecutor
)


class SwarmExecutor(ConcurrentExecutor):

    def __init__(
        self, *args,
        active_ids=None,
        **kwargs
    ):

        super().__init__(*args, **kwargs)

        self.active_ids = set(
            active_ids
            if active_ids is not None
            else self.adapters
        )

        if not self.active_ids:
            raise ValueError("Empty active group")

        if not self.active_ids <= set(self.adapters):
            raise ValueError("Unknown active drone")

        self.peak_airborne = 0
        self.full_swarm_samples = 0

    def refresh(self, recovery=False):

        states = super().refresh(recovery)

        if not recovery:

            airborne = sum(
                s.armed and s.in_air
                for s in states.values()
            )

            self.peak_airborne = max(
                self.peak_airborne, airborne
            )

            if airborne == len(self.active_ids):
                self.full_swarm_samples += 1

        return states

    async def launch_px4(self, drone_id):

        adapter = self.adapters[drone_id]
        p = self.origins[drone_id]

        cmd = Cmd(
            drone_id,
            "TAKEOFF",
            (p[0], p[1], 10),
            speed=1.0
        )

        await self.command(cmd)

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

        adapter.phase = Phase.PREFLIGHT

        self.refresh()

        auth = self.governor.authorize(
            cmd,
            self.rtf_monitor.value()
        )

        if isinstance(auth, Denial):
            raise RuntimeError(str(auth.reasons))

        if not self.governor.consume(auth):
            raise RuntimeError(
                "Final takeoff authorization rejected"
            )

        adapter.phase = Phase.TAKEOFF

        await self.guarded(
            adapter.action(
                adapter.drone.action.takeoff()
            )
        )

        self.record(
            f"{drone_id}_PX4_TAKEOFF_ACCEPTED"
        )

    def metrics(self):

        def finite(value):
            return value if math.isfinite(value) else None

        return {
            "active_drones": sorted(self.active_ids),
            "peak_airborne": self.peak_airborne,
            "full_swarm_samples": self.full_swarm_samples,
            "samples": self.samples,
            "overlap_samples": self.overlap_samples,
            "pairs_checked": self.pairs_checked,
            "minimum_separation_m":
                finite(self.minimum_separation),
            "minimum_predicted_gap_m":
                finite(self.minimum_gap),
            "minimum_rolling_rtf":
                finite(self.minimum_rtf),
            "recovery_results": self.recovery_results,
            "events": self.events
        }

    async def run_swarm_mission(self):

        started = time.monotonic()

        px4_ids = sorted(
            i for i in self.active_ids
            if self.adapters[i].backend == "px4"
        )

        lite_ids = sorted(
            i for i in self.active_ids
            if self.adapters[i].backend == "lite"
        )

        try:

            self.reserve_corridors()

            for i in sorted(self.active_ids):
                self.adapters[i].prepare()

            # Complete all PX4 preflight checks
            # before arming any drone.

            for i in px4_ids:

                adapter = self.adapters[i]

                await self.guarded(
                    adapter.action(
                        adapter.drone.action
                        .set_takeoff_altitude(10)
                    )
                )

                await self.guarded(
                    adapter.verify_health()
                )

            self.record("GROUP_PREFLIGHT_VERIFIED")

            for i in px4_ids:
                await self.launch_px4(i)

            for i in lite_ids:

                p = self.origins[i]

                await self.command(
                    Cmd(
                        i, "TAKEOFF",
                        (p[0], p[1], 10),
                        speed=1.0
                    )
                )

            await self.wait_until(
                self.hover_ready,
                timeout=180,
                settle=5
            )

            for i in sorted(self.active_ids):
                self.adapters[i].confirm_hover(10)

            self.record("GROUP_HOVER_VERIFIED")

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
                timeout=120,
                settle=5
            )

            self.record("GROUP_WAYPOINT_VERIFIED")

            for i in sorted(self.active_ids):

                p = self.adapters[i].snapshot().pos

                await self.command(
                    Cmd(
                        i, "LAND",
                        (p[0], p[1], 0),
                        speed=(
                            0.7 if i in px4_ids
                            else 1.0
                        )
                    )
                )

            await self.wait_until(
                self.grounded,
                timeout=240,
                settle=3
            )

            for i in sorted(self.active_ids):

                if not self.adapters[i].confirm_landing():
                    raise RuntimeError(
                        f"{i}: landing unverified"
                    )

            if self.full_swarm_samples < 10:
                raise RuntimeError(
                    "Insufficient full swarm flight evidence"
                )

            self.record("GROUP_LANDING_VERIFIED")

            return {
                **self.metrics(),
                "status": "SWARM_FLIGHT_PASSED",
                "duration_s": time.monotonic()-started,
                "all_drones_grounded": True
            }

        except BaseException:

            if any(
                self.adapters[i].recovery_required
                for i in self.active_ids
            ):

                recovered = await self.recover_all()

                print("GROUP RECOVERY:", recovered)
                print(self.recovery_results)

            raise
