import asyncio
import math
import time

from backend.app.hybrid.core.contracts import Cmd

from backend.app.hybrid.mission.swarm_executor import (
    SwarmExecutor
)

from backend.app.hybrid.mission.executor import (
    HybridExecutor
)

from backend.app.hybrid.intelligence.explorer import (
    HybridExplorer,
    point_segment_distance
)


class AutonomousExecutor(SwarmExecutor):

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        self.explorer = HybridExplorer()

        self.exploring = False
        self.routes = {}
        self.initial_mapping = None
        self.cycles = []

    def refresh(self, recovery=False):

        if not self.exploring or recovery:
            return super().refresh(recovery)

        states = HybridExecutor.refresh(self)

        rtf = self.rtf_monitor.value()

        if rtf is None or rtf < 0.9:
            raise RuntimeError("RTF safety violation")

        self.minimum_rtf = min(
            self.minimum_rtf, rtf
        )

        self.samples += 1

        airborne = sum(
            s.armed and s.in_air
            for s in states.values()
        )

        self.peak_airborne = max(
            self.peak_airborne, airborne
        )

        if airborne == 10:
            self.full_swarm_samples += 1
            self.overlap_samples += 1

        ids = sorted(states)

        for index, i in enumerate(ids):

            s = states[i]

            if math.hypot(*s.vel) > 5:
                raise RuntimeError(
                    f"{i}: speed violation"
                )

            if not -0.5 <= s.pos[2] <= 12:
                raise RuntimeError(
                    f"{i}: altitude violation"
                )

            start, target = self.routes[i]

            deviation = point_segment_distance(
                s.pos, start, target
            )

            if deviation > 0.5:
                raise RuntimeError(
                    f"{i}: reserved route deviation"
                )

            for j in ids[index+1:]:

                gap = math.dist(
                    s.pos, states[j].pos
                )

                self.minimum_separation = min(
                    self.minimum_separation, gap
                )

                if gap < 5:
                    raise RuntimeError(
                        f"{i}/{j}: separation violation"
                    )

        return states

    def metrics(self):

        return {
            **super().metrics(),
            **self.explorer.report(),
            "initial_mapping": self.initial_mapping,
            "exploration_cycles": self.cycles
        }

    async def explore(self):

        states = self.refresh()

        self.routes = {
            i: (s.pos, s.pos)
            for i, s in states.items()
        }

        self.exploring = True

        self.initial_mapping = await self.guarded(
            asyncio.to_thread(
                self.explorer.scan, states
            )
        )

        self.record("INITIAL_SHARED_MAP_CREATED")

        # One exploration task per drone
        # in each cycle, when feasible.

        for cycle in range(2):

            eligible = set(self.active_ids)
            completed = 0

            while eligible:

                states = self.refresh()

                if not self.hover_ready(states):
                    raise RuntimeError(
                        "Swarm not stationary before planning"
                    )

                assignment = await self.guarded(
                    asyncio.to_thread(
                        self.explorer.select,
                        states,
                        self.governor,
                        set(eligible)
                    )
                )

                if assignment is None:
                    break

                i = assignment["drone_id"]
                target = assignment["target"]

                # Revalidate against fresh telemetry.
                states = self.refresh()

                if not self.explorer.route_clear(
                    i, states[i].pos, target,
                    states, self.governor
                ):

                    eligible.remove(i)
                    continue

                self.routes[i] = (
                    states[i].pos, target
                )

                self.explorer.assignments.append(
                    assignment
                )

                self.record(
                    f"{i}_AUTONOMOUS_TARGET_SELECTED"
                )

                await self.command(
                    Cmd(i, "GOTO", target, speed=2.0)
                )

                await self.wait_until(
                    lambda s: (
                        self.hover_ready(s)
                        and math.dist(
                            s[i].pos, target
                        ) <= 0.25
                    ),
                    timeout=90,
                    settle=3
                )

                states = self.refresh()

                self.routes[i] = (
                    states[i].pos,
                    states[i].pos
                )

                self.explorer.complete(assignment)

                await self.guarded(
                    asyncio.to_thread(
                        self.explorer.scan, states
                    )
                )

                eligible.remove(i)
                completed += 1

                self.record(
                    f"{i}_EXPLORATION_TASK_COMPLETED"
                )

            statistics = (
                self.explorer.grid.get_statistics()
            )

            self.cycles.append({
                "cycle": cycle+1,
                "completed_tasks": completed,
                **statistics
            })

            print(
                "EXPLORATION CYCLE",
                cycle+1,
                "TASKS:", completed,
                "OBSERVED CELLS:",
                statistics["observed_cells"]
            )

            if completed == 0:
                break

        if not self.explorer.completed:
            raise RuntimeError(
                "No exploration tasks completed"
            )

        self.record("AUTONOMOUS_EXPLORATION_COMPLETED")

    async def run_swarm_mission(self):

        started = time.monotonic()

        px4_ids = sorted(
            i for i in self.active_ids
            if self.adapters[i].backend == "px4"
        )

        lite_ids = sorted(
            self.active_ids - set(px4_ids)
        )

        try:

            self.reserve_corridors()

            for i in sorted(self.active_ids):
                self.adapters[i].prepare()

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

            await self.explore()

            states = self.refresh()

            for i in sorted(self.active_ids):

                p = states[i].pos

                await self.command(
                    Cmd(
                        i, "LAND",
                        (p[0], p[1], 0),
                        speed=0.7 if i in px4_ids else 1.0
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

            self.record("GROUP_LANDING_VERIFIED")

            return {
                **self.metrics(),
                "status": "AUTONOMOUS_HYBRID_PASSED",
                "duration_s": time.monotonic()-started,
                "all_drones_grounded": True
            }

        except BaseException:

            if any(
                a.recovery_required
                for a in self.adapters.values()
            ):

                await self.recover_all()

            raise
