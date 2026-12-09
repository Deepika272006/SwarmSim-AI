import json
from copy import deepcopy
from backend.app.storage.swarm_map_state import capture,restore
from backend.app.mission.unified_mission_engine import UnifiedMissionEngine
from backend.app.mission.coordinate_converter import CoordinateConverter

def engine(): return UnifiedMissionEngine(CoordinateConverter(47.3979709,8.5461636),488.218,continuous_mode=True,autonomous_exploration=True)
def main():
    a=engine(); a.preflight(); a.takeoff(); a.scan_swarm()
    p=json.loads(json.dumps(capture(a),allow_nan=False)); b=engine(); b.sim.simulation_time=a.sim.simulation_time
    restore(b,p); assert capture(b)==p
    assert all(a.maps[d].snapshot()==b.maps[d].snapshot() for d in a.maps)
    print('PASS: ten maps and scan state round trip')
    assert b.maps[1] is b.mappers[1].adapter.local_map
    print('PASS: map references preserved')
    m=b.maps[1]; old=m.sequence; o=m.observe(0,0,False); assert o['sequence']==old+1
    assert m.merge({'observations':[o]})['duplicates']==1
    print('PASS: observation sequence and duplicate rejection')
    for name,mutate in [('missing map',lambda q:q['maps'].pop('10')),('sequence rollback',lambda q:q['maps']['1'].update(sequence=0)),('duplicate observation',lambda q:q['maps']['1']['observations'].append(q['maps']['1']['observations'][0])),('future scan time',lambda q:q['continuous']['last_scan_times'].update({'1':1e9}))]:
        q=deepcopy(p); mutate(q); before=capture(b)
        try: restore(b,q)
        except ValueError: assert capture(b)==before; print('PASS:',name,'rejected atomically')
        else: raise AssertionError(name)
    print('ALL 7 MAP STATE TESTS PASSED')
if __name__=='__main__': main()
