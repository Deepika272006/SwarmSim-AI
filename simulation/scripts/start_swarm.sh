#!/bin/bash

set -e

PX4_DIR="$HOME/PX4-Autopilot"
PROJECT_DIR="$HOME/SwarmSim-AI"
PX4_BIN="$PX4_DIR/build/px4_sitl_default/bin/px4"
LOG_DIR="$PROJECT_DIR/logs"

mkdir -p "$LOG_DIR"

if pgrep -x px4 > /dev/null; then
    echo "PX4 instances are already running."
    echo "Stop the existing simulation before launching."
    exit 1
fi

if [ ! -x "$PX4_BIN" ]; then
    echo "PX4 executable not found."
    exit 1
fi

cd "$PX4_DIR"

echo "Starting SwarmSim AI..."

HEADLESS=1 PX4_SYS_AUTOSTART=4001 \
PX4_SIM_MODEL=gz_x500 \
"$PX4_BIN" -d -i 0 \
> "$LOG_DIR/drone_01.log" 2>&1 &

echo $! > "$LOG_DIR/drone_01.pid"

echo "Waiting for Gazebo world..."

sleep 15

POSITIONS=(
    "0,0,0"
    "3,0,0"
    "6,0,0"
    "0,3,0"
    "3,3,0"
    "6,3,0"
    "9,0,0"
    "9,3,0"
    "12,0,0"
    "12,3,0"
)

for i in $(seq 1 9); do

    ID=$(printf "%02d" $((i+1)))

    echo "Starting Drone $ID..."

    PX4_GZ_STANDALONE=1 \
    PX4_SYS_AUTOSTART=4001 \
    PX4_SIM_MODEL=gz_x500 \
    PX4_GZ_MODEL_POSE="${POSITIONS[$i]}" \
    "$PX4_BIN" -d -i "$i" \
    > "$LOG_DIR/drone_$ID.log" 2>&1 &

    echo $! > "$LOG_DIR/drone_$ID.pid"

    sleep 3

done

echo "All ten drone processes launched."
echo "Run the communication test to verify readiness."
echo "Logs: $LOG_DIR"
