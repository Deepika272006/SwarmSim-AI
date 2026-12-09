import math
import time

from dataclasses import dataclass

from backend.app.agents.drone_agent import DroneAgent


SPAWN_POSITIONS = {
    1: (8.5, 2.5),
    2: (-0.5, 2.5),
    3: (-6.5, 9.5),
    4: (20.5, 2.5),
    5: (14.5, 9.5),
    6: (20.5, 17.5),
    7: (4.5, 24.5),
    8: (5.5, 11.5),
    9: (-1.5, 17.5),
    10: (11.5, 18.5)
}


@dataclass
class SimulatedDrone:

    north: float
    east: float
    altitude: float = 0.0

    target_north: float = 0.0
    target_east: float = 0.0
    target_altitude: float = 0.0

    velocity_north: float = 0.0
    velocity_east: float = 0.0
    velocity_down: float = 0.0

    battery: float = 100.0

    armed: bool = False
    failed: bool = False
    landing: bool = False


class LightweightSimulator:

    def __init__(self, converter, reference_altitude):

        self.converter = converter
        self.reference_altitude = reference_altitude

        self.simulation_time = 0.0

        self.horizontal_speed = 2.0
        self.vertical_speed = 1.0

        self.agents = {}
        self.states = {}

        for drone_id, position in SPAWN_POSITIONS.items():

            north, east = position

            self.states[drone_id] = SimulatedDrone(
                north=north,
                east=east,
                target_north=north,
                target_east=east
            )

            self.agents[drone_id] = DroneAgent(
                drone_id=drone_id,
                udp_port=14539 + drone_id,
                grpc_port=50050 + drone_id
            )

        self.publish_telemetry()

    def available(self, drone_id):

        state = self.states[drone_id]

        if state.failed:
            raise RuntimeError("Drone unavailable")

        return state

    def arm(self, drone_id):

        state = self.available(drone_id)

        if state.battery < 30:
            raise RuntimeError("Insufficient battery")

        if state.altitude > 0.01:
            raise RuntimeError("Drone not grounded")

        state.armed = True

    def takeoff(self, drone_id, altitude=10.0):

        state = self.available(drone_id)

        if not state.armed:
            raise RuntimeError("Drone not armed")

        if not math.isfinite(altitude):
            raise ValueError("Invalid altitude")

        if not 5.0 <= altitude <= 50.0:
            raise ValueError("Altitude outside limits")

        state.landing = False
        state.target_altitude = altitude

    def goto(self, drone_id, north, east, altitude):

        state = self.available(drone_id)

        if not state.armed or state.altitude < 5.0:
            raise RuntimeError("Drone not flight ready")

        if state.landing:
            raise RuntimeError("Landing in progress")

        if not all(
            math.isfinite(v)
            for v in (north, east, altitude)
        ):
            raise ValueError("Non-finite target")

        if not -20 <= north <= 100:
            raise ValueError("North geofence violation")

        if not 0 <= east <= 150:
            raise ValueError("East geofence violation")

        if not 5 <= altitude <= 50:
            raise ValueError("Altitude geofence violation")

        state.target_north = north
        state.target_east = east
        state.target_altitude = altitude

    def hold(self, drone_id):

        state = self.available(drone_id)

        state.target_north = state.north
        state.target_east = state.east
        state.target_altitude = state.altitude

    def land(self, drone_id):

        state = self.available(drone_id)

        state.target_north = state.north
        state.target_east = state.east
        state.target_altitude = 0.0
        state.landing = True

    def inject_failure(self, drone_id):

        state = self.states[drone_id]

        state.failed = True

        state.velocity_north = 0.0
        state.velocity_east = 0.0
        state.velocity_down = 0.0

        self.publish_telemetry()

    def restore(self, drone_id):

        state = self.states[drone_id]

        state.target_north = state.north
        state.target_east = state.east
        state.target_altitude = state.altitude
        state.failed = False

        self.publish_telemetry()

    def step(self, dt=0.1):

        if not math.isfinite(dt) or not 0 < dt <= 1:
            raise ValueError("Invalid simulation step")

        for state in self.states.values():

            if state.failed or not state.armed:
                continue

            old_north = state.north
            old_east = state.east
            old_altitude = state.altitude

            dn = state.target_north - state.north
            de = state.target_east - state.east

            distance = math.hypot(dn, de)

            if distance > 1e-9:

                movement = min(
                    distance,
                    self.horizontal_speed * dt
                )

                state.north += dn / distance * movement
                state.east += de / distance * movement

            dz = state.target_altitude - state.altitude

            vertical_movement = min(
                abs(dz),
                self.vertical_speed * dt
            )

            state.altitude += math.copysign(
                vertical_movement, dz
            )

            state.velocity_north = (
                state.north - old_north
            ) / dt

            state.velocity_east = (
                state.east - old_east
            ) / dt

            state.velocity_down = -(
                state.altitude - old_altitude
            ) / dt

            if state.altitude > 0.01:

                state.battery = max(
                    0.0,
                    state.battery - 0.02 * dt
                )

            if state.landing and state.altitude <= 1e-9:

                state.altitude = 0.0
                state.armed = False
                state.landing = False

                state.velocity_north = 0.0
                state.velocity_east = 0.0
                state.velocity_down = 0.0

        self.simulation_time += dt

        self.publish_telemetry()

    def publish_telemetry(self):

        now = time.monotonic()

        for drone_id, state in self.states.items():

            agent = self.agents[drone_id]

            if state.failed:

                agent.connected = False
                agent.status = "DISCONNECTED"

                continue

            latitude, longitude = (
                self.converter.local_to_global(
                    state.north,
                    state.east
                )
            )

            agent.latitude = latitude
            agent.longitude = longitude

            agent.altitude = state.altitude

            agent.absolute_altitude = (
                self.reference_altitude + state.altitude
            )

            agent.velocity_north = state.velocity_north
            agent.velocity_east = state.velocity_east
            agent.velocity_down = state.velocity_down

            agent.battery = state.battery

            agent.connected = True
            agent.armed = state.armed
            agent.in_air = state.altitude > 0.01
            agent.status = "ONLINE"

            agent.last_heartbeat = now
            agent.last_velocity_update = now
            agent.last_armed_update = now
            agent.last_in_air_update = now

    def minimum_separation(self):

        states = list(self.states.values())

        return min(
            math.dist(
                (a.north, a.east, a.altitude),
                (b.north, b.east, b.altitude)
            )
            for i, a in enumerate(states)
            for b in states[i + 1:]
        )

    def get_swarm_data(self):

        return [
            agent.to_dict()
            for agent in self.agents.values()
        ]
