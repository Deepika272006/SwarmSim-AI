import math
import numpy as np

from backend.app.swarm.collision_predictor import (
    CollisionPredictor
)


class RuntimeSafetyMonitor:

    def __init__(
        self,
        engine,
        clearance_checker,
        tracking_tolerance=1e-6,
        isolated=()
    ):

        if (
            not math.isfinite(tracking_tolerance)
            or tracking_tolerance <= 0
        ):
            raise ValueError("Invalid tracking tolerance")

        self.engine = engine
        self.isolated = frozenset(isolated)
        self.movable_roles = ("SCOUT", "MAPPER")
        self.clearance_checker = clearance_checker
        self.tracking_tolerance = tracking_tolerance

        self.predictor = CollisionPredictor()

        self.latched = False
        self.events = []

        self.stats = {
            "safety_checks": 0,
            "approved_steps": 0,
            "rejected_steps": 0,
            "pairs_checked": 0,
            "clearance_checks": 0,
            "emergency_holds": 0,
            "latched_rejections": 0
        }

        self.minimum_predicted = None

    def emergency_hold(self, reason, **details):

        self.stats["rejected_steps"] += 1

        if not self.latched:

            self.latched = True

            for d, state in self.engine.sim.states.items():

                if not state.failed:
                    self.engine.sim.hold(d)

            self.stats["emergency_holds"] += 1

            event = self.engine.record(
                "RUNTIME_SAFETY_STOP",
                reason=reason,
                **details
            )

            self.events.append(event)

        return {
            "approved": False,
            "status": "EMERGENCY_HOLD",
            "reason": reason,
            "abort_latched": True,
            **details
        }

    def evaluate(
        self,
        expected_before,
        proposed_after,
        moving_drones,
        dt
    ):

        self.stats["safety_checks"] += 1

        if self.latched:

            self.stats["latched_rejections"] += 1

            return {
                "approved": False,
                "status": "SAFETY_LATCHED",
                "reason": "PREVIOUS_SAFETY_VIOLATION",
                "abort_latched": True
            }

        if self.engine.phase != "EXPLORATION":

            return self.emergency_hold(
                "INVALID_MISSION_PHASE"
            )

        if not math.isfinite(dt) or not 0 < dt <= 0.1 + 1e-9:

            return self.emergency_hold(
                "INVALID_STEP_DURATION"
            )

        states = self.engine.sim.states
        agents = self.engine.sim.agents

        if (
            set(expected_before) != set(states)
            or set(proposed_after) != set(states)
            or set(agents) != set(states)
            or not set(moving_drones).issubset(states)
        ):

            return self.emergency_hold(
                "INCOMPLETE_SWARM_STATE"
            )

        safety = self.engine.safety_check()

        if not safety["approved"]:

            return self.emergency_hold(
                "CURRENT_STATE_UNSAFE",
                violations=safety["reasons"]
            )

        positions = {}

        speed_limit = self.engine.sim.horizontal_speed

        for d, state in sorted(states.items()):

            agent = agents[d]

            values = (
                state.north,
                state.east,
                state.altitude,
                state.battery,
                state.target_north,
                state.target_east,
                state.target_altitude
            )

            if not all(math.isfinite(v) for v in values):

                return self.emergency_hold(
                    "INVALID_DRONE_STATE",
                    drone_id=d
                )

            if d in self.isolated:

                # Must stay failed, unmoved and uncommanded.
                # It still takes part in every pair check.
                here = np.array([state.north, state.east])

                if (
                    not state.failed
                    or d in moving_drones
                    or np.linalg.norm(here - expected_before[d])
                        > self.tracking_tolerance
                    or np.linalg.norm(here - proposed_after[d])
                        > self.tracking_tolerance
                ):
                    return self.emergency_hold(
                        "ISOLATED_DRONE_CHANGED",
                        drone_id=d
                    )

                positions[d] = {
                    "north": state.north, "east": state.east,
                    "altitude": 0.0, "vn": 0.0, "ve": 0.0, "vd": 0.0
                }
                continue

            if (
                state.failed
                or not agent.connected
                or not state.armed
                or state.landing
            ):

                return self.emergency_hold(
                    "DRONE_UNAVAILABLE",
                    drone_id=d
                )

            if not 30 <= state.battery <= 100:

                return self.emergency_hold(
                    "BATTERY_LIMIT",
                    drone_id=d
                )

            if not 5 <= state.altitude <= 50:

                return self.emergency_hold(
                    "ALTITUDE_LIMIT",
                    drone_id=d
                )

            if abs(
                state.target_altitude-state.altitude
            ) > self.tracking_tolerance:

                return self.emergency_hold(
                    "UNEXPECTED_VERTICAL_COMMAND",
                    drone_id=d
                )

            actual = np.array([
                state.north,
                state.east
            ])

            before = np.asarray(
                expected_before[d], dtype=float
            )

            after = np.asarray(
                proposed_after[d], dtype=float
            )

            if (
                before.shape != (2,)
                or after.shape != (2,)
                or not np.isfinite(before).all()
                or not np.isfinite(after).all()
            ):

                return self.emergency_hold(
                    "INVALID_TRAJECTORY_POINT",
                    drone_id=d
                )

            error = float(np.linalg.norm(
                actual-before
            ))

            if error > self.tracking_tolerance:

                return self.emergency_hold(
                    "UNEXPECTED_POSITION",
                    drone_id=d,
                    tracking_error_m=error
                )

            command_error = math.hypot(
                state.target_north-state.north,
                state.target_east-state.east
            )

            if command_error > self.tracking_tolerance:

                return self.emergency_hold(
                    "UNEXPECTED_ACTIVE_COMMAND",
                    drone_id=d
                )

            movement = after-actual

            distance = float(
                np.linalg.norm(movement)
            )

            if distance > speed_limit*dt+1e-8:

                return self.emergency_hold(
                    "SPEED_LIMIT",
                    drone_id=d
                )

            if distance > 1e-9:

                if (
                    d not in moving_drones
                    or agent.role not in self.movable_roles
                    or agent.task == "RECOVERY_STABILIZATION"
                ):

                    return self.emergency_hold(
                        "UNAUTHORIZED_MOVEMENT",
                        drone_id=d
                    )

                self.stats["clearance_checks"] += 1

                try:

                    self.clearance_checker(
                        d, actual, after
                    )

                except Exception as error:

                    return self.emergency_hold(
                        "OBSTACLE_CLEARANCE_FAILED",
                        drone_id=d,
                        detail=str(error)
                    )

            velocity = movement/dt

            # Horizontal separation is intentional.
            # Vertical offsets cannot bypass the
            # exploration separation requirement.

            positions[d] = {
                "north": state.north,
                "east": state.east,
                "altitude": 0.0,
                "vn": float(velocity[0]),
                "ve": float(velocity[1]),
                "vd": 0.0
            }

        self.predictor.prediction_horizon = dt

        predictions = self.predictor.predict(
            positions
        )

        expected_pairs = (
            len(states)*(len(states)-1)//2
        )

        self.stats["pairs_checked"] += len(
            predictions
        )

        if len(predictions) != expected_pairs:

            return self.emergency_hold(
                "INCOMPLETE_COLLISION_PREDICTION"
            )

        # Independently calculate exact CPA for
        # small relative velocities as well.

        minimum = None

        for prediction in predictions:

            first = prediction["drone_1"]
            second = prediction["drone_2"]

            a = positions[first]
            b = positions[second]

            relative = np.array([
                b["north"]-a["north"],
                b["east"]-a["east"]
            ])

            change = np.array([
                b["vn"]-a["vn"],
                b["ve"]-a["ve"]
            ])*dt

            denominator = float(
                np.dot(change, change)
            )

            fraction = 0.0

            if denominator > 0:

                fraction = float(np.clip(
                    -np.dot(relative, change)
                    / denominator,
                    0.0,
                    1.0
                ))

            distance = float(np.linalg.norm(
                relative+fraction*change
            ))

            if not math.isfinite(distance):

                return self.emergency_hold(
                    "INVALID_COLLISION_PREDICTION"
                )

            minimum = (
                distance if minimum is None
                else min(minimum, distance)
            )

            if distance < self.engine.minimum_separation:

                return self.emergency_hold(
                    "PREDICTED_COLLISION",
                    drone_1=first,
                    drone_2=second,
                    predicted_separation_m=distance,
                    time_to_closest_approach_s=fraction*dt
                )

        if minimum is not None:

            self.minimum_predicted = (
                minimum
                if self.minimum_predicted is None
                else min(
                    self.minimum_predicted,
                    minimum
                )
            )

        self.stats["approved_steps"] += 1

        return {
            "approved": True,
            "status": "STEP_APPROVED",
            "abort_latched": False,
            "pairs_checked": len(predictions),
            "minimum_predicted_separation_m": minimum
        }

    def metrics(self):

        return {
            **self.stats,
            "abort_latched": self.latched,
            "minimum_predicted_separation_m":
                self.minimum_predicted,
            "safety_events": list(self.events)
        }
