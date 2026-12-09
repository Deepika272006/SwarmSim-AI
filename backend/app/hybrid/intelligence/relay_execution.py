import asyncio
import math

from backend.app.hybrid.core.contracts import Cmd

from backend.app.hybrid.intelligence.relay_planner import (
    AdaptiveRelayPlanner
)


class RelayExecution:

    def __init__(self, radius=15.0):

        self.planner = AdaptiveRelayPlanner(radius)
        self.history = []

    async def heal(self, executor):

        states = executor.refresh()

        if not executor.hover_ready(states):
            return None

        isolated = set(executor.resilience.isolated)

        plan = await executor.guarded(
            asyncio.to_thread(
                self.planner.plan,
                states,
                isolated,
                executor.explorer,
                executor.governor
            )
        )

        if plan is None:
            return None

        states = executor.refresh()

        if not executor.hover_ready(states):
            return None

        i = plan["drone_id"]
        target = tuple(plan["target"])

        if i in isolated:
            return None

        if not executor.explorer.route_clear(
            i, states[i].pos, target,
            states, executor.governor
        ):
            return None

        healthy = executor.resilience.healthy(states)

        if i not in healthy:
            return None

        positions = {
            j: s.pos for j, s in healthy.items()
        }

        before = self.planner.graph(positions)

        predicted = dict(positions)
        predicted[i] = target

        if (
            self.planner.graph(predicted)["partitions"]
            >= before["partitions"]
        ):
            return None

        executor.routes[i] = (
            states[i].pos, target
        )

        executor.record(
            f"{i}_RELAY_TARGET_SELECTED"
        )

        await executor.command(
            Cmd(i, "GOTO", target, speed=2.0)
        )

        await executor.wait_until(
            lambda s: (
                executor.hover_ready(s)
                and math.dist(s[i].pos, target) <= 0.25
            ),
            timeout=90,
            settle=3
        )

        states = executor.refresh()

        executor.routes[i] = (
            states[i].pos, states[i].pos
        )

        healthy = executor.resilience.healthy(states)

        after = self.planner.graph({
            j: s.pos for j, s in healthy.items()
        })

        improved = (
            after["partitions"]
            < before["partitions"]
        )

        result = {
            **plan,
            "partitions_before": before["partitions"],
            "actual_partitions_after": after["partitions"],
            "actual_position": states[i].pos,
            "connectivity_improved": improved,
            "status": (
                "HEALED" if improved
                else "NO_VERIFIED_IMPROVEMENT"
            )
        }

        self.history.append(result)

        executor.record(
            f"{i}_RELAY_{result['status']}"
        )

        return result
