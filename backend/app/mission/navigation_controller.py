import asyncio
import math
import time


class NavigationController:

    def __init__(self, drone, converter, home_altitude):
        self.drone = drone
        self.converter = converter
        self.home_altitude = home_altitude

    async def goto_waypoint(self, north, east, altitude):

        latitude, longitude = self.converter.local_to_global(
            north, east
        )

        absolute_altitude = self.home_altitude + altitude

        print(f"\nNavigating to N={north} m, E={east} m")

        await self.drone.action.goto_location(
            latitude,
            longitude,
            absolute_altitude,
            0.0
        )

        async def wait_for_arrival():

            async for position in self.drone.telemetry.position():

                current_north, current_east = (
                    self.converter.global_to_local(
                        position.latitude_deg,
                        position.longitude_deg
                    )
                )

                distance = math.hypot(
                    north - current_north,
                    east - current_east
                )

                altitude_error = abs(
                    position.absolute_altitude_m -
                    absolute_altitude
                )

                print(
                    f"\rRemaining distance: {distance:.2f} m | "
                    f"Altitude error: {altitude_error:.2f} m",
                    end="",
                    flush=True
                )

                if distance <= 1.5 and altitude_error <= 1.0:
                    print("\nWAYPOINT REACHED")
                    return

        start = time.monotonic()

        await asyncio.wait_for(
            wait_for_arrival(),
            timeout=180
        )

        print(f"Travel time: {time.monotonic()-start:.2f} s")
