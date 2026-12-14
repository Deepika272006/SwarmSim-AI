import os
from copy import deepcopy
from threading import Thread, RLock

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from typing import Optional
from backend.app.deployment import service as deployments
from backend.app.deployment.service import DeploymentError

# BATCH3A_INTEGRATION

from backend.app.commander.mission_interpreter import (
    MissionInterpreter
)
from backend.app.mission.mission_configuration import (
    MissionConfiguration
)
from backend.app.mission.unified_mission_orchestrator import (
    UnifiedMissionOrchestrator
)

app = FastAPI(
    title="SwarmSim AI",
    description="Resilient Autonomous Swarm Intelligence",
    version="1.0"
)

interpreter = MissionInterpreter()
missions = {}
lock = RLock()
active_mission = None


class CommandRequest(BaseModel):
    command: str
    deployment_id: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9_-]+$"
    )


class ApprovalRequest(BaseModel):
    approved: bool
    approve_recovery: bool = False
    approve_relay: bool = False


@app.get("/")
def home():

    return {
        "system": "SwarmSim AI",
        "status": "ONLINE",
        "mode": "LIGHTWEIGHT_SIMULATION",
        "documentation": "/docs"
    }


def deployment_fields(record):
    return {
        "geospatial": record is not None,
        "deployment": deepcopy(record),
        "deployment_locked": bool(
            record and record["status"] == "LOCKED"
        )
    }


def deployment_error(error):
    return HTTPException(
        error.status,
        {
            "error": error.code,
            "detail": error.detail
        }
    )


def bind_deployment(dep_id, mission_id, plan):

    def update(record):

        if record["status"] != "CONFIRMED":
            raise DeploymentError(
                409, "DEPLOYMENT_NOT_AVAILABLE",
                "Select a confirmed, unused deployment"
            )

        if record["mode"] != "LIGHTWEIGHT":
            raise DeploymentError(
                409, "MODE_MISMATCH",
                "Commander missions require lightweight mode"
            )

        if record["fleet_size"] != 10:
            raise DeploymentError(
                422, "INVALID_FLEET_SIZE",
                "The simulator requires exactly ten drones"
            )

        origin = record["origin"]

        check = deployments.validate_location(
            origin["latitude"],
            origin["longitude"],
            record["mode"]
        )

        if not check["valid"]:
            raise DeploymentError(
                422, "INVALID_LOCATION", check["reason"]
            )

        record["status"] = "BOUND"
        record["mission_id"] = mission_id

        return record

    result = deployments.get_store().mutate(
        dep_id, update
    )

    if result is None:
        raise DeploymentError(
            404, "NOT_FOUND", "Deployment not found"
        )

    return result


def release_deployment(dep_id, mission_id):

    def update(record):

        if (
            record["status"] != "BOUND"
            or record["mission_id"] != mission_id
        ):
            raise DeploymentError(
                409, "NOT_RELEASABLE",
                "Deployment cannot be released"
            )

        record["status"] = "CONFIRMED"
        record["mission_id"] = None

        return record

    return deployments.get_store().mutate(
        dep_id, update
    )


@app.post("/api/plan")
def create_plan(request: CommandRequest):

    if (
        os.environ.get("SWARMSIM_REQUIRE_DEPLOYMENT") == "1"
        and request.deployment_id is None
    ):
        raise HTTPException(
            422, "Confirmed deployment required"
        )

    try:
        plan = interpreter.interpret(request.command)

    except (ValueError, TypeError) as error:
        raise HTTPException(400, str(error))

    mission_id = plan["configuration"]["mission_id"]

    with lock:

        record = None

        if request.deployment_id is not None:
            try:
                record = bind_deployment(
                    request.deployment_id,
                    mission_id,
                    plan
                )
            except DeploymentError as error:
                raise deployment_error(error)

        missions[mission_id] = {
            "plan": deepcopy(plan),
            "status": "AWAITING_APPROVAL",
            "orchestrator": None,
            "report": None,
            "error": None,
            "deployment_id": request.deployment_id,
            "deployment": record
        }

    plan.update(deployment_fields(record))

    return plan


def execute_mission(mission_id, recovery, relay):

    global active_mission

    try:

        with lock:
            entry = missions[mission_id]
            config = MissionConfiguration(
                **entry["plan"]["configuration"]
            )

        import re
        command = entry["plan"]["command"].lower()
        explicit = re.search(r"\b(urban|rural|forest|coastal|mountain|disaster)\b", command)
        profile = explicit.group(1) if explicit else (
            "disaster" if entry["plan"]["mission_type"] == "DISASTER_RESPONSE" else "urban"
        )
        orchestrator = UnifiedMissionOrchestrator(
            config,
            deployment=entry.get("deployment"),
            environment_profile=profile,
            approve_recovery=(
                (lambda report: True) if recovery else None
            ),
            approve_relay=(
                (lambda report: True) if relay else None
            )
        )

        engine = orchestrator.engine
        original_step = engine.step

        def simulation_step(*args, **kwargs):

            with lock:
                pending = entry.get("pending_failure")

                if (
                    pending is not None
                    and not entry.get("cancel_requested", False)
                    and engine.phase == "EXPLORATION"
                    and orchestrator.mission.executor.running
                ):
                    state = engine.sim.states[pending]

                    if not state.failed:
                        state.failed = True
                        state.target_north = state.north
                        state.target_east = state.east
                        state.target_altitude = state.altitude
                        state.velocity_north = 0.0
                        state.velocity_east = 0.0
                        state.velocity_down = 0.0

                        entry["injected_failure"] = pending

                        print(
                            f"DASHBOARD FAILURE INJECTED: D{pending:02d}",
                            flush=True
                        )

                    entry["pending_failure"] = None

            return original_step(*args, **kwargs)

        engine.step = simulation_step

        with lock:
            entry["orchestrator"] = orchestrator

            orchestrator.mission.cancel_requested = bool(
                entry.get("cancel_requested", False)
            )

            entry["status"] = (
                "ABORT_REQUESTED"
                if orchestrator.mission.cancel_requested
                else "RUNNING"
            )

        report = orchestrator.run()

        with lock:
            entry["report"] = report
            entry["status"] = report["mission_status"]

    except Exception as error:

        with lock:
            missions[mission_id]["status"] = "FAILED"
            missions[mission_id]["error"] = str(error)

    finally:

        try:
            persist_terminal_mission(mission_id)
        finally:
            with lock:
                active_mission = None


@app.post("/api/missions/{mission_id}/approve")
def approve_mission(
    mission_id: str,
    request: ApprovalRequest
):

    global active_mission

    with lock:

        if mission_id not in missions:
            raise HTTPException(404, "Mission not found")

        entry = missions[mission_id]

        if entry["status"] != "AWAITING_APPROVAL":
            raise HTTPException(
                409, "Mission already reviewed"
            )

        if not request.approved:

            record = entry.get("deployment")

            if entry.get("deployment_id"):
                try:
                    release_deployment(
                        entry["deployment_id"],
                        mission_id
                    )
                except DeploymentError as error:
                    raise deployment_error(error)

            entry["status"] = "REJECTED"

            persist_terminal_mission(mission_id)

            return {
                "mission_id": mission_id,
                "status": "REJECTED",
                "deployment_released": record is not None,
                **deployment_fields(record)
            }

        if active_mission is not None:
            raise HTTPException(
                409, "Another mission is active"
            )

        dep_id = entry.get("deployment_id")

        if (
            os.environ.get("SWARMSIM_REQUIRE_DEPLOYMENT") == "1"
            and dep_id is None
        ):
            raise HTTPException(
                422, "Confirmed deployment required"
            )

        try:
            bound = deployments.get_store().get_by_mission(
                mission_id
            )

            if dep_id is not None:

                if (
                    bound is None
                    or bound["id"] != dep_id
                    or bound["status"] != "BOUND"
                ):
                    raise DeploymentError(
                        409, "INVALID_BINDING",
                        "Confirmed mission binding required"
                    )

                origin = bound["origin"]

                check = deployments.validate_location(
                    origin["latitude"],
                    origin["longitude"],
                    bound["mode"]
                )

                if not check["valid"]:
                    raise DeploymentError(
                        422, "INVALID_LOCATION",
                        check["reason"]
                    )

                entry["deployment"] = deployments.lock(
                    dep_id, mission_id
                )

            elif bound is not None:
                raise DeploymentError(
                    409, "UNPLANNED_BINDING",
                    "External mission binding is not authorized"
                )

        except DeploymentError as error:
            raise deployment_error(error)

        active_mission = mission_id
        entry["status"] = "STARTING"

        worker = Thread(
            target=execute_mission,
            args=(
                mission_id,
                request.approve_recovery,
                request.approve_relay
            ),
            daemon=True
        )

        try:
            worker.start()
        except Exception as error:
            active_mission = None
            entry["status"] = "FAILED"
            entry["error"] = str(error)

            persist_terminal_mission(mission_id)

            raise HTTPException(
                500, "Mission worker failed to start"
            )

    return {
        "mission_id": mission_id,
        "status": "STARTING",
        **deployment_fields(entry.get("deployment"))
    }



# PERMANENT_MISSION_READ_API

from backend.app.history.store import (
    list_records as _history_list,
    get as _history_get,
    save as _history_save,
    TERMINAL as _history_terminal
)


# DIRECT_TERMINAL_MISSION_ARCHIVE

def persist_terminal_mission(mission_id):
    try:
        record = mission_status(mission_id)

        if record.get("status") not in _history_terminal:
            return False

        _history_save(record)

        print(
            f"MISSION ARCHIVED: {mission_id}",
            flush=True
        )

        return True

    except Exception as error:
        print(
            f"MISSION ARCHIVE FAILED: {mission_id}: {error}",
            flush=True
        )
        return False


@app.get("/api/missions")
def list_missions():
    with lock:
        combined = {}

        for record in _history_list():
            mid = record["mission_id"]
            plan = record.get("plan") or {}

            summary = {
                "mission_id": mid,
                "mission_type": record.get(
                    "mission_type",
                    plan.get("mission_type", "UNKNOWN")
                ),
                "status": record["status"]
            }

            for key in (
                "deployment", "deployment_id",
                "origin", "deployment_origin",
                "deployment_name", "location",
                "boundary", "mode"
            ):
                if key in record:
                    summary[key] = record[key]

            combined[mid] = summary

        for mid, entry in missions.items():
            combined[mid] = {
                "mission_id": mid,
                "mission_type": entry["plan"]["mission_type"],
                "status": entry["status"],
                **deployment_fields(entry.get("deployment"))
            }

        return list(combined.values())


@app.get("/api/missions/{mission_id}")
def mission_status(mission_id: str):

    with lock:

        if mission_id not in missions:
            record = _history_get(mission_id)
            if record is not None:
                return record
            raise HTTPException(404, "Mission not found")

        entry = missions[mission_id]

        return {
            "mission_id": mission_id,
            "status": entry["status"],
            "plan": deepcopy(entry["plan"]),
            "report": deepcopy(entry["report"]),
            "error": entry["error"],
            **deployment_fields(entry.get("deployment")),
            "telemetry": (
                entry["orchestrator"].snapshot()
                if entry["orchestrator"] else None
            )
        }


# LIVE VIRTUAL LIDAR READ API (read-only; no mission state changes)

LIDAR_SCANNING_PHASES = (
    "MAPPING", "EXPLORATION", "RECOVERY"
)

LIDAR_ACTIVE_STATUSES = (
    "STARTING", "RUNNING", "ABORT_REQUESTED"
)


def lidar_payload(entry, mission_id, drone_id):

    orchestrator = entry.get("orchestrator")

    environment_block = {
        "source": "unavailable",
        "geographical_available": False,
        "profile": None,
        "obstacle_count": None
    }

    payload = {
        "mission_id": mission_id,
        "status": entry["status"],
        "phase": None,
        "drone_id": drone_id,
        "drone": None,
        "environment": environment_block,
        "sensor": {
            "status": "MISSION_INACTIVE",
            "readings_available": False,
            "max_range_m": None,
            "angular_resolution_deg": None,
            "ray_count": 0
        },
        "rays": [],
        "obstacle_hits": None,
        "nearest_obstacle_m": None,
        "mapper": None
    }

    if orchestrator is None:
        return payload

    engine = orchestrator.engine

    environment = engine.environment

    payload["phase"] = engine.phase

    payload["environment"] = {
        "source": getattr(
            environment, "source", "synthetic"
        ),
        "geographical_available": bool(
            getattr(
                environment,
                "geographical_available",
                False
            )
        ),
        "profile": getattr(
            environment, "profile", "legacy"
        ),
        "obstacle_count": len(environment.obstacles)
    }

    state = engine.sim.states.get(drone_id)

    mapper = engine.mappers.get(drone_id)

    payload["mapper"] = mapper.metrics()

    payload["sensor"].update({
        "max_range_m": mapper.lidar.max_range,
        "angular_resolution_deg":
            mapper.lidar.angular_resolution
    })

    if state is None:
        payload["sensor"]["status"] = "DRONE_UNKNOWN"
        return payload

    payload["drone"] = {
        "north": state.north,
        "east": state.east,
        "altitude": state.altitude,
        "armed": state.armed,
        "failed": state.failed
    }

    if state.failed:
        payload["sensor"]["status"] = "DRONE_FAILED"
        return payload

    if entry["status"] not in LIDAR_ACTIVE_STATUSES:
        payload["sensor"]["status"] = "MISSION_INACTIVE"
        return payload

    if engine.phase not in LIDAR_SCANNING_PHASES:
        payload["sensor"]["status"] = "PHASE_INACTIVE"
        return payload

    if not state.armed or state.altitude < 5:
        payload["sensor"]["status"] = "DRONE_NOT_AIRBORNE"
        return payload

    measurements = mapper.lidar.scan(
        state.north, state.east
    )

    rays = [
        {
            "angle": m["angle"],
            "distance_m": round(m["distance"], 3),
            "hit": m["hit"],
            "north": round(m["north"], 3),
            "east": round(m["east"], 3)
        }
        for m in measurements
    ]

    hits = [
        r["distance_m"] for r in rays if r["hit"]
    ]

    payload["sensor"].update({
        "status": "ACTIVE",
        "readings_available": True,
        "ray_count": len(rays)
    })

    payload["rays"] = rays
    payload["obstacle_hits"] = len(hits)
    payload["nearest_obstacle_m"] = (
        min(hits) if hits else None
    )

    return payload


@app.get("/api/missions/{mission_id}/lidar")
def mission_lidar(mission_id: str, drone_id: int):

    if not 1 <= drone_id <= 10:
        raise HTTPException(400, "Invalid drone ID")

    with lock:

        if mission_id not in missions:
            raise HTTPException(404, "Mission not found")

        entry = missions[mission_id]

        return lidar_payload(
            entry, mission_id, drone_id
        )


# DISTRIBUTED OCCUPANCY MAPPING READ API (read-only)

def mapping_payload(entry, mission_id):

    orchestrator = entry.get("orchestrator")

    payload = {
        "mission_id": mission_id,
        "status": entry["status"],
        "phase": None,
        "readings_available": False,
        "environment": {
            "source": "unavailable",
            "geographical_available": False,
            "profile": None,
            "obstacle_count": None
        },
        "coverage_percent": None,
        "observed_cell_count": None,
        "totals": None,
        "contributions": [],
        "synchronization": None,
        "mapping_mode": None
    }

    if orchestrator is None:
        return payload

    snapshot = orchestrator.snapshot()

    any_mapper = next(
        iter(orchestrator.engine.mappers.values())
    )

    grid_cells = (
        any_mapper.adapter.geometry.rows *
        any_mapper.adapter.geometry.cols
    )

    environment = snapshot["environment"]

    cells = environment.get("observed_cells", [])

    occupied = sum(
        1 for cell in cells
        if cell[2] == 1
    )
    free = sum(
        1 for cell in cells
        if cell[2] == 0
    )
    uncertain = sum(
        1 for cell in cells
        if cell[2] == 2
    )

    payload.update({
        "phase": snapshot["phase"],
        "readings_available": True,
        "environment": {
            "source": environment.get("source"),
            "geographical_available": environment.get(
                "geographical_available", False
            ),
            "profile": environment.get("profile"),
            "obstacle_count": len(
                environment.get("obstacles", [])
            )
        },
        "coverage_percent":
            environment.get("coverage_percent"),
        "observed_cell_count":
            environment.get("observed_cell_count"),
        "totals": {
            "occupied_cells": occupied,
            "free_cells": free,
            "uncertain_cells": uncertain,
            "merged_cells": len(cells),
            "grid_cells": grid_cells,
            "unclassified_cells": (
                len(cells) - occupied - free - uncertain
            ),
            "evidence_outside_mission_area": max(
                0,
                environment.get(
                    "observed_cell_count", 0
                ) - len(cells)
            )
        },
        "mapping_mode": (
            "CONTINUOUS"
            if orchestrator.engine.continuous_mode
            else "LEGACY"
        )
    })

    isolated = set(snapshot.get("isolated_drones", []))

    contributions = []

    for drone in snapshot["drones"]:

        drone_id = drone["drone_id"]

        state = orchestrator.engine.sim.states[drone_id]

        local_map = orchestrator.engine.maps[
            drone_id
        ].metrics()

        mapper = orchestrator.engine.mappers[
            drone_id
        ].metrics()

        contributions.append({
            "drone_id": drone_id,
            "role": drone.get("role"),
            "failed": bool(state.failed),
            "isolated": drone_id in isolated,
            "observed_cells":
                local_map["observed_cells"],
            "occupied_cells":
                local_map["occupied_cells"],
            "free_cells": local_map["free_cells"],
            "uncertain_cells":
                local_map[
                    "uncertain_observed_cells"
                ],
            "unique_observations":
                local_map["unique_observations"],
            "coverage_percent": round(
                local_map["coverage_percent"], 3
            ),
            "completed_scans":
                mapper["completed_scans"],
            "total_rays": mapper["total_rays"],
            "total_obstacle_hits":
                mapper["total_obstacle_hits"]
        })

    payload["contributions"] = contributions

    payload["synchronization"] = (
        orchestrator.engine.gossip.metrics()
    )

    return payload


@app.get("/api/missions/{mission_id}/mapping")
def mission_mapping(mission_id: str):

    with lock:

        if mission_id not in missions:
            raise HTTPException(404, "Mission not found")

        entry = missions[mission_id]

        return mapping_payload(entry, mission_id)


# LIVE MESH NETWORK AND RECOVERY READ API (read-only)

def network_payload(entry, mission_id):

    orchestrator = entry.get("orchestrator")

    payload = {
        "mission_id": mission_id,
        "status": entry["status"],
        "phase": None,
        "readings_available": False,
        "mesh": None,
        "links": [],
        "communication": None,
        "roles": None,
        "drones": [],
        "isolated_drones": [],
        "recovery": None,
        "healing": None,
        "pending": {
            "recovery_review": False,
            "queued_failure_drone": entry.get(
                "pending_failure"
            )
        },
        "events": []
    }

    if orchestrator is None:
        return payload

    engine = orchestrator.engine

    snapshot = orchestrator.snapshot()

    mesh = engine.mesh.metrics()

    topology = engine.mesh.export_topology()

    roles_metrics = (
        engine.role_controller.metrics()
    )

    recovery_history = deepcopy(
        orchestrator.mission.recovery.history
    )

    healing_history = deepcopy(
        orchestrator.mission.healer.history
    )

    payload.update({
        "phase": snapshot["phase"],
        "readings_available": True,
        "mesh": mesh,
        "links": topology["links"],
        "communication": engine.network.metrics(),
        "roles": {
            "assigned_roles":
                roles_metrics["assigned_roles"],
            "active_distribution":
                roles_metrics["active_distribution"],
            "role_deficits":
                roles_metrics["role_deficits"],
            "role_recoveries":
                roles_metrics["role_recoveries"],
            "role_reintegrations":
                roles_metrics["role_reintegrations"]
        },
        "drones": snapshot["drones"],
        "isolated_drones": snapshot["isolated_drones"],
        "recovery": {
            "history": recovery_history,
            "successful_attempts": sum(
                1 for record in recovery_history
                if record.get("verified")
                and record.get("approved")
            ),
            "unsuccessful_attempts": sum(
                1 for record in recovery_history
                if not (
                    record.get("verified")
                    and record.get("approved")
                )
            )
        },
        "healing": {
            "history": healing_history,
            "successful_attempts": sum(
                1 for record in healing_history
                if len(
                    record.get("partitions_after", [])
                ) < len(
                    record.get("partitions_before", [])
                )
            ),
            "unsuccessful_attempts": sum(
                1 for record in healing_history
                if len(
                    record.get("partitions_after", [])
                ) >= len(
                    record.get("partitions_before", [])
                )
            )
        },
        "pending": {
            "recovery_review":
                snapshot["phase"] == "RECOVERY",
            "queued_failure_drone": entry.get(
                "pending_failure"
            )
        },
        "events": deepcopy(engine.events[-30:])
    })

    return payload


@app.get("/api/missions/{mission_id}/network")
def mission_network(mission_id: str):

    with lock:

        if mission_id not in missions:
            raise HTTPException(404, "Mission not found")

        entry = missions[mission_id]

        return network_payload(entry, mission_id)


from pathlib import Path
from fastapi.responses import FileResponse


@app.get("/dashboard", include_in_schema=False)
def dashboard():

    path = (
        Path(__file__).resolve().parents[3]
        / "frontend"
        / "index.html"
    )

    return FileResponse(
        path,
        media_type="text/html"
    )


@app.post("/api/missions/{mission_id}/fail/{drone_id}")
def inject_failure(mission_id: str, drone_id: int):

    with lock:

        if mission_id not in missions:
            raise HTTPException(404, "Mission not found")

        entry = missions[mission_id]

        if not 1 <= drone_id <= 10:
            raise HTTPException(400, "Invalid drone ID")

        if entry["status"] != "RUNNING":
            raise HTTPException(409, "Mission is not running")

        orchestrator = entry["orchestrator"]

        if orchestrator.engine.phase != "EXPLORATION":
            raise HTTPException(409, "Exploration is not active")

        if entry.get("pending_failure") is not None:
            raise HTTPException(409, "Failure already queued")

        if entry.get("injected_failure") is not None:
            raise HTTPException(
                409, "Demo permits one injected failure per mission"
            )

        if orchestrator.engine.sim.states[drone_id].failed:
            raise HTTPException(409, "Drone already failed")

        entry["pending_failure"] = drone_id

        return {
            "status": "FAILURE_QUEUED",
            "drone_id": drone_id,
            "mode": "SIMULATION_ONLY"
        }


# BATCH3A_FINAL_PROTECTION

def reconcile_pending_deployments():
    released = 0

    for record in deployments.get_store().list(5000):
        if (
            record["status"] == "BOUND"
            and record["mission_id"] not in missions
        ):
            release_deployment(
                record["id"], record["mission_id"]
            )
            released += 1

    return released


@app.on_event("startup")
def recover_pending_deployments():
    with lock:
        count = reconcile_pending_deployments()
        print(
            f"Deployment recovery: {count} pending records released",
            flush=True
        )


# SWARMSIM CONTROLLED CANCELLATION

@app.post("/api/missions/{mission_id}/abort")
def request_mission_abort(mission_id: str):

    with lock:

        if mission_id not in missions:
            raise HTTPException(404, "Mission not found")

        entry = missions[mission_id]

        if entry["status"] == "ABORT_REQUESTED":
            return {
                "mission_id": mission_id,
                "status": "ABORT_REQUESTED"
            }

        if (
            active_mission != mission_id
            or entry["status"] not in (
                "STARTING", "RUNNING"
            )
        ):
            raise HTTPException(
                409, "Mission is not active"
            )

        orchestrator = entry.get("orchestrator")

        if orchestrator is not None:

            if orchestrator.engine.phase in (
                "LANDING", "COMPLETED", "ABORTED"
            ):
                raise HTTPException(
                    409, "Mission is already terminating"
                )

            orchestrator.mission.cancel_requested = True

        entry["cancel_requested"] = True
        entry["pending_failure"] = None
        entry["status"] = "ABORT_REQUESTED"

        return {
            "mission_id": mission_id,
            "status": "ABORT_REQUESTED",
            "message": (
                "Cancellation requested. "
                "Waiting for a safe cycle boundary."
            )
        }
