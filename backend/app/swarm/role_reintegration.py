import time


class RoleReintegration:

    def __init__(self, manager, stability_time=10.0):

        self.manager = manager
        self.stability_time = stability_time

        self.replacements = {}
        self.healthy_since = {}
        self.events = []

    def register_replacement(
        self, original, replacement, role
    ):

        self.replacements[original] = {
            "replacement": replacement,
            "role": role
        }

        self.healthy_since.pop(original, None)

    def is_healthy(self, candidate):

        return (
            candidate.get("health") == "HEALTHY"
            and candidate.get("telemetry_fresh", False)
            and candidate.get("battery", 0) >= 30
        )

    def evaluate(self, candidates, now=None):

        if now is None:
            now = time.monotonic()

        restored = []

        for original, record in list(
            self.replacements.items()
        ):

            replacement = record["replacement"]
            role = record["role"]

            candidate = candidates.get(original, {})

            if not self.is_healthy(candidate):

                self.healthy_since.pop(original, None)
                continue

            if original not in self.healthy_since:
                self.healthy_since[original] = now

            stable_duration = (
                now - self.healthy_since[original]
            )

            if stable_duration < self.stability_time:
                continue

            if self.manager.get_role(original) != role:
                continue

            if self.manager.get_role(replacement) != role:
                continue

            if not self.is_healthy(
                candidates.get(replacement, {})
            ):
                continue

            self.manager.switch_role(
                replacement,
                "RESERVE",
                f"D{original:02d} recovered"
            )

            event = {
                "original_drone": original,
                "replacement_drone": replacement,
                "restored_role": role,
                "stable_duration": stable_duration,
                "timestamp": time.time()
            }

            self.events.append(event)
            restored.append(event)

            del self.replacements[original]
            self.healthy_since.pop(original, None)

        return restored
