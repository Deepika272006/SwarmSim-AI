import asyncio
import math
import time


class PrecisionNavigation:

    def __init__(
        self,
        drone,
        converter,
        reference_altitude,
        horizontal_tolerance=0.25,
        altitude_tolerance=0.5,
        settling_time=3.0
    ):

        self.drone = drone
        self.converter = converter
        self.reference_altitude = reference_altitude

        self.horizontal_tolerance = horizontal_tolerance
        self.altitude_tolerance = altitude_tolerance
        self.settling_time = settling_time

    def calculate_error(
        self,
        current_north,
        current_east,
        current_altitude,
        target_north,
        target_east,
        target_altitude
    ):

        horizontal_error = math.hypot(
            target_north - current_north,
            target_east - current_east
        )

        altitude_error = abs(
            target_altitude - current_altitude
        )

        return horizontal_error, altitude_error

    def within_tolerance(
        self,
        horizontal_error,
        altitude_error
    ):

        return (
            math.isfinite(horizontal_error)
            and math.isfinite(altitude_error)
            and 0 <= horizontal_error
            <= self.horizontal_tolerance
            and 0 <= altitude_error
            <= self.altitude_tolerance
        )

    async def goto_waypoint(
        self,
        north,
        east,
        altitude,
        safety_check,
        timeout=180
    ):

        if not all(
            math.isfinite(v)
            for v in [north, east, altitude]
        ):
            raise ValueError("Invalid waypoint")

        if not safety_check():
            raise RuntimeError("Safety check failed")

        latitude, longitude = (
            self.converter.local_to_global(
                north, east
            )
        )

        absolute_altitude = (
            self.reference_altitude + altitude
        )

        started = time.monotonic()

        await asyncio.wait_for(
            self.drone.action.goto_location(
                latitude,
                longitude,
                absolute_altitude,
                0.0
            ),
            timeout=15
        )

        async def wait_for_arrival():

            settled_since = None
            previous_sample = None

            stream = self.drone.telemetry.position()

            try:

                while True:

                    if not safety_check():
                        raise RuntimeError(
                            "Safety check failed during navigation"
                        )

                    position = await asyncio.wait_for(
                        anext(stream),
                        timeout=2.0
                    )

                    now = time.monotonic()

                    if (
                        previous_sample is not None
                        and now - previous_sample > 2.0
                    ):
                        settled_since = None

                    previous_sample = now

                    if not safety_check():
                        raise RuntimeError(
                            "Safety check failed"
                        )

                    current_north, current_east = (
                        self.converter.global_to_local(
                            position.latitude_deg,
                            position.longitude_deg
                        )
                    )

                    current_altitude = (
                        position.absolute_altitude_m
                        - self.reference_altitude
                    )

                    h_error, a_error = self.calculate_error(
                        current_north,
                        current_east,
                        current_altitude,
                        north,
                        east,
                        altitude
                    )

                    print(
                        f"Horizontal error: {h_error:.3f} m | "
                        f"Altitude error: {a_error:.3f} m"
                    )

                    if self.within_tolerance(
                        h_error, a_error
                    ):

                        if settled_since is None:
                            settled_since = now

                        if (
                            now - settled_since
                            >= self.settling_time
                        ):

                            return {
                                "status": "WAYPOINT_REACHED",
                                "horizontal_error_m": h_error,
                                "altitude_error_m": a_error,
                                "travel_time_s": now - started
                            }

                    else:
                        settled_since = None

            finally:
                await stream.aclose()

        return await asyncio.wait_for(
            wait_for_arrival(),
            timeout=timeout
        )
