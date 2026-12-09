import json
from copy import deepcopy
from backend.app.storage.swarm_network_state import capture, restore
from backend.app.mission.unified_mission_engine import UnifiedMissionEngine
from backend.app.mission.coordinate_converter import CoordinateConverter

def new():
    return UnifiedMissionEngine(CoordinateConverter(47.3979709,8.5461636),488.218,continuous_mode=True,autonomous_exploration=True)

def main():
    e=new(); n=e.network
    n.submit(1,2,'TEST',{'value':1}); n.dispatch(); n.advance(1); e.sim.simulation_time=1
    n.submit(1,2,'TEST',{'value':2}); n.dispatch()
    n.submit(1,2,'TEST',{'value':3},priority=3)
    e.gossip.last_tick_time=1; e.gossip.tick_count=1
    s=capture(e); r=new(); r.sim.simulation_time=1; restore(r,s)
    assert capture(r)==s
    print('PASS: queues, inboxes, RNG and gossip round trip')
    for x in (e,r):
        x.network.dispatch(); x.network.advance(2); x.sim.simulation_time=2
    assert capture(e)==capture(r)
    print('PASS: deterministic delivery after restore')
    for name,mutate in [('clock mismatch',lambda q:q['network'].update(clock=9)),('invalid priority',lambda q:q['network']['outgoing'][0].__setitem__(0,9)),('sequence rollback',lambda q:q['packet'].update(sequence=0)),('duplicate queued packet',lambda q:q['network']['outgoing'].append(deepcopy(q['network']['outgoing'][0]))),('future gossip timestamp',lambda q:q['gossip'].update(last_tick_time=9))]:
        t=new(); t.sim.simulation_time=1; before=capture(t); q=deepcopy(s); mutate(q)
        try: restore(t,q)
        except ValueError: assert capture(t)==before; print('PASS:',name,'rejected atomically')
        else: raise AssertionError(name)
    print('ALL 7 NETWORK STATE TESTS PASSED')
if __name__=='__main__': main()
