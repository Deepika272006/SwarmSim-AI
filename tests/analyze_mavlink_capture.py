import subprocess
import re
import statistics
import json

from collections import defaultdict
from pathlib import Path
from pymavlink.dialects.v20 import common

capture = "data/experiments/d04_mavlink_capture.pcap"

output = subprocess.check_output(
    [
        "sudo", "tcpdump",
        "-tt", "-nn", "-x",
        "-r", capture
    ],
    text=True,
    stderr=subprocess.DEVNULL
)

parser = common.MAVLink(None)
parser.robust_parsing = True

arrivals = defaultdict(list)
states = defaultdict(set)

timestamp = None
packet = bytearray()


def process_packet():

    if timestamp is None or len(packet) < 28:
        return

    if packet[0] >> 4 != 4:
        return

    ip_header = (packet[0] & 15) * 4

    if packet[9] != 17:
        return

    if len(packet) < ip_header + 8:
        return

    udp_length = int.from_bytes(
        packet[ip_header+4:ip_header+6],
        "big"
    )

    payload = packet[
        ip_header+8:ip_header+udp_length
    ]

    try:
        messages = parser.parse_buffer(bytes(payload)) or []
    except Exception:
        return

    for msg in messages:

        if msg.get_type() == "BAD_DATA":
            continue

        name = msg.get_type()

        arrivals[name].append(timestamp)

        if name == "EXTENDED_SYS_STATE":
            states[name].add(msg.landed_state)

        elif name == "HEARTBEAT":
            states[name].add(
                bool(msg.base_mode & 128)
            )


for line in output.splitlines():

    header = re.match(r"^(\d+\.\d+)\s", line)

    if header:

        process_packet()

        timestamp = float(header.group(1))
        packet = bytearray()

    elif re.match(r"^\s+0x[0-9a-f]+:", line):

        hex_data = line.split(":", 1)[1]

        packet.extend(bytes.fromhex(hex_data))

process_packet()

print("\n===== MAVLINK MESSAGE COUNTS =====")

for name, times in sorted(
    arrivals.items(),
    key=lambda item: len(item[1]),
    reverse=True
):
    print(name, len(times))

report = {}

print("\n===== CRITICAL TELEMETRY INTERVALS =====")

for name in (
    "HEARTBEAT",
    "EXTENDED_SYS_STATE",
    "GLOBAL_POSITION_INT",
    "LOCAL_POSITION_NED"
):

    times = arrivals[name]

    print(f"\nMESSAGE: {name}")
    print("Samples:", len(times))

    if len(times) < 2:
        print("INSUFFICIENT SAMPLES")
        continue

    gaps = [
        b - a
        for a, b in zip(times, times[1:])
    ]

    result = {
        "samples": len(times),
        "mean_interval_s": statistics.mean(gaps),
        "median_interval_s": statistics.median(gaps),
        "minimum_interval_s": min(gaps),
        "maximum_interval_s": max(gaps),
        "gaps_above_2s": sum(g > 2 for g in gaps),
        "observed_states": sorted(states[name])
    }

    report[name] = result

    for key, value in result.items():
        print(f"{key}: {value}")

Path(
    "data/experiments/d04_mavlink_analysis.json"
).write_text(json.dumps(report, indent=2))

print("\nANALYSIS COMPLETE")
print("NO FLIGHT COMMANDS EXECUTED")
