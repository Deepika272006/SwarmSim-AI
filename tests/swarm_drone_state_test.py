import json
from copy import deepcopy
from backend.app.storage.swarm_drone_state import capture, restore
from backend.app.simulation.lightweight_simulator import LightweightSimulator
from backend.app.mission.coordinate_converter import CoordinateConverter

def main():
    sim=LightweightSimulator(CoordinateConverter(47.3979709,8.5461636),488.218)
    for d in sim.states:
        sim.arm(d); sim.takeoff(d)
    for _ in range(11): sim.step(1)
    sim.inject_failure(2)
    p=json.loads(json.dumps(capture(sim),allow_nan=False))
    r=restore(p)
    assert len(r.states)==10 and r.simulation_time==sim.simulation_time
    assert r.states[2].failed and not r.agents[2].connected
    assert capture(r)==p
    print('PASS: ten drone round trip and failure isolation')
    r.step(.1)
    assert all((s.north,s.east,s.altitude)==(sim.states[d].north,sim.states[d].east,sim.states[d].altitude) for d,s in r.states.items())
    print('PASS: no movement after restore')
    for name, mutate in [('missing drone',lambda q:q['drones'].pop('10')),('active target',lambda q:q['drones']['1'].update(target_north=20)),('nonfinite battery',lambda q:q['drones']['1'].update(battery=float('nan'))),('collision',lambda q:q['drones']['1'].update(north=-.5,east=2.5,target_north=-.5,target_east=2.5))]:
        q=deepcopy(p); mutate(q)
        try: restore(q)
        except ValueError: print('PASS:',name,'rejected')
        else: raise AssertionError(name)
    print('ALL 6 DRONE STATE TESTS PASSED')
if __name__=='__main__': main()
