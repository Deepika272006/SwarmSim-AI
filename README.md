# SwarmSim AI

### Intelligence Beyond Flight

A resilient autonomous multi-drone simulation
platform for intelligent exploration, collective
mapping, failure recovery and adaptive swarm
communication.

Developed for GenHacks 2026.

## Overview

SwarmSim AI simulates a fleet of ten autonomous
drones operating collaboratively in a shared
environment.

Unlike conventional drone simulations focused
primarily on flight, SwarmSim AI investigates
how a swarm can continue its mission when
individual drones fail or communication
networks become fragmented.

The platform combines virtual hardware,
multi-agent coordination, geographical
visualization, mission planning and persistent
mission analytics.

## Six Core Innovations

1. Dynamic role allocation
2. Collective environmental mapping
3. Self-healing mission recovery
4. Uncertainty-driven exploration
5. Adaptive communication network healing
6. Explainable natural-language mission planning

## Platform Features

- Ten-drone autonomous lightweight simulation
- PX4 and Gazebo hybrid simulation
- Virtual sensor and occupancy-grid mapping
- Geographical deployment planner
- Interactive 3D mission command center
- Drone selection and camera tracking
- Synthetic RGB and thermal visualization
- Geographical camera visualization
- Simulated visual intelligence
- Image capture and video recording
- Permanent media gallery
- Mission history and checkpoint storage
- Failure injection and task recovery
- Network partition analysis
- Mission analytics and benchmark comparisons

## Technology Stack

| Layer | Technology |
|---|---|
| Backend | Python, FastAPI, Uvicorn |
| Frontend | HTML, CSS, JavaScript |
| 3D visualization | CesiumJS |
| Deployment mapping | Leaflet |
| Virtual hardware | PX4 SITL, Gazebo |
| Drone communication | MAVSDK, MAVLink |
| Numerical computing | NumPy, SciPy |
| Network algorithms | NetworkX |
| Persistent storage | SQLite |
| Weather information | Open-Meteo |

## Simulation Modes

### Lightweight

Ten software-simulated drones with autonomous
exploration, mapping, safety checks, failure
recovery and network healing.

This is the primary mode for demonstrating
swarm intelligence.

### Hybrid

Three PX4 SITL drones and seven lightweight
agents.

Autonomous exploration and coordinated flight
have been demonstrated in this configuration.

Hybrid resilience remains experimental.

### Demo

Illustrative telemetry for demonstrating
selected dashboard capabilities without
requiring a live hybrid simulation.

## Getting Started

The primary development environment is Ubuntu
24.04 under WSL2 with Python 3.12.

Create a Python virtual environment:

    python3 -m venv .venv
    source .venv/bin/activate

Install project dependencies:

    pip install -r requirements.txt

For the full development environment snapshot:

    pip install -r requirements-lock.txt

Configure optional Cesium visualization:

    cp .env.example .env

Add a restricted Cesium ion browser token
to the local .env file.

The token is optional for basic satellite
visualization.

Start the platform:

    chmod +x start.sh
    ./start.sh

Open:

    http://127.0.0.1:8000/home

Interactive API documentation:

    http://127.0.0.1:8000/docs

PX4 and Gazebo must be configured separately
for live hybrid simulation.

## Example Mission

1. Open the deployment planner.
2. Select a geographical reference location.
3. Configure a mission area and ten drones.
4. Confirm the deployment.
5. Open the Command Center.
6. Enter a natural-language exploration command.
7. Review and approve the generated mission plan.
8. Launch the swarm.
9. Inject a simulated drone failure.
10. Observe recovery and network adaptation.
11. Review mission analytics and camera captures.

Example command:

    Explore the area using 10 drones at
    altitude 10 meters with separation
    5 meters for 3 cycles.

## Research Benchmark

Four controlled lightweight simulation
configurations were evaluated:

- A: Baseline without injected failure
- B: Failure without recovery protection
- C: Failure with mission recovery
- D: Full SwarmSim AI with recovery and
  communication healing

The full configuration achieved 3577 newly
mapped cells, compared with 412 cells in
the unprotected failure configuration.

This represents approximately 8.68 times
the mapped-cell gain in these recorded runs.

See docs/BENCHMARKS.md for interpretation
and experimental limitations.

## Validation

Development-environment validation includes:

- 23 application and integration checks
- 26 offline regression scripts exiting
  successfully
- 12 permanent media file checks
- 4 server restart persistence checks
- Hybrid autonomous exploration validation

These results describe recorded development
tests and are not a guarantee of performance
on every system.

## Project Structure

    backend/       Backend services and algorithms
    frontend/      Website and visualization
    simulation/    Simulation components
    benchmarks/    Benchmark implementations
    experiments/   Experimental implementations
    tests/         Development and regression tests
    docs/          Technical documentation

Runtime directories are generated locally
and excluded from version control.

## Applications

Potential research and simulation applications:

- Disaster response planning
- Search and rescue coordination
- Agricultural monitoring
- Infrastructure inspection
- Environmental exploration
- Multi-agent robotics research

## Limitations

SwarmSim AI is a simulation research prototype.

Geographical imagery is not live drone footage.
Synthetic thermal and visual detections do not
represent validated real-world object detection.

The natural-language planner uses explainable
rule-based interpretation.

Geographical mission boundaries are visualization
references rather than certified flight geofences.

The lightweight failure model can leave a failed
drone represented as a stationary obstacle.

Hybrid failure recovery is not fully validated.

The application is intended for local research
and demonstration, not operational flight control
or unrestricted public deployment.

## Security

Private tokens, mission databases, runtime logs,
captured media and personal deployment records
are excluded from Git.

Cesium browser tokens are visible to the browser
and must use restricted permissions.

Do not expose the local mission-control API
directly to the public internet.

## Team

Team SwarmSim AI

GenHacks 2026

## License

Pending team approval of an open-source license.
