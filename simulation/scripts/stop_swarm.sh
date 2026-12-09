#!/bin/bash

LOG_DIR="$HOME/SwarmSim-AI/logs"
PX4_BIN="$HOME/PX4-Autopilot/build/px4_sitl_default/bin/px4"

echo "Stopping SwarmSim AI..."

for i in $(seq 10 -1 1); do

    ID=$(printf "%02d" "$i")
    PID_FILE="$LOG_DIR/drone_$ID.pid"

    if [ -f "$PID_FILE" ]; then

        PID=$(cat "$PID_FILE")

        if [ "$(readlink -f "/proc/$PID/exe" 2>/dev/null)" = "$PX4_BIN" ]; then
            kill -TERM "$PID"
            echo "Stopping Drone $ID"
        fi

        rm -f "$PID_FILE"

    fi

done

sleep 5

if pgrep -x px4 > /dev/null; then
    echo "Some PX4 processes are still running."
    pgrep -a -x px4
    exit 1
fi

pkill -TERM -f '^gz sim .*PX4-Autopilot/Tools/simulation/gz/worlds/default.sdf' || true

sleep 3

echo "Remaining simulation processes:"
pgrep -a -x px4 || true
pgrep -af 'gz sim' || true

echo "Shutdown procedure finished."
