import math
import numpy as np

from backend.app.exploration.information_gain import InformationGain


class TargetRanker:

    def __init__(self):

        self.gain_engine = InformationGain()
        self.min_battery = 30.0
        self.sensor_radius = 20.0

    def rank(self, targets, probabilities, grid, drone):

        p = np.asarray(probabilities, dtype=float)

        battery = float(drone["battery"])

        if not math.isfinite(battery):
            return []

        if not self.min_battery <= battery <= 100:
            return []

        if not drone.get("available", False):
            return []

        if not drone.get("telemetry_fresh", False):
            return []

        dn = float(drone["north"])
        de = float(drone["east"])

        if not all(math.isfinite(v) for v in (dn, de)):
            return []

        gain_map = self.gain_engine.calculate_gain(p)

        rows, cols = np.indices(p.shape)

        north = (
            grid.origin_north
            + (rows + 0.5)*grid.resolution
        )

        east = (
            grid.origin_east
            + (cols + 0.5)*grid.resolution
        )

        max_gain = (
            math.pi
            * (self.sensor_radius/grid.resolution)**2
            * float(self.gain_engine.calculate_gain(0.5))
        )

        rankings = []

        for target in targets:

            n = float(target["north"])
            e = float(target["east"])

            if not (-20 <= n <= 100 and 0 <= e <= 150):
                continue

            r = target["row"]
            c = target["col"]

            if not (0 <= r < p.shape[0]
                    and 0 <= c < p.shape[1]):
                continue

            if p[r, c] > 0.3:
                continue

            mask = (
                (north-n)**2 + (east-e)**2
                <= self.sensor_radius**2
            )

            gain = float(gain_map[mask].sum())

            distance = math.hypot(n-dn, e-de)

            gain_score = min(gain/max_gain, 1.0)
            distance_score = 1/(1+distance/20)
            battery_score = battery/100

            utility = (
                0.60*gain_score
                + 0.25*distance_score
                + 0.15*battery_score
            )

            rankings.append({
                **target,
                "drone_id": drone["drone_id"],
                "information_gain_bits": gain,
                "distance_m": distance,
                "battery": battery,
                "utility": utility
            })

        return sorted(
            rankings,
            key=lambda x: (-x["utility"], x["target_id"])
        )
