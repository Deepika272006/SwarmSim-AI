import asyncio
import math

from types import SimpleNamespace

from backend.app.hybrid.intelligence.relay_execution import (
    RelayExecution
)


class MockExecutor:

    def __init__(self):

        positions = {
            "D04": (10, 0, 10),
            "D05": (20, 0, 10),
            "D06": (38, 0, 10),
            "D07": (48, 0, 10)
        }

        self.states = {
            i: SimpleNamespace(
                pos=p,
                connected=True,
                armed=True,
                in_air=True,
                battery=90,
                backend="lite"
            )
            for i, p in positions.items()
        }

        self.routes = {}
        self.events = []
        self.commands = []

        self.explorer = self
        self.governor = None
        self.resilience = self
        self.isolated = set()

        self.allow_routes = True
        self.hover = True

    def refresh(self):
        return self.states

    def hover_ready(self, states):
        return self.hover

    def healthy(self, states):
        return {
            i: s for i, s in states.items()
            if i not in self.isolated
            and s.connected
            and s.armed
            and s.in_air
        }

    def route_clear(
        self, i, start, target, states, governor
    ):

        if not self.allow_routes:
            return False

        delta = tuple(
            b-a for a, b in zip(start, target)
        )

        for j, state in states.items():

            if i == j:
                continue

            for k in range(101):

                point = tuple(
                    a + d*k/100
                    for a, d in zip(start, delta)
                )

                if math.dist(point, state.pos) < 8:
                    return False

        return True

    async def guarded(self, operation):
        return await operation

    def record(self, event):
        self.events.append(event)

    async def command(self, cmd):

        assert cmd.kind == "GOTO"

        self.commands.append(cmd)

        self.states[cmd.drone_id].pos = tuple(
            cmd.target
        )

    async def wait_until(
        self, predicate, timeout, settle
    ):

        assert predicate(self.states)


async def main():

    executor = MockExecutor()
    relay = RelayExecution()

    result = await relay.heal(executor)

    assert result is not None
    print("PASS 1: Relay execution initiated")

    assert len(executor.commands) == 1
    print("PASS 2: Movement command submitted")

    assert result["partitions_before"] == 2
    assert result["actual_partitions_after"] == 1
    print("PASS 3: Connectivity improved from 2 to 1")

    assert result["connectivity_improved"]
    assert result["status"] == "HEALED"
    print("PASS 4: Healing result verified")

    assert len(relay.history) == 1
    print("PASS 5: Relay history recorded")

    assert await relay.heal(executor) is None
    assert len(executor.commands) == 1
    print("PASS 6: Unnecessary movement prevented")

    blocked = MockExecutor()
    blocked.allow_routes = False

    assert await RelayExecution().heal(blocked) is None
    assert not blocked.commands
    print("PASS 7: Blocked movement prevented")

    unstable = MockExecutor()
    unstable.hover = False

    assert await RelayExecution().heal(unstable) is None
    assert not unstable.commands
    print("PASS 8: Unstable swarm movement prevented")

    print()
    print("RELAY RESULT:", result)
    print("ALL 8 RELAY EXECUTION TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
