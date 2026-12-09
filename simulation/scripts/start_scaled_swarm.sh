#!/bin/bash

set -euo pipefail

COUNT="${1:-1}"

if ! [[ "$COUNT" =~ ^([1-9]|10)$ ]]; then
    echo "Usage: $0 [1-10]"
    exit 1
fi

PX4_DIR="$HOME/PX4-Autopilot"
PROJECT="$HOME/SwarmSim-AI"
BIN="$PX4_DIR/build/px4_sitl_default/bin/px4"
CONFIG="$PROJECT/simulation/configs/optimized_spawn.json"
LOG="$PROJECT/logs"

mkdir -p "$LOG"

if pgrep -x px4 >/dev/null; then
    echo "ERROR: PX4 already running"
    exit 1
fi

if pgrep -f '^gz sim ' >/dev/null; then
    echo "ERROR: Gazebo already running"
    exit 1
fi

test -x "$BIN"
test -f "$CONFIG"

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

mapfile -t POSES <<< "$POSE_DATA"

cd "$PX4_DIR"

echo "STARTING $COUNT PX4 DRONE(S)"

for ((i=0; i<COUNT; i++)); do

    ID=$(printf "%02d" "$((i+1))")

    echo "Starting D$ID at ${POSES[$i]}"

    if [ "$i" -eq 0 ]; then

        HEADLESS=1 \
        PX4_SYS_AUTOSTART=4001 \
        PX4_SIM_MODEL=gz_x500 \
        PX4_GZ_MODEL_POSE="${POSES[$i]}" \
        "$BIN" -d -i "$i" \
        > "$LOG/drone_$ID.log" 2>&1 &

    else

        HEADLESS=1 \
        PX4_GZ_STANDALONE=1 \
        PX4_SYS_AUTOSTART=4001 \
        PX4_SIM_MODEL=gz_x500 \
        PX4_GZ_MODEL_POSE="${POSES[$i]}" \
        "$BIN" -d -i "$i" \
        > "$LOG/drone_$ID.log" 2>&1 &

    fi

    PID=$!

    echo "$PID" > "$LOG/drone_$ID.pid"

    if [ "$i" -eq 0 ]; then
        sleep 20
    else
        sleep 10
    fi

    if ! kill -0 "$PID" 2>/dev/null; then
        echo "ERROR: D$ID startup failed"
        tail -20 "$LOG/drone_$ID.log"
        exit 1
    fi

done

echo "PX4 PROCESSES:"
pgrep -a -x px4

echo "EXPECTED DRONES: $COUNT"
echo "ACTUAL DRONES: $(pgrep -xc px4)"

echo "STARTUP COMPLETE"
echo "Telemetry verification required before flight."
