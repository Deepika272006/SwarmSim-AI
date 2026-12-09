#!/bin/bash

set -euo pipefail

PX4_DIR="$HOME/PX4-Autopilot"
PROJECT_DIR="$HOME/SwarmSim-AI"
PX4_BIN="$PX4_DIR/build/px4_sitl_default/bin/px4"
LOG_DIR="$PROJECT_DIR/logs"
CONFIG="$PROJECT_DIR/simulation/configs/optimized_spawn.json"

mkdir -p "$LOG_DIR"

if pgrep -x px4 > /dev/null; then
    echo "PX4 instances are already running."
    exit 1
fi

if [ ! -x "$PX4_BIN" ]; then
    echo "PX4 executable not found."
    exit 1
fi

if [ ! -f "$CONFIG" ]; then
    echo "Optimized configuration not found."
    exit 1
fi

POSE_DATA=$(python3 - "$CONFIG" <<'PY'
import json
import sys
import math

with open(sys.argv[1]) as f:
    config = json.load(f)

positions = sorted(
    config["positions"],
    key=lambda p: p["instance"]
)

assert config["status"] == "SPAWN_GEOMETRY_VERIFIED"
assert len(positions) == 10
assert [p["instance"] for p in positions] == list(range(10))

for p in positions:
    assert p["drone_id"] == p["instance"] + 1
    assert -20 <= p["north"] <= 100
    assert 0 <= p["east"] <= 150
    assert p["gazebo_x"] == p["east"]
    assert p["gazebo_y"] == p["north"]
    assert p["gazebo_z"] == 0

for i, a in enumerate(positions):
    for b in positions[i+1:]:
        assert math.hypot(
            a["north"] - b["north"],
            a["east"] - b["east"]
        ) >= 9 - 1e-9

for p in positions:
    print(f'{p["east"]},{p["north"]},0')
PY
)

mapfile -t POSITIONS <<< "$POSE_DATA"

if [ "${#POSITIONS[@]}" -ne 10 ]; then
    echo "Invalid spawn configuration."
    exit 1
fi

cd "$PX4_DIR"

echo "=========================================="
echo "SWARMSIM AI - OPTIMIZED SWARM STARTUP"
echo "=========================================="

echo "Starting Drone 01 at ${POSITIONS[0]}"

HEADLESS=1 \
PX4_SYS_AUTOSTART=4001 \
PX4_SIM_MODEL=gz_x500 \
PX4_GZ_MODEL_POSE="${POSITIONS[0]}" \
"$PX4_BIN" -d -i 0 \
> "$LOG_DIR/drone_01.log" 2>&1 &

echo $! > "$LOG_DIR/drone_01.pid"

echo "Waiting for Gazebo world..."

sleep 15

for i in $(seq 1 9); do

    ID=$(printf "%02d" $((i+1)))

    echo "Starting Drone $ID at ${POSITIONS[$i]}"

    PX4_GZ_STANDALONE=1 \
    PX4_SYS_AUTOSTART=4001 \
    PX4_SIM_MODEL=gz_x500 \
    PX4_GZ_MODEL_POSE="${POSITIONS[$i]}" \
    "$PX4_BIN" -d -i "$i" \
    > "$LOG_DIR/drone_$ID.log" 2>&1 &

    echo $! > "$LOG_DIR/drone_$ID.pid"

    sleep 3

done

echo "=========================================="
echo "ALL TEN DRONE PROCESSES LAUNCHED"
echo "Live telemetry verification required."
echo "=========================================="
