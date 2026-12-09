import copy
import math
import random

from dataclasses import dataclass, asdict


@dataclass
class Packet:

    packet_id: str
    source: int
    destination: int
    message_type: str
    payload: dict
    priority: int
    created_at: float


class PacketEngine:

    def __init__(
        self,
        mesh,
        seed=42,
        base_latency=0.02,
        loss_factor=0.15,
        max_retries=3
    ):

        if not math.isfinite(base_latency):
            raise ValueError("Invalid latency")

        if base_latency <= 0:
            raise ValueError("Latency must be positive")

        if not 0 <= loss_factor <= 1:
            raise ValueError("Invalid loss factor")

        if not isinstance(max_retries, int):
            raise ValueError("Invalid retry count")

        if max_retries < 0:
            raise ValueError("Negative retry count")

        self.mesh = mesh
        self.random = random.Random(seed)

        self.base_latency = base_latency
        self.loss_factor = loss_factor
        self.max_retries = max_retries

        self.sequence = 0
        self.inboxes = {}
        self.delivered_ids = set()
        self.events = []

        self.statistics = {
            "packets_created": 0,
            "packets_delivered": 0,
            "packets_dropped": 0,
            "transmission_attempts": 0,
            "failed_transmissions": 0,
            "retries": 0,
            "successful_hops": 0,
            "duplicates_rejected": 0,
            "total_delivery_latency_s": 0.0
        }

    def create_packet(
        self,
        source,
        destination,
        message_type,
        payload,
        simulation_time=0.0,
        priority=1
    ):

        if not isinstance(payload, dict):
            raise ValueError("Payload must be a dictionary")

        if not math.isfinite(simulation_time):
            raise ValueError("Invalid simulation time")

        if simulation_time < 0:
            raise ValueError("Negative simulation time")

        self.sequence += 1

        packet = Packet(
            packet_id=f"PKT-{self.sequence:08d}",
            source=source,
            destination=destination,
            message_type=message_type,
            payload=copy.deepcopy(payload),
            priority=priority,
            created_at=simulation_time
        )

        self.statistics["packets_created"] += 1

        return packet

    def record(self, packet, status, **details):

        event = {
            "packet_id": packet.packet_id,
            "source": packet.source,
            "destination": packet.destination,
            "message_type": packet.message_type,
            "status": status,
            **details
        }

        self.events.append(event)

        return event

    def transmit(self, packet):

        if packet.packet_id in self.delivered_ids:

            self.statistics[
                "duplicates_rejected"
            ] += 1

            return self.record(
                packet,
                "DUPLICATE_REJECTED"
            )

        route = self.mesh.route(
            packet.source,
            packet.destination
        )

        if route is None:

            self.statistics["packets_dropped"] += 1

            return self.record(
                packet,
                "NO_ROUTE"
            )

        path = route["path"]

        total_latency = 0.0
        packet_retries = 0

        for first, second in zip(
            path,
            path[1:]
        ):

            link = self.mesh.graph[first][second]

            quality = link["quality"]

            loss_probability = (
                self.loss_factor *
                (1.0 - quality)
            )

            hop_latency = (
                self.base_latency / quality
            )

            success = False

            for attempt in range(
                self.max_retries + 1
            ):

                self.statistics[
                    "transmission_attempts"
                ] += 1

                total_latency += hop_latency

                if attempt > 0:

                    packet_retries += 1

                    self.statistics["retries"] += 1

                if (
                    self.random.random()
                    >= loss_probability
                ):

                    success = True

                    self.statistics[
                        "successful_hops"
                    ] += 1

                    break

                self.statistics[
                    "failed_transmissions"
                ] += 1

            if not success:

                self.statistics[
                    "packets_dropped"
                ] += 1

                return self.record(
                    packet,
                    "LINK_FAILURE",
                    path=path,
                    failed_link=[first, second],
                    latency_s=total_latency,
                    retries=packet_retries
                )

        delivered = asdict(packet)

        delivered["path"] = path
        delivered["hops"] = route["hops"]

        delivered["delivery_latency_s"] = (
            total_latency
        )

        delivered["delivered_at"] = (
            packet.created_at + total_latency
        )

        self.inboxes.setdefault(
            packet.destination, []
        ).append(delivered)

        self.delivered_ids.add(
            packet.packet_id
        )

        self.statistics[
            "packets_delivered"
        ] += 1

        self.statistics[
            "total_delivery_latency_s"
        ] += total_latency

        return self.record(
            packet,
            "DELIVERED",
            path=path,
            hops=route["hops"],
            latency_s=total_latency,
            retries=packet_retries
        )

    def send(
        self,
        source,
        destination,
        message_type,
        payload,
        simulation_time=0.0,
        priority=1
    ):

        packet = self.create_packet(
            source,
            destination,
            message_type,
            payload,
            simulation_time,
            priority
        )

        return self.transmit(packet)

    def broadcast(
        self,
        source,
        message_type,
        payload,
        simulation_time=0.0,
        priority=1
    ):

        results = []

        for destination in sorted(
            self.mesh.graph.nodes
        ):

            if destination == source:
                continue

            results.append(
                self.send(
                    source,
                    destination,
                    message_type,
                    payload,
                    simulation_time,
                    priority
                )
            )

        return results

    def receive(self, drone_id):

        return self.inboxes.pop(
            drone_id, []
        )

    def metrics(self):

        report = dict(self.statistics)

        delivered = report[
            "packets_delivered"
        ]

        dropped = report[
            "packets_dropped"
        ]

        completed = delivered + dropped

        report["delivery_ratio_percent"] = (
            100.0 * delivered / completed
            if completed else None
        )

        report["average_latency_ms"] = (
            1000.0 *
            report["total_delivery_latency_s"] /
            delivered
            if delivered else None
        )

        return report
