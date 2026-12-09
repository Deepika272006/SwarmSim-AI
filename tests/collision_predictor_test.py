from backend.app.swarm.collision_predictor import CollisionPredictor


predictor = CollisionPredictor()


def drone(north, east, altitude, vn, ve, vd):

    return {
        "north": north,
        "east": east,
        "altitude": altitude,
        "vn": vn,
        "ve": ve,
        "vd": vd
    }


scenarios = [
    (
        "Head-on conflict",
        drone(0, 0, 10, 2, 0, 0),
        drone(20, 0, 10, -2, 0, 0),
        "CRITICAL"
    ),
    (
        "Vertical separation",
        drone(0, 0, 10, 2, 0, 0),
        drone(20, 0, 13, -2, 0, 0),
        "WARNING"
    ),
    (
        "Moving apart",
        drone(0, 0, 10, -2, 0, 0),
        drone(20, 0, 10, 2, 0, 0),
        "SAFE"
    ),
    (
        "Stationary drones",
        drone(0, 0, 10, 0, 0, 0),
        drone(10, 0, 10, 0, 0, 0),
        "SAFE"
    )
]


for name, first, second, expected in scenarios:

    result = predictor.predict({
        1: first,
        2: second
    })[0]

    print(f"\n{name}")

    print(
        f"Current distance: "
        f"{result['current_distance']:.2f} m"
    )

    print(
        f"Predicted distance: "
        f"{result['predicted_distance']:.2f} m"
    )

    print(
        f"Time to closest approach: "
        f"{result['time_to_closest_approach']:.2f} s"
    )

    print(f"Risk: {result['risk']}")

    assert result["risk"] == expected

    print("TEST PASSED")


print("\nALL COLLISION PREDICTION TESTS PASSED")
