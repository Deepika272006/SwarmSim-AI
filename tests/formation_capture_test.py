import asyncio
import json
import math
import numpy as np

from pathlib import Path

from backend.app.telemetry.telemetry_manager import TelemetryManager


async def main():

    manager = TelemetryManager(swarm_size=10)

    task = asyncio.create_task(manager.start())

    print("="*60)
    print("SWARMSIM AI - LIVE FORMATION CAPTURE")
    print("="*60)

    try:

        print("\nWaiting for fresh telemetry...")

        for _ in range(180):

            agents = manager.get_swarm_data()

            if len(agents) == 10 and all(
                a["connected"]
                and a["last_heartbeat"] > 0
                and 0 <= (
                    __import__("time").monotonic()
                    - a["last_heartbeat"]
                ) <= 2
                for a in agents
            ):
                break

            await asyncio.sleep(1)

        else:

            print("TELEMETRY TIMEOUT")
            return

        origin = json.loads(
            Path(
                "simulation/configs/mission_origin.json"
            ).read_text()
        )

        lat0 = origin["latitude"]
        lon0 = origin["longitude"]

        radius = 6378137.0

        positions = []

        print("\nLIVE DRONE POSITIONS")

        for a in sorted(
            agents,
            key=lambda x: x["drone_id"]
        ):

            north = radius * math.radians(
                a["latitude"] - lat0
            )

            east = (
                radius
                * math.cos(math.radians(lat0))
                * math.radians(
                    a["longitude"] - lon0
                )
            )

            altitude = a["altitude"]

            assert all(
                math.isfinite(v)
                for v in [north, east, altitude]
            )

            position = {
                "drone_id": a["drone_id"],
                "north": north,
                "east": east,
                "altitude": altitude,
                "armed": a["armed"],
                "in_air": a["in_air"]
            }

            positions.append(position)

            print(
                f"D{a['drone_id']:02d} | "
                f"N={north:7.2f} m | "
                f"E={east:7.2f} m | "
                f"ALT={altitude:6.2f} m | "
                f"Armed={a['armed']} | "
                f"Airborne={a['in_air']}"
            )

        print("\nPAIRWISE SEPARATION")

        pairs = []

        for i, a in enumerate(positions):

            for b in positions[i+1:]:

                distance = math.hypot(
                    a["north"]-b["north"],
                    a["east"]-b["east"]
                )

                pairs.append({
                    "drone_1": a["drone_id"],
                    "drone_2": b["drone_id"],
                    "horizontal_distance_m": distance
                })

        minimum = min(
            p["horizontal_distance_m"]
            for p in pairs
        )

        below_threshold = sum(
            p["horizontal_distance_m"] < 5
            for p in pairs
        )

        grounded = all(
            not p["armed"]
            and not p["in_air"]
            for p in positions
        )

        print("Total drones:", len(positions))
        print("Total pairs:", len(pairs))
        print("Minimum horizontal separation:",
              round(minimum, 3), "m")

        print("Pairs below 5 m:", below_threshold)
        print("All grounded and disarmed:", grounded)

        report = {
            "positions": positions,
            "pair_results": pairs,
            "minimum_horizontal_separation_m": minimum,
            "pairs_below_5m": below_threshold,
            "all_grounded_and_disarmed": grounded
        }

        Path("data/live_formation_positions.json").write_text(
            json.dumps(report, indent=2)
        )

        print("\nSaved: data/live_formation_positions.json")

        if grounded:
            print("FORMATION CAPTURE COMPLETED")
        else:
            print("UNEXPECTED FLIGHT STATE - DO NOT PROCEED")

    finally:

        task.cancel()

        await asyncio.gather(
            task, return_exceptions=True
        )


if __name__ == "__main__":
    asyncio.run(main())
