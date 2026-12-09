"""JSON checkpoint for the lightweight scheduled network and incremental gossip."""
import json
import math
import heapq
import random
from copy import deepcopy
from dataclasses import asdict
from backend.app.communication.packet_engine import Packet

N = ('clock','sequence','inboxes','events','statistics')
P = ('base_latency','loss_factor','max_retries','sequence','inboxes','events','statistics')
G = ('batch_size','rounds','stats','advertisement_interval','dispatch_budget','last_advertisement','tick_count','processed_messages','dispatched_packets','deferred_rounds','maximum_queue_depth','last_tick_time')

def fields(obj, names):
    return {k: deepcopy(getattr(obj,k)) for k in names}

def capture(engine):
    n=engine.network; p=n.engine; g=engine.gossip
    data={'network':fields(n,N),'packet':fields(p,P),'gossip':fields(g,G)}
    data['network']['outgoing']=[[-priority,seq,asdict(pkt)] for priority,seq,pkt in sorted(n.outgoing)]
    data['network']['in_flight']=deepcopy(sorted(n.in_flight))
    data['packet']['delivered_ids']=sorted(p.delivered_ids)
    data['packet']['random_state']=p.random.getstate()
    data['mesh_range']=engine.mesh.communication_range
    return json.loads(json.dumps(data,allow_nan=False))

def restore(engine, data):
    """Restore after simulator/maps. Validate before replacing communication state."""
    data=json.loads(json.dumps(data,allow_nan=False))
    n=engine.network; p=n.engine; g=engine.gossip
    a,b,c=(data[k] for k in ('network','packet','gossip'))
    def require(ok):
        if not ok: raise ValueError('Invalid network checkpoint')
    def count(v): return type(v) is int and v>=0
    def number(v): return type(v) in (int,float) and math.isfinite(v) and v>=0
    require(set(a)==set(N)|{'outgoing','in_flight'} and set(b)==set(P)|{'delivered_ids','random_state'} and set(c)==set(G))
    require(number(a['clock']) and abs(a['clock']-engine.sim.simulation_time)<1e-8)
    require(data['mesh_range']==engine.mesh.communication_range)
    require(count(a['sequence']) and count(b['sequence']))
    require(number(b['base_latency']) and b['base_latency']>0 and number(b['loss_factor']) and b['loss_factor']<=1 and count(b['max_retries']))
    for obj, key, original in [(a,'statistics',n.statistics),(b,'statistics',p.statistics),(c,'stats',g.stats)]:
        require(set(obj[key])==set(original) and all(number(v) for v in obj[key].values()))
    for k in ('batch_size','dispatch_budget','rounds','tick_count','processed_messages','dispatched_packets','deferred_rounds','maximum_queue_depth'):
        require(count(c[k]))
    require(c['batch_size']>0 and c['dispatch_budget']>0 and number(c['advertisement_interval']) and c['advertisement_interval']>0)
    for k in ('last_advertisement','last_tick_time'):
        require(c[k] is None or (number(c[k]) and c[k]<=a['clock']))
    ids=set(engine.sim.states); seen=set(); sequences=set()
    def packet_id(v):
        require(isinstance(v,str) and v.startswith('PKT-') and v[4:].isdigit() and 0<int(v[4:])<=b['sequence'])
        return v
    delivered=set(map(packet_id,b['delivered_ids']))
    require(len(delivered)==len(b['delivered_ids']))
    def message(m, transmitted):
        ident=packet_id(m['packet_id']); require(ident not in seen); seen.add(ident)
        require(m['source'] in ids and m['destination'] in ids and isinstance(m['payload'],dict) and isinstance(m['message_type'],str))
        require(count(m['priority']) and m['priority']<=3 and number(m['created_at']) and m['created_at']<=a['clock'])
        require((ident in delivered)==transmitted)
        if transmitted:
            path=m['path']; require(bool(path) and path[0]==m['source'] and path[-1]==m['destination'] and all(d in ids for d in path))
            require(number(m['delivery_latency_s']) and number(m['delivered_at']))
    def seq(s):
        require(count(s) and 0<s<=a['sequence'] and s not in sequences); sequences.add(s)
    outgoing=[]; flight=[]
    for priority,s,m in a.pop('outgoing'):
        seq(s); message(m,False); require(priority==m['priority']); outgoing.append((-priority,s,Packet(**m)))
    for arrival,s,m in a.pop('in_flight'):
        seq(s); message(m,True); require(number(arrival) and arrival>a['clock'] and arrival==m['delivered_at']); flight.append((arrival,s,m))
    for obj in (a,b):
        inbox={}
        for key, messages in obj['inboxes'].items():
            d=int(key); require(d in ids and str(d)==key and isinstance(messages,list))
            for m in messages:
                message(m,True); require(m['destination']==d)
            inbox[d]=messages
        obj['inboxes']=inbox
        require(isinstance(obj['events'],list))
    rng=random.Random(); state=b.pop('random_state'); rng.setstate((state[0],tuple(state[1]),state[2]))
    b['delivered_ids']=delivered
    heapq.heapify(outgoing); heapq.heapify(flight)
    for obj, values in ((n,a),(p,b),(g,c)):
        for k,v in values.items(): setattr(obj,k,v)
    n.outgoing=outgoing; n.in_flight=flight; p.random=rng
    engine.mesh.update(engine.sim.states)
