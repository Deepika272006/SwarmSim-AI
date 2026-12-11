"""Stationary lightweight simulator checkpoints; never a live flight restore."""
import math
from dataclasses import asdict, fields
from backend.app.simulation.lightweight_simulator import LightweightSimulator, SimulatedDrone
from backend.app.mission.coordinate_converter import CoordinateConverter
from backend.app.mapping.virtual_environment import VirtualEnvironment


def capture(sim, environment=None):
    if type(sim) is not LightweightSimulator:
        raise ValueError('Lightweight simulator required')
    payload = {'version': 1, 'clock': sim.simulation_time,
               'origin': [sim.converter.origin_lat, sim.converter.origin_lon],
               'reference_altitude': sim.reference_altitude,
               'speeds': [sim.horizontal_speed, sim.vertical_speed],
               'drones': {str(d): asdict(s) for d,s in sim.states.items()}}
    restore(payload, environment=environment)  # validate before returning
    return payload


def number(v):
    if type(v) not in (int, float) or not math.isfinite(v):
        raise ValueError('Invalid numeric state')
    return v


def restore(payload, minimum_separation=5.0, environment=None):
    """Return a NEW simulator. Caller must separately approve mission resume."""
    if payload['version'] != 1:
        raise ValueError('Unsupported version')
    lat, lon = map(number, payload['origin'])
    if not -90 < lat < 90 or not -180 <= lon <= 180:
        raise ValueError('Invalid origin')
    sim = LightweightSimulator(CoordinateConverter(lat, lon), number(payload['reference_altitude']))
    sim.simulation_time = number(payload['clock'])
    if sim.simulation_time < 0 or payload['speeds'] != [2.0, 1.0]:
        raise ValueError('Invalid clock or speed configuration')
    if set(payload['drones']) != {str(d) for d in sim.states}:
        raise ValueError('Invalid drone identities')
    environment = environment if environment is not None else VirtualEnvironment()
    flags = {'armed', 'failed', 'landing'}
    for d in sim.states:
        raw = payload['drones'][str(d)]
        if set(raw) != {f.name for f in fields(SimulatedDrone)}:
            raise ValueError('Invalid drone fields')
        for k,v in raw.items():
            if k in flags:
                if type(v) is not bool:
                    raise ValueError('Invalid flight flag')
            else:
                number(v)
        s = SimulatedDrone(**raw)
        if not (-20 <= s.north <= 100 and 0 <= s.east <= 150 and 0 <= s.altitude <= 50 and 0 <= s.battery <= 100):
            raise ValueError('State outside limits')
        if environment.is_occupied(s.north,s.east) or s.landing or (not s.armed and s.altitude > .001):
            raise ValueError('Unsafe flight state')
        if not s.failed and (math.hypot(s.north-s.target_north,s.east-s.target_east)>1e-6 or abs(s.altitude-s.target_altitude)>1e-6):
            raise ValueError('Active movement cannot be checkpointed')
        if not s.failed and s.armed and s.battery < 30:
            raise ValueError('Insufficient reserve')
        # Never replay old targets, including frozen failed-drone targets.
        s.target_north,s.target_east,s.target_altitude = s.north,s.east,s.altitude
        s.velocity_north=s.velocity_east=s.velocity_down=0.0
        sim.states[d]=s
    if number(minimum_separation)<5 or sim.minimum_separation()<minimum_separation:
        raise ValueError('Unsafe separation')
    sim.publish_telemetry()
    return sim
