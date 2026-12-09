#!/usr/bin/env bash

set -euo pipefail

cd "$HOME/SwarmSim-AI"

source "$HOME/swarm-env/bin/activate"

mkdir -p logs

echo "===== CLEAN SIMULATION RESET ====="

bash simulation/scripts/stop_swarm.sh

pkill -TERM -f '^gz sim .*PX4-Autopilot/Tools/simulation/gz/worlds/default.sdf' || true

sleep 5

if pgrep -x px4 >/dev/null; then
    echo "ERROR: Old PX4 processes still running"
    exit 1
fi

echo "===== STARTING HYBRID SWARM ====="

bash simulation/scripts/start_scaled_swarm.sh 3

sleep 20

test "$(pgrep -xc px4)" = "3"

gz topic -l | grep -x '/stats'

timeout 5s gz topic -e -t /stats \
    > /tmp/swarm_stats_check.txt || true

grep -m 3 real_time_factor /tmp/swarm_stats_check.txt

BIN="$HOME/PX4-Autopilot/build/px4_sitl_default/bin"

for i in 0 1 2; do

    ready=0

    for attempt in $(seq 1 10); do

        if "$BIN/px4-mavlink" --instance "$i" \
            stream -u "$((14580+i))" \
            -s HEARTBEAT -r 4; then

            ready=1
            break
        fi

        sleep 5

    done

    test "$ready" = "1"

    "$BIN/px4-param" --instance "$i" set MPC_XY_CRUISE 2.0
    "$BIN/px4-param" --instance "$i" set MPC_XY_VEL_MAX 2.0
    "$BIN/px4-param" --instance "$i" set MPC_Z_VEL_MAX_UP 1.0
    "$BIN/px4-param" --instance "$i" set MPC_Z_VEL_MAX_DN 1.0
    "$BIN/px4-param" --instance "$i" set MPC_TKO_SPEED 1.0
    "$BIN/px4-param" --instance "$i" set MPC_LAND_SPEED 0.7

    echo "INSTANCE $i READY"

done

sleep 5

echo "===== RESILIENT HYBRID MISSION ====="

PYTHONPATH=. python -u \
    tests/hybrid_resilient_test.py \
    2>&1 | tee "logs/resilient_$(date +%Y%m%d_%H%M%S).log"
