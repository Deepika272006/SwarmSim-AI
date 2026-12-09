import math

from backend.app.mission.precision_navigation import (
    PrecisionNavigation
)


def main():

    nav = PrecisionNavigation(
        drone=None,
        converter=None,
        reference_altitude=488.2180244445801
    )

    print("="*60)
    print("SWARMSIM AI - PRECISION NAVIGATION TEST")
    print("="*60)

    print("\nTEST 1: EXACT TARGET")

    h, a = nav.calculate_error(
        21.5, 2.5, 10,
        21.5, 2.5, 10
    )

    assert h == 0
    assert a == 0
    assert nav.within_tolerance(h, a)

    print("TEST 1 PASSED")

    print("\nTEST 2: FALSE ARRIVAL PREVENTION")

    h, a = nav.calculate_error(
        20.5, 2.5, 10,
        21.5, 2.5, 10
    )

    assert h == 1.0
    assert not nav.within_tolerance(h, a)

    print("Initial route distance:", h, "m")
    print("TEST 2 PASSED")

    print("\nTEST 3: ACCEPTABLE POSITION ERROR")

    assert nav.within_tolerance(0.20, 0.30)

    print("TEST 3 PASSED")

    print("\nTEST 4: HORIZONTAL ERROR REJECTION")

    assert not nav.within_tolerance(0.30, 0.10)

    print("TEST 4 PASSED")

    print("\nTEST 5: ALTITUDE ERROR REJECTION")

    assert not nav.within_tolerance(0.10, 0.60)

    print("TEST 5 PASSED")

    print("\nTEST 6: INVALID TELEMETRY")

    assert not nav.within_tolerance(math.nan, 0)
    assert not nav.within_tolerance(0, math.inf)
    assert not nav.within_tolerance(-1, 0)

    print("TEST 6 PASSED")

    print("\nFINAL CONFIGURATION")
    print("Horizontal tolerance:", nav.horizontal_tolerance)
    print("Altitude tolerance:", nav.altitude_tolerance)
    print("Settling time:", nav.settling_time)

    print("\nALL SIX OFFLINE TESTS PASSED")
    print("NO FLIGHT COMMANDS EXECUTED")


if __name__ == "__main__":
    main()
