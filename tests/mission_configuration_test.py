from backend.app.mission.mission_configuration import (
    MissionConfiguration
)


def reject(name, **kwargs):

    try:
        MissionConfiguration(**kwargs)

    except ValueError:
        print("PASS:", name)

    else:
        raise AssertionError(name)


def main():

    config = MissionConfiguration("SWARM-001")

    assert config.drone_count == 10
    assert config.minimum_separation == 5.0

    print("PASS: default mission configuration")

    custom = MissionConfiguration(
        "CUSTOM-001",
        mission_altitude=15.0,
        max_cycles=5
    )

    assert custom.mission_altitude == 15.0
    assert custom.max_cycles == 5

    print("PASS: custom mission configuration")

    assert MissionConfiguration(
        **config.to_dict()
    ) == config

    print("PASS: configuration round trip")

    reject(
        "invalid mission ID rejected",
        mission_id="../invalid"
    )

    reject(
        "unsupported drone count rejected",
        mission_id="TEST",
        drone_count=20
    )

    reject(
        "unsafe altitude rejected",
        mission_id="TEST",
        mission_altitude=2
    )

    reject(
        "unsafe separation rejected",
        mission_id="TEST",
        minimum_separation=3
    )

    reject(
        "nonfinite altitude rejected",
        mission_id="TEST",
        mission_altitude=float("nan")
    )

    reject(
        "invalid cycle limit rejected",
        mission_id="TEST",
        max_cycles=0
    )

    reject(
        "invalid recovery limit rejected",
        mission_id="TEST",
        max_recoveries=-1
    )

    reject(
        "invalid replan interval rejected",
        mission_id="TEST",
        replan_interval=0
    )

    reject(
        "invalid feature flag rejected",
        mission_id="TEST",
        enable_recovery="yes"
    )

    print("\nALL 12 MISSION CONFIGURATION TESTS PASSED")


if __name__ == "__main__":
    main()
