import math


class ContinuousDistributedMapper:

    def __init__(
        self,
        simulator,
        mappers,
        movement_threshold=2.0,
        scan_interval=1.0
    ):

        if (
            not math.isfinite(movement_threshold)
            or movement_threshold <= 0
        ):
            raise ValueError("Invalid movement threshold")

        if (
            not math.isfinite(scan_interval)
            or scan_interval <= 0
        ):
            raise ValueError("Invalid scan interval")

        if set(simulator.states) != set(mappers):
            raise ValueError("Mapper and fleet mismatch")

        self.sim = simulator
        self.mappers = mappers

        self.movement_threshold = movement_threshold
        self.scan_interval = scan_interval

        self.last_positions = {}
        self.last_scan_times = {}

        self.scan_counts = {
            drone_id: 0
            for drone_id in self.mappers
        }

        self.events = []

        self.stats = {
            "cycles": 0,
            "integrated": 0,
            "stationary": 0,
            "unavailable": 0,
            "not_airborne": 0,
            "rate_limited": 0,
            "invalid_position": 0,
            "total_rays": 0,
            "total_hits": 0,
            "new_observations": 0
        }

    def update(self):

        now = self.sim.simulation_time

        result = {
            "integrated": 0,
            "stationary": 0,
            "unavailable": 0,
            "not_airborne": 0,
            "rate_limited": 0,
            "invalid_position": 0,
            "total_rays": 0,
            "total_hits": 0,
            "new_observations": 0
        }

        reports = []

        for drone_id in sorted(self.mappers):

            state = self.sim.states[drone_id]
            agent = self.sim.agents[drone_id]

            if state.failed or not agent.connected:

                result["unavailable"] += 1
                continue

            if (
                not state.armed
                or state.altitude < 5.0
                or state.landing
            ):

                result["not_airborne"] += 1
                continue

            north = state.north
            east = state.east

            mapper = self.mappers[drone_id]

            if (
                not all(
                    math.isfinite(value)
                    for value in (north, east)
                )
                or mapper.adapter.world_to_grid(
                    north, east
                ) is None
                or mapper.environment.is_occupied(
                    north, east
                )
            ):

                result["invalid_position"] += 1
                continue

            previous = self.last_positions.get(
                drone_id
            )

            if previous is not None:

                movement = math.hypot(
                    north - previous[0],
                    east - previous[1]
                )

                if movement + 1e-9 < (
                    self.movement_threshold
                ):

                    result["stationary"] += 1
                    continue

            last_time = self.last_scan_times.get(
                drone_id,
                float("-inf")
            )

            if now - last_time + 1e-9 < (
                self.scan_interval
            ):

                result["rate_limited"] += 1
                continue

            report = mapper.scan(
                north,
                east
            )

            if report["status"] != "SCAN_INTEGRATED":

                raise RuntimeError(
                    "Unexpected scan integration status"
                )

            self.last_positions[drone_id] = (
                north,
                east
            )

            self.last_scan_times[drone_id] = now

            self.scan_counts[drone_id] += 1

            result["integrated"] += 1

            result["total_rays"] += report[
                "ray_count"
            ]

            result["total_hits"] += report[
                "obstacle_hits"
            ]

            result["new_observations"] += report[
                "new_observations"
            ]

            event = {
                "event": "DISTRIBUTED_SCAN",
                "simulation_time_s": now,
                **report
            }

            self.events.append(event)

            reports.append(event)

        self.stats["cycles"] += 1

        for key, value in result.items():

            self.stats[key] += value

        return {
            **result,
            "simulation_time_s": now,
            "reports": reports
        }

    def metrics(self):

        return {
            **self.stats,
            "movement_threshold_m":
                self.movement_threshold,
            "scan_interval_s":
                self.scan_interval,
            "scans_per_drone":
                self.scan_counts.copy(),
            "last_scan_times":
                self.last_scan_times.copy(),
            "last_positions":
                self.last_positions.copy()
        }
