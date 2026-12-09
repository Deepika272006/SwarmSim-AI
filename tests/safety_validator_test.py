from backend.app.swarm.safety_validator import SafetyValidator

validator = SafetyValidator()

position = {
    "north": 30.0,
    "east": 25.0,
    "altitude": 10.0
}

scenarios = [
    ("Valid lateral maneuver", (0, 2, 0), 0.5, 14.14, True),
    ("Excessive speed", (0, 8, 0), 0.5, 14.14, False),
    ("Unsafe descent", (0, 0, 1), 0.5, 8.94, False),
    ("Stale telemetry", (0, 2, 0), 8.0, 14.14, False),
    ("Insufficient separation", (0, 2, 0), 0.5, 3.0, False),
    ("Boundary violation", (-6, 0, 0), 0.5, 14.14, False)
]

for name, velocity, age, separation, expected in scenarios:

    candidate = {
        "velocity": velocity,
        "minimum_separation": separation
    }

    result = validator.validate(
        position,
        candidate,
        age
    )

    print(f"\n{name}")

    print(
        "Decision:",
        "APPROVED" if result["approved"] else "REJECTED"
    )

    for reason in result["reasons"]:
        print("Reason:", reason)

    assert result["approved"] == expected

    print("TEST PASSED")

print("\nALL SAFETY VALIDATION TESTS PASSED")
