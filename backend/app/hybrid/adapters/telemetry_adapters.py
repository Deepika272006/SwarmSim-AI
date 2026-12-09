from backend.app.hybrid.core.contracts import (
    DroneState,
    Phase,
    global_to_world
)


class PX4TelemetryAdapter:

    backend = "px4"

    def __init__(
        self, drone_id, manager,
        converter, reference_altitude
    ):

        self.drone_id = drone_id
        self.id = f"D{drone_id:02d}"
        self.manager = manager
        self.converter = converter
        self.reference_altitude = reference_altitude

    def snapshot(self):

        a = self.manager.agents[self.drone_id]

        pos = global_to_world(
            self.converter,
            a.latitude,
            a.longitude,
            a.absolute_altitude,
            self.reference_altitude
        )

        vel = (
            a.velocity_east,
            a.velocity_north,
            -a.velocity_down
        )

        phase = (
            Phase.FAILED if not a.connected
            else Phase.HOLD if a.in_air
            else Phase.PREFLIGHT if a.armed
            else Phase.GROUNDED
        )

        return DroneState(
            id=self.id,
            backend=self.backend,
            pos=pos,
            vel=vel,
            battery=a.battery,
            armed=a.armed,
            in_air=a.in_air,
            phase=phase,
            connected=a.connected,
            rx={
                "position": a.last_heartbeat,
                "velocity": a.last_velocity_update,
                "armed": a.last_armed_update,
                "in_air": a.last_in_air_update
            }
        )


class LiteTelemetryAdapter:

    backend = "lite"

    def __init__(self, drone_id, simulator):

        self.drone_id = drone_id
        self.id = f"D{drone_id:02d}"
        self.simulator = simulator

    def snapshot(self):

        s = self.simulator.states[self.drone_id]
        a = self.simulator.agents[self.drone_id]

        phase = (
            Phase.FAILED if s.failed
            else Phase.LANDING if s.landing
            else Phase.HOLD if a.in_air
            else Phase.PREFLIGHT if s.armed
            else Phase.GROUNDED
        )

        return DroneState(
            id=self.id,
            backend=self.backend,
            pos=(s.east, s.north, s.altitude),
            vel=(
                s.velocity_east,
                s.velocity_north,
                -s.velocity_down
            ),
            battery=s.battery,
            armed=s.armed,
            in_air=a.in_air,
            phase=phase,
            connected=a.connected,
            rx={
                "position": a.last_heartbeat,
                "velocity": a.last_velocity_update,
                "armed": a.last_armed_update,
                "in_air": a.last_in_air_update
            }
        )
