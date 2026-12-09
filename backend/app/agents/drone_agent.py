import time
from dataclasses import dataclass, asdict

@dataclass
class DroneAgent:
    drone_id: int
    udp_port: int
    grpc_port: int

    latitude: float = 0.0
    longitude: float = 0.0
    altitude: float = 0.0
    absolute_altitude: float = 0.0
    battery: float = 100.0

    velocity_north: float = 0.0
    velocity_east: float = 0.0
    velocity_down: float = 0.0

    connected: bool = False
    armed: bool = False
    in_air: bool = False

    role: str = "IDLE"
    status: str = "OFFLINE"
    task: str = "UNASSIGNED"

    last_heartbeat: float = 0.0
    last_velocity_update: float = 0.0
    last_armed_update: float = 0.0
    last_in_air_update: float = 0.0

    def heartbeat(self):
        self.last_heartbeat = time.monotonic()

    def heartbeat_age(self):
        if self.last_heartbeat == 0:
            return float("inf")
        return time.monotonic() - self.last_heartbeat

    def to_dict(self):
        return asdict(self)
