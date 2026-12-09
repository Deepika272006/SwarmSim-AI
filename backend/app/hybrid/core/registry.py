from threading import RLock
from types import MappingProxyType

from .contracts import DroneState


class StateRegistry:

    def __init__(self, px4_count=3):

        if type(px4_count) is not int:
            raise ValueError("Invalid PX4 count")

        if not 0 <= px4_count <= 3:
            raise ValueError("PX4 count must be 0-3")

        self.expected = {
            f"D{i:02d}":
                "px4" if i <= px4_count else "lite"
            for i in range(1, 11)
        }

        self._states = {}
        self._revision = 0
        self._lock = RLock()

    def publish(self, state):

        self.publish_many([state])

    def publish_many(self, states):

        states = tuple(states)

        ids = [s.id for s in states]

        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate drone states")

        with self._lock:

            for state in states:

                if not isinstance(state, DroneState):
                    raise TypeError("Invalid state")

                if self.expected.get(state.id) != state.backend:
                    raise ValueError(
                        f"Backend mismatch: {state.id}"
                    )

                previous = self._states.get(state.id)

                if previous is not None:

                    for stream, stamp in state.rx.items():

                        old = previous.rx.get(stream, 0)

                        if 0 < stamp < old:
                            raise ValueError(
                                "Out-of-order telemetry"
                            )

            for state in states:
                self._states[state.id] = state

            self._revision += 1

    def snapshot(self):

        with self._lock:

            return (
                self._revision,
                MappingProxyType(
                    dict(self._states)
                )
            )

    def complete(self):

        with self._lock:

            return (
                set(self._states)
                == set(self.expected)
            )

    def freshness_report(self, t):

        _, states = self.snapshot()

        return {
            drone_id: (
                drone_id in states
                and states[drone_id].fresh(t)
            )
            for drone_id in self.expected
        }
