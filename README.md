# SwarmSim AI

### Intelligence Beyond Flight

**A resilient, self-healing autonomous multi-drone simulation platform.**

Developed for GenHacks 2026.

[![Public Demo](https://img.shields.io/badge/Public_Demo-Deployxa-success)](https://swarmsim-ai.deployxa.online/home)
[![Private Application](https://img.shields.io/badge/Private_App-Render-blue)](https://swarmsim-ai.onrender.com/home)
[![Demo Video](https://img.shields.io/badge/Full_Walkthrough-YouTube-red)](https://youtu.be/eO1-6ycyYDg)
![Python](https://img.shields.io/badge/Python-3.12-blue)
![Drones](https://img.shields.io/badge/Swarm-10_Drones-green)
![Platform](https://img.shields.io/badge/Platform-Research_Prototype-orange)

**[Launch the public live demo on Deployxa (no login)](https://swarmsim-ai.deployxa.online/home)** · **[Watch the 6-minute walkthrough](https://youtu.be/eO1-6ycyYDg)** · [Original authenticated Render application](https://swarmsim-ai.onrender.com)

### GenHacks judges: at a glance

- Up to **10 simulated drones** cooperating in a lightweight simulation.
- **26/26 regression scripts** recorded successful execution on 23 December 2026 ([validation details](docs/FINAL_VALIDATION.md)).
- **8.68× newly mapped cells** compared with the unprotected failure scenario in one controlled benchmark ([raw comparison](results/benchmarks/comparison.csv)).
- **Deployxa** hosts the public interactive demo; **AgentBoxd** provides verified post-mission reporting and an operator-review draft.

Start with the YouTube demonstration, then use the public deployment to try a short lightweight mission. These are software simulation results, not physical flight or statistical performance guarantees.

### Start here

- [Overview](#overview) · [Live deployments](#live-deployments) · [Demo video](#demo-video)
- [System architecture](#system-architecture) · [Platform capabilities](#platform-capabilities)
- [Research benchmark](#research-benchmark) · [Sponsor integrations](#verified-sponsor-integrations)
- [Validation](#validation) · [Getting started](#getting-started)
- [Example mission](#example-mission) · [Current limitations](#current-limitations)



## Overview

SwarmSim AI is an autonomous multi-agent robotics research
platform designed to investigate how drone swarms can
continue operating despite individual drone failures,
communication disruptions and environmental uncertainty.

Rather than focusing only on drone flight, SwarmSim AI
focuses on collective intelligence, mission continuity,
adaptive coordination and autonomous recovery.

The platform combines ten simulated drones, virtual sensors,
cooperative mapping, autonomous mission planning,
geographical visualization and persistent mission analytics.

## Demo Video

[Watch the SwarmSim AI extended technical walkthrough (6 minutes)](https://youtu.be/eO1-6ycyYDg).

This extended walkthrough is supplementary; the official GenHacks demo must be no longer than 3 minutes.

The recorded demonstration complements the interactive Deployxa public website below.

[Additional Google Drive demo materials](https://drive.google.com/drive/folders/1XKKKwPUAD1iz5t5emCWIZhttSyXBt3HM?usp=drive_link).

## Live Deployments

### Public Demo — Deployxa

**Website:** https://swarmsim-ai.deployxa.online/home

An interactive public version of SwarmSim AI for hackathon judges and visitors. No login is required.

### Original Application — Render

**Website:** https://swarmsim-ai.onrender.com (authenticated; [home page](https://swarmsim-ai.onrender.com/home))

The authenticated version for private research, testing and continued development.

Both deployments use the actual SwarmSim AI simulation engine, not prerecorded or static mock data.

### Deployment Comparison

| Feature | Deployxa Public Demo | Render Original |
|---|---|---|
| Login | Not required | Required |
| Simulation engine | Actual | Actual |
| 10-drone simulation | Supported | Supported |
| Geographical planning | Supported | Supported |
| Cesium 3D visualization | Supported | Supported |
| Virtual LiDAR | Supported | Supported |
| Distributed mapping | Supported | Supported |
| Failure injection | Supported | Supported |
| Autonomous recovery | Supported | Supported |
| Network healing | Supported | Supported |
| Checkpoints | Supported | Supported |
| Mission reports | Supported | Supported |
| AgentBoxd reporting | Verified | Verified |
| Maximum cycles | 5 | Up to 100 |
| Missions per public session | 3 | No public quota |
| Storage | Isolated local storage | Supabase configured |
| Hybrid simulation | Not available in the public lightweight demo | Runtime dependent |

The public demo executes real computational simulations using virtual drones and simulated sensors. It does not control physical aircraft.

Public mission data may be lost after redeployment. Cloud resource limits may slow execution. Only one active mission per server is supported.

## Problem Statement

Conventional drone operations can become unreliable when:

- Individual drones fail during a mission.
- Communication networks become fragmented.
- Environmental obstacles interrupt planned routes.
- Multiple drones compete for the same exploration tasks.
- A system interruption causes mission progress to be lost.

SwarmSim AI addresses these challenges through coordinated
exploration, continuous safety monitoring, dynamic task
redistribution, network healing and mission checkpointing.

## Six Core Innovations

| Innovation | Description |
|---|---|
| Dynamic role allocation | Assign and redistribute responsibilities among operational drones. |
| Collective environmental mapping | Combine distributed virtual sensor observations into shared occupancy maps. |
| Self-healing mission recovery | Detect failures, isolate failed agents and redistribute unfinished tasks. |
| Uncertainty-driven exploration | Prioritize unexplored regions and improve environmental knowledge. |
| Adaptive network healing | Reposition relay agents to improve fragmented communication networks. |
| Explainable mission planning | Translate natural-language commands into structured mission parameters using rule-based interpretation. |

## System Architecture

```mermaid
flowchart TD
    A[Natural Language Mission Commander] --> B[Mission Planner]
    G[Geographical Deployment Planner] --> B
    B --> C[Autonomous Swarm Orchestrator]
    C --> D[Task Allocation and Route Planning]
    D --> E[Ten Simulated Drones]
    E --> F[Virtual Sensors and Telemetry]
    F --> H[Collective Occupancy Mapping]
    F --> I[Runtime Safety Monitor]
    F --> J[Failure Detection]
    J --> K[Self-Healing Recovery]
    K --> D
    K --> L[Communication Network Healing]
    L --> C
    H --> C
    I --> C
    C --> M[SQLite Mission Checkpoints]
    F --> N[Live Mission Dashboard]
    H --> N
    M --> O[Mission History and Analytics]
    N --> P[Geographical Drone Cameras]
```

## Platform Capabilities

### Autonomous Swarm Intelligence

- Ten-drone autonomous lightweight simulation.
- Rule-based natural-language mission configuration (not a generative LLM).
- Dynamic task allocation and redistribution.
- Cooperative exploration and waypoint execution.
- Continuous trajectory planning.
- Autonomous mission progression.
- Simulated battery and flight telemetry.

### Self-Healing and Resilience

- Simulated drone failure injection.
- Failed-agent detection and isolation.
- Interrupted movement cancellation.
- Unfinished task recovery.
- Route replanning following recovery safety checks and configured approval.
- Communication partition analysis.
- Adaptive relay repositioning subject to safety and configured approval.
- Mission checkpoint restoration.

### Safety and Coordination

- Continuous collision prediction.
- Monitoring of all 45 drone pairs in a ten-drone swarm.
- Minimum separation enforcement.
- Obstacle-aware trajectory validation.
- Emergency hold mechanisms.
- Low-battery safety mechanisms.
- Controlled landing of operational drones.

### Environmental Intelligence

- Virtual LiDAR sensing.
- Distributed occupancy-grid mapping.
- Cooperative map synchronization.
- Unexplored-region identification.
- Location-dependent procedural environments.
- Shared obstacle information.
- Cached geographical obstacle support with synthetic fallback.

### Geographical Visualization

- Interactive geographical deployment planner.
- CesiumJS-based 3D mission visualization.
- Real-time simulated drone tracking.
- Individual drone selection.
- Geographical FPV and survey camera perspectives.
- Image capture and video recording.
- Mission media gallery.

Geographical camera imagery is a visualization of
simulated drone positions, not live drone footage.

### Mission Management

- Live mission command center.
- Mission history.
- SQLite-based checkpoint storage.
- Mission progress restoration.
- Comparative research analytics.
- Benchmark visualization.
- Mission archive and media management.

## Simulation Modes

| Mode | Configuration | Purpose |
|---|---|---|
| Lightweight | Ten software-simulated drones | Primary autonomous intelligence and resilience demonstration |
| Hybrid | Three PX4 SITL drones and seven lightweight agents | Experimental integration with virtual flight hardware |
| Demo | Illustrative telemetry | Dashboard demonstration without a live hybrid simulation |

The hosted prototype primarily demonstrates the lightweight
simulation mode.

PX4 and Gazebo must be configured separately for local
hybrid simulation.

## Technology Stack

| Layer | Technology |
|---|---|
| Programming | Python, JavaScript |
| Backend | FastAPI, Uvicorn |
| Frontend | HTML, CSS, JavaScript |
| Geographical visualization | CesiumJS |
| Deployment mapping | Leaflet |
| Virtual flight hardware | PX4 SITL, Gazebo |
| Drone communication | MAVSDK, MAVLink |
| Numerical computing | NumPy, SciPy |
| Network algorithms | NetworkX |
| Persistent storage | SQLite; Supabase configured for authenticated cloud deployment |
| Weather information | Open-Meteo |
| Development environment | Windows 11, WSL2, Ubuntu 24.04 |
| Version control | Git, GitHub |
| Cloud deployment | Deployxa, Render, Docker |

## Research Benchmark

Four controlled lightweight simulation configurations
were evaluated to investigate the impact of mission
recovery and communication healing.

| Metric | A: Baseline | B: Unprotected | C: Recovery Only | D: Full SwarmSim |
|---|---:|---:|---:|---:|
| Injected failure | No | Yes | Yes | Yes |
| Mission recovery | No | No | Yes | Yes |
| Network healing | No | No | No | Yes |
| Mission status | Completed | Aborted | Completed | Completed |
| Completed tasks | 12 | 0 | 8 | 8 |
| Newly mapped cells | 3950 | 412 | 3240 | 3577 |
| Final map coverage | 17.74% | 8.90% | 15.97% | 16.81% |
| Minimum separation | 5.23 m | 6.85 m | 5.00 m | 6.71 m |
| Verified recoveries | 0 | 0 | 1 | 1 |
| Successful network healing attempts | 0 | 0 | 0 | 2 |
| Healthy-drone landing verified | Yes | No | Yes | Yes |
| Full-swarm landing verified | Yes | No | No | No |

### Key Findings

In the recorded benchmark runs, the full configuration:

- Achieved approximately 8.68 times the mapped-cell gain
  of the unprotected failure configuration.
- Achieved approximately 10.4% more newly mapped cells
  than the recovery-only configuration.
- Retained 90.56% of the no-failure
  baseline's mapped-cell gain.
- Completed the configured mission despite an injected
  drone failure.
- Isolated the failed drone from further task
  assignment and redistributed its remaining tasks
  to healthy drones.
- Recorded two successful network healing attempts.
- Verified safe landing of the healthy drones.
  The isolated failed drone did not land, so
  full-swarm landing was not achieved.

These are results from specific controlled simulation runs,
not statistically established performance guarantees.

Mission completion indicates reaching the configured
termination condition, not complete geographical coverage.

Full SwarmSim also required additional simulation time
compared with the baseline and recovery-only configurations.

Raw benchmark evidence:

- [Benchmark comparison CSV](results/benchmarks/comparison.csv)
- [Benchmark comparison JSON](results/benchmarks/comparison.json)
- [Research methodology](docs/BENCHMARKS.md)

## Verified Sponsor Integrations

### Deployxa

Hosts the public interactive SwarmSim AI application using Docker, Python 3.12 and FastAPI.

### AgentBoxd

Provides verified native communication between mission, health, mapping and reporting inboxes. This optional deterministic Python sidecar is a post-mission reporting workflow, not an LLM reasoning system or real-time flight-control channel.

The local reporting sidecar retrieves completed missions over HTTPS, publishes three native events, verifies their receipts and creates an operator-review draft.

No email is automatically sent.

### Verified Deployxa Mission

Mission ID: SWARM-3293123e27

| Metric | Result |
|---|---|
| Mission status | COMPLETED |
| Fleet size | 10 |
| Injected failures | 1 |
| Verified recoveries | 1 |
| Completed cycles | 2 of 3 |
| Observed cells | 4944 |
| Relative observed-cell increase | 55.28% |
| Final coverage | 12.36% |
| Runtime safety checks | 207/207 approved |
| Minimum separation | 7.71 m |
| Network healing attempts | 2 |
| Successful reconnections | 0 |
| Checkpoint revision | 5 |
| Entire fleet landing | Not verified |
| Healthy drone landing | Verified |
| AgentBoxd native events | 3 verified |
| Operator-review draft | Created |

Network healing attempts were unsuccessful because no safe feasible relay path was identified.

Checkpoint activity was recorded, but restoration was not independently verified in this mission.

The dashboard telemetry indicator may show an incorrect warning despite available API telemetry.

See [AgentBoxd Integration](docs/AGENTBOXD.md).

### Earlier AgentBoxd validation

On 23 December 2026, six mocked unit tests passed. Two live reporting runs against one completed lightweight mapping mission each verified three native events and created a draft. The operator manually approved the two drafts. The recorded mission had 58.48% coverage and 23,391 observed cells. This is a specific demonstration, not a general performance guarantee.

A separate authenticated Render-hosted run verified three native events and created one operator-review draft without automatically sending email. The recorded mission had 14.39% coverage and 5,756 observed cells.

[Agentboxd setup, usage and validation details](docs/AGENTBOXD.md)

## Validation

Final regression run (23 December 2026): **26/26 scripts exited successfully**, with zero execution failures, timeouts or errors. Six mocked AgentBoxd unit tests also passed. A* generated ten candidate routes; clearance diagnostics accepted four and flagged six as unsafe. The reviewed safe planners exclude candidates that fail clearance. These results do not establish physical flight safety or universal runtime correctness.

[Full validation report and required archived test artifacts](docs/FINAL_VALIDATION.md). A fresh clone does not include all artifacts required by the full regression suite.

Recorded development validation covers:

- Autonomous exploration.
- Virtual LiDAR and distributed mapping.
- Continuous trajectory validation.
- Multi-drone collision monitoring.
- Runtime safety and fault scenarios.
- Failure recovery and task redistribution.
- Communication relay adaptation.
- Mission checkpoint serialization and restoration.
- Geographical environment integration using cached fixtures.
- Media capture and persistence.
- Experimental hybrid autonomous exploration.

The cloud deployment has successfully completed its build,
application startup and service health checks.

Validation remains simulation-based. Not every feature
has been independently validated under every deployment
condition.

## Getting Started

### Prerequisites

- Python 3.12
- Git
- Ubuntu or WSL2 recommended
- Modern web browser

### Installation

```bash
git clone https://github.com/Deepika272006/SwarmSim-AI.git
cd SwarmSim-AI

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
```

For the full development dependency snapshot:

```bash
pip install -r requirements-lock.txt
```

### Environment Configuration

```bash
cp .env.example .env
```

Configure the required environment variables and optional
restricted Cesium ion browser token. Optional cloud
deployment placeholders, including the Supabase and
cloud authentication variables, are listed in
.env.example.

Never commit private credentials.

### Start the Application

```bash
chmod +x start.sh
./start.sh
```

Open the local application:

http://127.0.0.1:8000/home

Interactive API documentation, where enabled:

http://127.0.0.1:8000/docs

## Example Mission

1. Open the geographical deployment planner.
2. Select a geographical reference location.
3. Configure the mission area and ten drones.
4. Confirm deployment.
5. Open the Mission Command Center.
6. Enter a natural-language exploration command.
7. Review and approve the generated mission plan.
8. Launch the swarm.
9. Inject a simulated drone failure.
10. Observe recovery and communication adaptation.
11. Review mission analytics and geographical camera views.

Example mission command:

> Explore the area using 10 drones at altitude 10 meters
> with separation 5 meters for 3 cycles.

## Project Structure

```text
SwarmSim-AI/
├── backend/               Backend services and algorithms
├── frontend/              Website and visualization
├── simulation/            Simulation components
├── benchmarks/            Benchmark implementations
├── tests/                 Validation and regression tests
├── integrations/          Optional AgentBoxd reporting sidecars
├── docs/                  Technical documentation
├── results/benchmarks/    Selected research evidence
├── requirements.txt       Application dependencies
├── requirements-lock.txt  Development dependency snapshot
├── start.sh               Local application launcher
└── README.md              Project documentation
```

Runtime databases, logs and captured media are generated
during execution and excluded from version control.

Selected benchmark evidence is intentionally retained.

## Potential Applications

- Disaster response planning.
- Search and rescue coordination.
- Agricultural monitoring.
- Infrastructure inspection.
- Environmental exploration.
- Multi-agent robotics research.
- Autonomous swarm resilience studies.

These are potential simulation and research applications,
not claims of operational field deployment.

## Current Limitations

- The prototype supports one active mission per server.
- Natural-language interpretation is rule-based rather
  than unrestricted generative AI planning.
- Geographical camera imagery is not live drone footage.
- Live geographical obstacle retrieval is not fully
  validated; cached data and synthetic fallback are supported.
- Geographical boundaries are not certified flight geofences.
- Virtual sensors do not represent calibrated physical sensors.
- A failed drone may remain represented as a stationary obstacle.
- Hybrid PX4 failure recovery is experimental. Recorded
  failure-recovery validation covers the lightweight
  simulation; failure recovery across the PX4 SITL
  portion of a hybrid swarm is not validated.
- Public Deployxa data is isolated from private Supabase storage. Local databases and media may be lost on restart or redeployment.
- Durable persistence in the authenticated deployment requires Supabase, backed
  by the mission_history table, the media metadata
  table and the swarm-media storage bucket, configured
  through the environment variables listed in
  .env.example.
- Captured media is limited to PNG images and WebM
  videos, with a 50 MB maximum per file and a 1 GB
  reported storage budget.
- No physical drone flight validation has been performed.

SwarmSim AI is a research simulation prototype and is not
intended for safety-critical operational flight control.

## Future Research Roadmap

### Phase 1: Mission Scheduling

- Mission queue management.
- Scheduled mission execution.
- Mission priority management.
- Automatic progression between queued missions.

### Phase 2: Parallel Multi-Mission Architecture

- Independent simultaneous missions.
- Isolated mission state and resources.
- Multi-user execution.
- Distributed simulation workers.
- Scalable mission orchestration.

### Phase 3: Advanced Swarm Intelligence

- Reinforcement-learning-based coordination.
- Advanced uncertainty-aware exploration.
- Energy-aware task allocation.
- Predictive failure detection.
- Larger swarm scalability experiments.

### Phase 4: Simulation-to-Reality Research

- Expanded PX4 and Gazebo integration.
- Hardware-in-the-loop validation.
- Physical sensor integration.
- Controlled real-world flight experiments.
- Comparative simulation-to-reality evaluation.

These roadmap items are proposed future developments,
not currently implemented capabilities.

## Security

- Private credentials and environment files are excluded from Git.
- Runtime mission databases and captured media are not committed.
- Cesium browser tokens must use restricted permissions.
- Render retains authentication. Deployxa permits public reads and session-scoped, quota-limited mission operations; it is a controlled demonstration, not a production multi-tenant service.
- Mission-control endpoints should not be exposed without
  appropriate access controls.

## Team

Team SwarmSim AI

Developed for GenHacks 2026.

## License

Pending team approval of an open-source license.

---

**SwarmSim AI — Intelligence Beyond Flight**

Building autonomous swarms that do not simply fly together,
but adapt, recover and continue together.
