from copy import deepcopy


class RouteReassignment:

    def remap(self, optimized, selected):

        assignments = optimized["assignments"]

        slot_to_drone = {
            a["formation_slot"]: a["drone_id"]
            for a in assignments
        }

        if len(slot_to_drone) != 10:
            raise ValueError("Invalid formation slots")

        if len(set(slot_to_drone.values())) != 10:
            raise ValueError("Duplicate drone assignment")

        allocation = selected["allocation"]

        routes = []

        for route in allocation["assignments"]:

            slot = route["drone_id"]

            updated = deepcopy(route)

            updated["formation_slot"] = slot

            updated["drone_id"] = (
                slot_to_drone[slot]
            )

            routes.append(updated)

        positions = []

        for a in assignments:

            positions.append({
                "drone_id": a["drone_id"],
                "formation_slot": a["formation_slot"],
                "north": a["goal_north"],
                "east": a["goal_east"],
                "row": a["row"],
                "col": a["col"]
            })

        delays = {
            slot_to_drone[int(slot)]: delay
            for slot, delay in
            selected["schedule"]["delays"].items()
        }

        active = {
            r["drone_id"]
            for r in routes
        }

        standby = sorted(
            set(slot_to_drone.values()) - active
        )

        return {
            "assignments": routes,
            "positions": positions,
            "delays": delays,
            "standby_drones": standby,
            "slot_to_drone": slot_to_drone,
            "status": "ROUTES_REASSIGNED"
        }
