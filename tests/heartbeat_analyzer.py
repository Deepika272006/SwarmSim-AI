import dpkt
import statistics
from pymavlink.dialects.v20 import common as mavlink

FILE = "logs/swarm_heartbeat.pcap"

heartbeats = {i: [] for i in range(1, 11)}
packet_counts = {i: 0 for i in range(1, 11)}
system_ids = {i: set() for i in range(1, 11)}
parsers = {}

for i in range(1, 11):
    parser = mavlink.MAVLink(None)
    parser.robust_parsing = True
    parsers[i] = parser

print("Analyzing MAVLink packet capture...\n")

with open(FILE, "rb") as f:
    capture = dpkt.pcap.Reader(f)

    for timestamp, buffer in capture:
        eth = dpkt.ethernet.Ethernet(buffer)

        if not isinstance(eth.data, dpkt.ip.IP):
            continue

        ip = eth.data

        if not isinstance(ip.data, dpkt.udp.UDP):
            continue

        udp = ip.data
        drone_id = udp.sport - 14579

        if drone_id not in parsers:
            continue

        if udp.dport != 14539 + drone_id:
            continue

        packet_counts[drone_id] += 1

        messages = parsers[drone_id].parse_buffer(udp.data)

        if not messages:
            continue

        for message in messages:
            if message.get_type() == "HEARTBEAT":
                if message.autopilot != mavlink.MAV_AUTOPILOT_PX4:
                    continue

                heartbeats[drone_id].append(float(timestamp))
                system_ids[drone_id].add(message.get_srcSystem())

print("=" * 85)
print("SWARMSIM AI - MAVLINK HEARTBEAT ANALYSIS")
print("=" * 85)

for drone_id in range(1, 11):
    timestamps = heartbeats[drone_id]

    print(f"\nDRONE D{drone_id:02d}")
    print(f"UDP packets: {packet_counts[drone_id]}")
    print(f"System IDs: {sorted(system_ids[drone_id])}")
    print(f"Heartbeats: {len(timestamps)}")

    if len(timestamps) < 2:
        print("Insufficient heartbeat data")
        continue

    intervals = [
        timestamps[i] - timestamps[i - 1]
        for i in range(1, len(timestamps))
    ]

    average = statistics.mean(intervals)

    print(f"Average interval: {average:.3f} s")
    print(f"Minimum interval: {min(intervals):.3f} s")
    print(f"Maximum interval: {max(intervals):.3f} s")
    print(f"Heartbeat frequency: {1 / average:.3f} Hz")
    print(f"Gaps above 2 seconds: {sum(x > 2 for x in intervals)}")
    print(f"Gaps above 3 seconds: {sum(x > 3 for x in intervals)}")
    print(f"Gaps above 5 seconds: {sum(x > 5 for x in intervals)}")

print("\n" + "=" * 85)
print("HEARTBEAT ANALYSIS COMPLETED")
print("=" * 85)
