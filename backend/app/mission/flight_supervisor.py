import time

from backend.app.mission.predictive_supervisor import (
    PredictiveSupervisor
)


class FlightSupervisor(PredictiveSupervisor):

    def __init__(self, converter, reference_altitude):

        super().__init__(
            converter,
            reference_altitude
        )

        self.phase = "PREFLIGHT"
        self.abort_reasons = []

        self.altitude_limits = {
            "PREFLIGHT": (-0.5, 0.5),
            "TAKEOFF": (-0.5, 12.0),
            "NAVIGATION": (5.0, 12.0),
            "LANDING": (-0.5, 12.0),
            "COMPLETE": (-0.5, 0.5)
        }

        self.transitions = {
            "PREFLIGHT": ["TAKEOFF"],
            "TAKEOFF": ["NAVIGATION"],
            "NAVIGATION": ["LANDING"],
            "LANDING": ["COMPLETE"],
            "COMPLETE": []
        }

    def set_phase(self, phase):

        if self.aborted:
            raise RuntimeError("Mission already aborted")

        if phase not in self.transitions[self.phase]:
            raise ValueError(
                f"Invalid transition: {self.phase} -> {phase}"
            )

        self.phase = phase

        print("FLIGHT PHASE:", phase)

    def evaluate(self, agents, active_drone=4):

        result = super().evaluate(
            agents,
            active_drone
        )

        now = time.monotonic()

        result["phase"] = self.phase

        for drone_id, agent in agents.items():

            armed_age = now - agent.last_armed_update
            air_age = now - agent.last_in_air_update

            if not (
                agent.last_armed_update > 0
                and agent.last_in_air_update > 0
                and 0 <= armed_age <= 2.0
                and 0 <= air_age <= 2.0
            ):

                result["reasons"].append(
                    f"D{drone_id:02d} stale flight state"
                )

                print(
                    f"STALE TELEMETRY D{drone_id:02d} | "
                    f"Phase: {self.phase} | "
                    f"Armed age: {armed_age:.3f}s | "
                    f"In-air age: {air_age:.3f}s | "
                    f"Armed: {agent.armed} | "
                    f"In-air: {agent.in_air}",
                    flush=True
                )

            altitude = (
                agent.absolute_altitude
                - self.reference_altitude
            )

            if drone_id != active_drone:

                if not -0.5 <= altitude <= 0.5:
                    result["reasons"].append(
                        f"D{drone_id:02d} standby altitude violation"
                    )

                continue

            low, high = self.altitude_limits[self.phase]

            if not low <= altitude <= high:

                result["reasons"].append(
                    f"D{drone_id:02d} phase altitude violation"
                )

            if self.phase in ("PREFLIGHT", "COMPLETE"):

                if agent.armed or agent.in_air:

                    result["reasons"].append(
                        "Active drone must be grounded and disarmed"
                    )

            if self.phase == "NAVIGATION":

                if not agent.armed or not agent.in_air:

                    result["reasons"].append(
                        "Navigation requires armed airborne drone"
                    )

        if result["reasons"]:

            self.aborted = True

            for reason in result["reasons"]:

                if reason not in self.abort_reasons:
                    self.abort_reasons.append(reason)

        result["approved"] = not self.aborted
        result["abort_latched"] = self.aborted
        result["abort_reasons"] = list(self.abort_reasons)

        self.last_result = result

        return result
