from backend.app.swarm.role_manager import RoleManager
from backend.app.swarm.role_allocator import RoleAllocator
from backend.app.swarm.role_reintegration import RoleReintegration


def main():

    manager = RoleManager()
    manager.initialize()

    allocator = RoleAllocator(manager)

    reintegration = RoleReintegration(
        manager, stability_time=10
    )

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

    print("=" * 60)
    print("SWARMSIM AI - ROLE REINTEGRATION")
    print("=" * 60)

    print("\nSCENARIO 1: ROLE FAILURE")

    candidates[6]["health"] = "UNRESPONSIVE"

    result = allocator.replace_failed_role(
        6, candidates
    )

    assert result["selected"]["drone_id"] == 10

    reintegration.register_replacement(
        6, 10, "RELAY"
    )

    assert manager.get_role(10) == "RELAY"

    print("D06 unavailable")
    print("D10: RESERVE -> RELAY")
    print("TEST 1 PASSED")

    print("\nSCENARIO 2: TEMPORARY RECOVERY")

    candidates[6]["health"] = "HEALTHY"

    reintegration.evaluate(candidates, now=100)

    result = reintegration.evaluate(
        candidates, now=105
    )

    assert not result
    assert manager.get_role(10) == "RELAY"

    print("D06 healthy for only 5 seconds")
    print("Premature role restoration prevented")
    print("TEST 2 PASSED")

    print("\nSCENARIO 3: RECOVERY INTERRUPTED")

    candidates[6]["health"] = "DEGRADED"

    reintegration.evaluate(candidates, now=106)

    assert 6 not in reintegration.healthy_since

    print("Stability timer reset")
    print("TEST 3 PASSED")

    print("\nSCENARIO 4: STABLE RECOVERY")

    candidates[6]["health"] = "HEALTHY"

    reintegration.evaluate(candidates, now=110)

    result = reintegration.evaluate(
        candidates, now=120
    )

    assert len(result) == 1
    assert manager.get_role(6) == "RELAY"
    assert manager.get_role(10) == "RESERVE"

    print("D06 healthy for 10 seconds")
    print("D06 original role restored")
    print("D10: RELAY -> RESERVE")
    print("TEST 4 PASSED")

    print("\nSCENARIO 5: DUPLICATE PREVENTION")

    result = reintegration.evaluate(
        candidates, now=130
    )

    assert not result
    assert len(reintegration.events) == 1

    assert (
        allocator.active_distribution(candidates)
        == manager.ROLE_TARGETS
    )

    print("No duplicate reintegration events")
    print("Original role distribution restored")
    print("TEST 5 PASSED")

    print("\nFINAL ROLE DISTRIBUTION")

    for role, count in manager.get_distribution().items():
        print(f"{role}: {count}")

    print("\nALL ROLE REINTEGRATION TESTS PASSED")


if __name__ == "__main__":
    main()
