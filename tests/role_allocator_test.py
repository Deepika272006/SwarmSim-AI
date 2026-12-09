from backend.app.swarm.role_manager import RoleManager
from backend.app.swarm.role_allocator import RoleAllocator


def main():

    manager = RoleManager()
    manager.initialize()

    allocator = RoleAllocator(manager)

    candidates = {}

    for drone_id in range(1, 11):

        candidates[drone_id] = {
            "battery": 95.0,
            "health": "HEALTHY",
            "connectivity": 0.9,
            "workload": 0,
            "telemetry_fresh": True,
            "suitability": {
                role: 0.8
                for role in manager.ROLE_TARGETS
            }
        }

    candidates[10]["suitability"]["RELAY"] = 0.95

    print("=" * 60)
    print("SWARMSIM AI - AUTONOMOUS ROLE ALLOCATION")
    print("=" * 60)

    print("\nINITIAL ACTIVE ROLES")

    for role, count in allocator.active_distribution(
        candidates
    ).items():

        print(f"{role}: {count}")

    print("\nSCENARIO 1: RELAY DRONE FAILURE")

    candidates[6]["health"] = "UNRESPONSIVE"

    result = allocator.replace_failed_role(
        6, candidates
    )

    assert result["status"] == "ROLE_RECOVERED"
    assert result["selected"]["drone_id"] == 10
    assert manager.get_role(10) == "RELAY"

    print("D06 unavailable")
    print("D10 automatically selected")
    print("D10: RESERVE -> RELAY")

    print(
        f"Utility score: "
        f"{result['selected']['score']:.4f}"
    )

    distribution = allocator.active_distribution(
        candidates
    )

    assert distribution["RELAY"] == 1

    print("Active relay role restored")
    print("TEST 1 PASSED")

    print("\nSCENARIO 2: NO RESERVE AVAILABLE")

    candidates[4]["health"] = "UNRESPONSIVE"

    result = allocator.replace_failed_role(
        4, candidates
    )

    assert result["selected"] is None

    print("No eligible replacement")
    print("TEST 2 PASSED")

    print("\nSCENARIO 3: LOW BATTERY RESERVE")

    manager.switch_role(
        10, "RESERVE", "Reset test scenario"
    )

    candidates[10]["battery"] = 15.0

    result = allocator.replace_failed_role(
        6, candidates
    )

    assert result["selected"] is None

    print("Low battery candidate rejected")
    print("TEST 3 PASSED")

    print("\nSCENARIO 4: STALE TELEMETRY")

    candidates[10]["battery"] = 95.0
    candidates[10]["telemetry_fresh"] = False

    result = allocator.replace_failed_role(
        6, candidates
    )

    assert result["selected"] is None

    print("Stale telemetry candidate rejected")
    print("TEST 4 PASSED")

    print("\nALL AUTONOMOUS ROLE ALLOCATION TESTS PASSED")


if __name__ == "__main__":
    main()
