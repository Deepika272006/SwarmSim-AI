from backend.app.mission.mission_configuration import MissionConfiguration
from backend.app.mission.unified_mission_orchestrator import UnifiedMissionOrchestrator
from backend.app.mapping.virtual_environment import VirtualEnvironment

for lat, lon, profile in [(13.08,80.27,"urban"),(19.07,72.87,"rural")]:
    c = MissionConfiguration(mission_id="ADAPTIVE-TEST", enable_checkpoints=False)
    o = UnifiedMissionOrchestrator(c, deployment={"origin":{"latitude":lat,"longitude":lon}}, environment_profile=profile)
    assert o.engine.environment.obstacles == VirtualEnvironment.from_deployment(lat,lon,profile).obstacles
    assert o.engine.sim.converter.origin_lat == lat
    assert o.engine.sim.converter.origin_lon == lon
    assert o.snapshot()["environment"]["profile"] == profile
    o.engine.require_safe()
    print("PASS:", profile, "deployment geometry, origin, snapshot and launch safety")
