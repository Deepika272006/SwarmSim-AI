from backend.app.hybrid.intelligence.relay_execution import RelayExecution

from backend.app.hybrid.intelligence.resilience import SwarmResilience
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


class ResilientExecutor(SwarmExecutor):

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        self.explorer = HybridExplorer()
        self.resilience = SwarmResilience()
        self.relay_execution = RelayExecution()
        self.failure_drone = "D06"
        self.failure_injected = False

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

    def hover_ready(self, states):

        healthy = (
            self.active_ids - self.resilience.isolated
        )

        return bool(healthy) and all(
            states[i].armed
            and states[i].in_air
            and abs(states[i].pos[2]-10) <= 0.5
            and math.hypot(*states[i].vel) <= 0.3
            for i in healthy
        ) and all(
            not states[i].armed
            and not states[i].in_air
            and abs(states[i].pos[2]) <= 0.5
            and math.hypot(*states[i].vel) <= 0.3
            for i in self.resilience.isolated
        )

    async def isolate_drone(self, drone_id):

        states = self.refresh()

        if self.adapters[drone_id].backend != "lite":
            raise RuntimeError(
                "Only lightweight fault injection supported"
            )

        if not self.hover_ready(states):
            raise RuntimeError(
                "Failure injection requires stable hover"
            )

        self.record(
            f"{drone_id}_SIMULATED_MISSION_FAULT"
        )

        p = states[drone_id].pos

        self.routes[drone_id] = (p, p)

        await self.command(
            Cmd(
                drone_id, "LAND",
                (p[0], p[1], 0.0),
                speed=1.0
            )
        )

        await self.wait_until(
            lambda s: (
                s[drone_id].fresh(time.monotonic())
                and not s[drone_id].armed
                and not s[drone_id].in_air
                and abs(s[drone_id].pos[2]) <= 0.5
                and math.hypot(*s[drone_id].vel) <= 0.3
            ),
            timeout=60,
            settle=3
        )

        if not self.adapters[drone_id].confirm_landing():
            raise RuntimeError("Isolation landing failed")

        self.resilience.isolate(
            drone_id,
            "INJECTED_EXPLORATION_UNAVAILABILITY"
        )

        self.failure_injected = True

        states = self.refresh()

        self.routes[drone_id] = (
            states[drone_id].pos,
            states[drone_id].pos
        )

        self.resilience.topology(states)

        self.record(
            f"{drone_id}_ISOLATION_VERIFIED"
        )

    def metrics(self):

        result = {
            **super().metrics(),
            **self.explorer.report(),
            **self.resilience.report(),
            "failure_injected": self.failure_injected,
            "initial_mapping": self.initial_mapping,
            "exploration_cycles": self.cycles
        }
        result["relay_history"] = self.relay_execution.history
        return result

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

        self.resilience.topology(self.refresh())

        for cycle in range(2):

            if cycle == 1:
                await self.isolate_drone(
                    self.failure_drone
                )

                await self.relay_execution.heal(self)

            eligible = (
                set(self.active_ids)
                - self.resilience.isolated
            )

            extra_task = bool(
                self.resilience.isolated
            )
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

                self.resilience.topology(
                    self.refresh()
                )

                if not eligible and extra_task:

                    eligible = (
                        set(self.active_ids)
                        - self.resilience.isolated
                    )

                    extra_task = False

                elif completed > len(
                    self.active_ids
                    - self.resilience.isolated
                ):

                    self.resilience.redistributed_tasks.append({
                        "unavailable_drone": self.failure_drone,
                        "replacement_drone": i,
                        "target": target,
                        "status": "COMPLETED"
                    })

                    self.record(
                        f"{i}_REDISTRIBUTED_TASK_COMPLETED"
                    )

                    eligible.clear()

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

            for i in sorted(
                self.active_ids - self.resilience.isolated
            ):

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

            if not self.failure_injected:
                raise RuntimeError("Failure not injected")

            if not self.resilience.redistributed_tasks:
                raise RuntimeError(
                    "Redistributed task not completed"
                )

            self.record("SELF_HEALING_VERIFIED")

            return {
                **self.metrics(),
                "status": "RESILIENT_HYBRID_PASSED",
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
