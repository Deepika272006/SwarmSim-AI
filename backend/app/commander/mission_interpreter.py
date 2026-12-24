import os
import re
import uuid

from backend.app.mission.mission_configuration import (
    MissionConfiguration
)


class MissionInterpreter:

    PROFILES = {
        "DISASTER_RESPONSE": {
            "keywords": [
                "disaster", "flood", "earthquake",
                "rescue", "emergency"
            ],
            "cycles": 5,
            "description": "Explore disaster-affected areas"
        },
        "SEARCH": {
            "keywords": [
                "search", "missing", "find", "survivor"
            ],
            "cycles": 4,
            "description": "Systematically explore search areas"
        },
        "MAPPING": {
            "keywords": [
                "map", "mapping", "survey", "terrain", "cartography"
            ],
            "cycles": 4,
            "description": "Build a distributed environmental map"
        },
        "EXPLORATION": {
            "keywords": [
                "explore", "exploration", "inspect",
                "reconnaissance", "patrol", "monitor", "scan"
            ],
            "cycles": 3,
            "description": "Autonomous environmental exploration"
        }
    }

    @staticmethod
    def extract(pattern, text, default, cast=float):

        match = re.search(pattern, text)

        return cast(match.group(1)) if match else default

    def interpret(self, command):

        if not isinstance(command, str):
            raise ValueError("Command must be text")

        if not command.strip():
            raise ValueError("Mission command is empty")

        if len(command) > 2000:
            raise ValueError("Mission command is too long")

        text = command.lower().strip()

        profile = None

        for name, details in self.PROFILES.items():

            if any(
                re.search(r"\b" + word + r"\b", text)
                for word in details["keywords"]
            ):
                profile = name
                break

        if profile is None:
            raise ValueError("Unsupported mission objective")

        unsupported = [
            "attack", "weapon", "disable safety",
            "ignore safety", "collision allowed",
            "no separation", "real drone",
            "physical drone"
        ]

        if any(term in text for term in unsupported):
            raise ValueError(
                "Unsupported or unsafe mission instruction"
            )

        drone_count = self.extract(
            r"(?<![\w.])([+-]?\d+(?:\.\d+)?)\s*drones?\b",
            text, 10, float
        )

        if not float(drone_count).is_integer():
            raise ValueError(
                "Drone count must be a whole number."
            )

        drone_count = int(drone_count)

        if drone_count > 10:
            raise ValueError(
                f"Invalid fleet size: You requested {drone_count} drones. "
                "Maximum supported fleet size is 10 drones. "
                "Please revise your mission command."
            )

        if drone_count < 1:
            raise ValueError(
                "Fleet size must be greater than zero."
            )

        altitude = self.extract(
            r"(?:altitude|height|elevation)\s*"
            r"(?:of|at|=|:|to)?\s*"
            r"(-?\d+(?:\.\d+)?)",
            text, 10.0
        )

        separation = self.extract(
            r"(?:separation|spacing|distance|gap)"
            r"\s*(?:of|at|=|:|to)?"
            r"\s*(-?\d+(?:\.\d+)?)",
            text, 5.0
        )

        altitude = self.extract(
            r"(?:fly|flying|operate|hover)\s+at\s+"
            r"(-?\d+(?:\.\d+)?)\s*(?:meters?|metres?|m)\b",
            text, altitude
        )

        separation = self.extract(
            r"(-?\d+(?:\.\d+)?)\s*"
            r"(?:meters?|metres?|m)\s+apart\b",
            text, separation
        )

        cycles = self.extract(
            r"(\d+)\s*cycles?",
            text,
            self.PROFILES[profile]["cycles"],
            int
        )

        recovery = not any(
            term in text for term in (
                "disable recovery",
                "without recovery",
                "no recovery"
            )
        )

        healing = not any(
            term in text for term in (
                "disable network healing",
                "without network healing",
                "no network healing"
            )
        )

        if os.getenv("SWARMSIM_PUBLIC_DEMO", "0") == "1":
            if cycles > 5:
                raise ValueError(
                    "Public demo supports a maximum of 5 cycles"
                )

        config = MissionConfiguration(
            mission_id="SWARM-" + uuid.uuid4().hex[:10],
            drone_count=drone_count,
            mission_altitude=altitude,
            minimum_separation=separation,
            max_cycles=cycles,
            enable_recovery=recovery,
            enable_network_healing=healing,
            enable_checkpoints=True
        )

        return {
            "command": command,
            "mission_type": profile,
            "objective": self.PROFILES[profile]["description"],
            "configuration": config.to_dict(),
            "execution_mode": "LIGHTWEIGHT_SIMULATION",
            "status": "AWAITING_APPROVAL",
            "execution_authorized": False,
            "explanation": [
                f"Selected mission profile: {profile}",
                f"Assigned {drone_count} simulated drones",
                f"Mission altitude: {altitude} metres",
                f"Minimum separation: {separation} metres",
                f"Exploration cycles: {cycles}",
                f"Failure recovery: {recovery}",
                f"Network healing: {healing}",
                "Safety configuration validated",
                "Human approval required before execution"
            ]
        }
