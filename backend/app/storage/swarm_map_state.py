"""JSON map checkpoints for a fresh lightweight mission engine."""
from dataclasses import asdict
from copy import deepcopy
import math
from backend.app.communication.distributed_map import DistributedMap, MapObservation

COUNTERS = ('scan_sequence','completed_scans','total_rays','total_hits')

def count(v):
    if type(v) is not int or v < 0: raise ValueError('Invalid counter')
    return v

def capture(engine):
    c=engine.continuous_mapper
    return {'version':1,'maps':{str(d):{'observations':[asdict(o) for o in m.observations.values()], 'sequence':m.sequence,'duplicates':m.duplicates,'counters':{k:getattr(engine.mappers[d],k) for k in COUNTERS},'processed_scans':[list(x) for x in sorted(engine.mappers[d].fusion.processed_scans)]} for d,m in engine.maps.items()},'continuous':{'last_positions':{str(d):list(p) for d,p in c.last_positions.items()},'last_scan_times':{str(d):t for d,t in c.last_scan_times.items()},'scan_counts':{str(d):n for d,n in c.scan_counts.items()},'stats':dict(c.stats),'events':deepcopy(c.events)},'scan_reports':deepcopy(engine.scan_reports)}

def restore(engine,payload):
    """Validate before changing maps; preserve existing map object references."""
    if payload['version']!=1 or engine.continuous_mapper is None: raise ValueError('Unsupported mapping state')
    ids={str(d) for d in engine.maps}
    if set(payload['maps'])!=ids: raise ValueError('Map identity mismatch')
    staged={}; identities={}
    for d,old in engine.maps.items():
        raw=payload['maps'][str(d)]; m=DistributedMap(d,old.width,old.height)
        for item in raw['observations']:
            o=MapObservation(**item)
            if str(o.source) not in ids or (o.observation_id in identities and identities[o.observation_id]!=o): raise ValueError('Conflicting source identity')
            identities[o.observation_id]=o
            if not m.integrate(o): raise ValueError('Duplicate checkpoint observation')
        if count(raw['sequence'])!=m.sequence: raise ValueError('Sequence mismatch')
        m.duplicates=count(raw['duplicates'])
        counters={k:count(raw['counters'][k]) for k in COUNTERS}
        scans=set()
        for owner,sid in raw['processed_scans']:
            if type(owner) is not int or owner!=d or not isinstance(sid,str) or not sid or (owner,sid) in scans: raise ValueError('Invalid scan identity')
            if sid.startswith('AUTO-') and (not sid[5:].isdigit() or not 1<=int(sid[5:])<=counters['scan_sequence']): raise ValueError('Invalid automatic scan sequence')
            scans.add((owner,sid))
        if len(scans)!=counters['completed_scans'] or counters['total_hits']>counters['total_rays']: raise ValueError('Scan counter mismatch')
        staged[d]=(m,counters,scans)
    for o in identities.values():
        if o.sequence>staged[o.source][0].sequence: raise ValueError('Source sequence rollback')
    c=engine.continuous_mapper; raw=payload['continuous']
    if set(raw['scan_counts'])!=ids or set(raw['last_positions'])!=set(raw['last_scan_times']) or not set(raw['last_positions'])<=ids or set(raw['stats'])!=set(c.stats): raise ValueError('Invalid continuous mapping keys')
    positions={}; times={}
    for k,p in raw['last_positions'].items():
        t=raw['last_scan_times'][k]
        if len(p)!=2 or not all(type(v) in (int,float) and math.isfinite(v) for v in [*p,t]) or not 0<=t<=engine.sim.simulation_time: raise ValueError('Invalid scan position or time')
        positions[int(k)]=tuple(p); times[int(k)]=t
    counts={int(k):count(v) for k,v in raw['scan_counts'].items()}; stats={k:count(v) for k,v in raw['stats'].items()}
    if sum(counts.values())!=stats['integrated'] or any(n>staged[d][1]['completed_scans'] for d,n in counts.items()): raise ValueError('Continuous scan count mismatch')
    events=deepcopy(raw['events']); reports=deepcopy(payload['scan_reports'])
    if not isinstance(events,list) or not isinstance(reports,list): raise ValueError('Invalid scan history')
    for d,(m,counters,scans) in staged.items():
        old=engine.maps[d]; old.observations=m.observations; old.cell_evidence=m.cell_evidence; old.sequence=m.sequence; old.duplicates=m.duplicates
        mapper=engine.mappers[d]
        for k,v in counters.items(): setattr(mapper,k,v)
        mapper.fusion.processed_scans=scans
    c.last_positions=positions; c.last_scan_times=times; c.scan_counts=counts; c.stats=stats; c.events=events; engine.scan_reports=reports
