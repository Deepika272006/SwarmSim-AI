from backend.app.swarm.role_manager import RoleManager


def main():

    manager = RoleManager()
    roles = manager.initialize()

    print("=" * 55)
    print("SWARMSIM AI - ROLE MANAGEMENT TEST")
    print("=" * 55)

    print("\nINITIAL ROLE ASSIGNMENTS")

    for drone_id, role in roles.items():
        print(f"D{drone_id:02d}: {role}")

    assert len(roles) == 10
    assert manager.get_distribution() == manager.ROLE_TARGETS

    print("\nTEST 1 PASSED: Initial role allocation")

    manager.switch_role(
        10,
        "SCOUT",
        "Additional exploration required"
    )

    assert manager.get_role(10) == "SCOUT"

    print("\nD10: RESERVE -> SCOUT")
    print("TEST 2 PASSED: Role switching")

    manager.switch_role(
        10,
        "RESERVE",
        "Exploration demand reduced"
    )

    assert manager.get_role(10) == "RESERVE"

    print("\nD10: SCOUT -> RESERVE")
    print("TEST 3 PASSED: Role restoration")

    assert len(manager.events) == 2

    print("\nTEST 4 PASSED: Role event history")

    assert not manager.switch_role(
        10, "RESERVE", "No change required"
    )

    assert len(manager.events) == 2

    print("TEST 5 PASSED: Duplicate event prevention")

    print("\nFINAL ROLE DISTRIBUTION")

    for role, count in manager.get_distribution().items():
        print(f"{role}: {count}")

    print("\nALL ROLE MANAGEMENT TESTS PASSED")


if __name__ == "__main__":
    main()
