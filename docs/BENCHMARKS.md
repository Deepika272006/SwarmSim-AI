# SwarmSim AI - Benchmark Results

| Metric | Baseline | Unprotected | Recovery Only | Full SwarmSim |
|---|---:|---:|---:|---:|
| Mission status | Completed | Aborted | Completed | Completed |
| Newly mapped cells | 3950 | 412 | 3240 | 3577 |
| Completed tasks | 12 | 0 | 8 | 8 |
| Minimum separation (m) | 5.228 | 6.845 | 5.000 | 6.708 |
| Simulation duration (s) | 49.72 | 13.62 | 59.34 | 122.20 |
| Recovery events | 0 | 0 | 1 | 1 |
| Network healing events | 0 | 0 | 0 | 2 |

## Key Achievements

- 8.68x mapped-cell gain compared with unprotected failure.
- 10.40% greater mapped-cell gain than recovery only.
- 90.56% of baseline mapped-cell gain.
- Recorded network partitions reduced from five to three.

## Hybrid Validation

- Three PX4 SITL drones and seven lightweight agents.
- Twenty completed exploration tasks.
- Two exploration cycles.
- 1856 newly mapped cells.
- Minimum separation of 8.486 meters.
- All ten agents landed and disarmed.

## Limitations

Results represent individual simulation runs.
Simulation durations differ between configurations.
Hybrid failure recovery remains experimental.
Real-world flight performance is not established.
