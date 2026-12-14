# SwarmSim AI - System Architecture

## Architecture Overview

```mermaid
flowchart TD
    U[User] --> W[Web Platform]
    W --> DP[Deployment Planner]
    W --> CC[Command Center]
    DP --> API[FastAPI Backend]
    CC --> API
    API --> MP[Mission Planner]
    MP --> OR[Mission Orchestrator]
    OR --> RA[Role Allocation]
    OR --> EX[Autonomous Exploration]
    OR --> SF[Safety Validation]
    OR --> FR[Failure Recovery]
    OR --> NH[Network Healing]
    EX --> MAP[Collective Mapping]
    OR --> SIM[Lightweight Simulation]
    HY[PX4 Gazebo Hybrid Runtime] --> TEL[Telemetry]
    SIM --> TEL
    TEL --> CC
    TEL --> CAM[Virtual Cameras]
    CAM --> VI[Simulated Visual Intelligence]
    CAM --> MS[Media Storage]
    OR --> DB[Mission Database]
    DB --> AN[History and Analytics]
```

## Core Technologies

- Python and FastAPI
- JavaScript and CesiumJS
- PX4 SITL and Gazebo
- MAVSDK and MAVLink
- SQLite persistent storage
- Autonomous multi-agent algorithms

## Simulation Modes

Lightweight: Ten software-simulated drones.

Hybrid: Three PX4 drones and seven lightweight agents.

## Cloud Storage

Cloud deployments run on an ephemeral filesystem, so
SQLite mission, deployment and media databases plus
locally written media files do not survive restarts.
Cloud mode is enabled by SWARMSIM_CLOUD, RENDER or
SWARMSIM_SUPABASE and requires SUPABASE_URL and
SUPABASE_SECRET_KEY. Mission history is stored in the
Supabase mission_history table, media metadata in the
media table, and media objects in the swarm-media
storage bucket. Media is limited to PNG and WebM files,
50 MB per file and a 1 GB reported storage budget.

## Limitations

Geographical imagery is not live drone footage.
Synthetic visual detections are simulated.
Hybrid PX4 failure recovery is experimental; failure
recovery is validated for the lightweight simulation
only.
