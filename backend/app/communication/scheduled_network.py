import heapq
import math

from backend.app.communication.packet_engine import (
    PacketEngine
)


class ScheduledNetwork:

    def __init__(
        self,
        mesh,
        seed=42,
        loss_factor=0.15,
        max_retries=3
    ):

        self.mesh = mesh

        self.engine = PacketEngine(
            mesh,
            seed=seed,
            loss_factor=loss_factor,
            max_retries=max_retries
        )

        self.clock = 0.0
        self.sequence = 0

        self.outgoing = []
        self.in_flight = []
        self.inboxes = {}
        self.events = []

        self.statistics = {
            "submitted": 0,
            "dispatched": 0,
            "delivered": 0,
            "transmission_failed": 0,
            "destination_lost": 0,
            "route_invalidated": 0,
            "total_latency_s": 0.0
        }

    def submit(
        self,
        source,
        destination,
        message_type,
        payload,
        priority=1
    ):

        if not isinstance(priority, int):
            raise ValueError("Priority must be integer")

        if not 0 <= priority <= 3:
            raise ValueError("Priority outside range")

        packet = self.engine.create_packet(
            source,
            destination,
            message_type,
            payload,
            simulation_time=self.clock,
            priority=priority
        )

        self.sequence += 1

        heapq.heappush(
            self.outgoing,
            (-priority, self.sequence, packet)
        )

        self.statistics["submitted"] += 1

        return packet.packet_id

    def dispatch(self, limit=10):

        if not isinstance(limit, int) or limit < 1:
            raise ValueError("Invalid dispatch limit")

        dispatched = []

        for _ in range(limit):

            if not self.outgoing:
                break

            _, _, packet = heapq.heappop(
                self.outgoing
            )

            self.statistics["dispatched"] += 1

            result = self.engine.transmit(packet)

            dispatched.append(packet.packet_id)

            if result["status"] != "DELIVERED":

                self.statistics[
                    "transmission_failed"
                ] += 1

                self.events.append({
                    **result,
                    "time": self.clock
                })

                continue

            # Transfer the packet out of the immediate
            # engine inbox into the arrival scheduler.

            messages = self.engine.receive(
                packet.destination
            )

            if len(messages) != 1:
                raise RuntimeError(
                    "Unexpected engine inbox state"
                )

            message = messages[0]

            arrival = (
                self.clock + result["latency_s"]
            )

            message["dispatched_at"] = self.clock
            message["delivered_at"] = arrival

            message["delivery_latency_s"] = (
                arrival - packet.created_at
            )

            self.sequence += 1

            heapq.heappush(
                self.in_flight,
                (arrival, self.sequence, message)
            )

        return dispatched

    def advance(self, simulation_time):

        if not math.isfinite(simulation_time):
            raise ValueError("Invalid simulation time")

        if simulation_time < self.clock:
            raise ValueError("Clock cannot move backwards")

        self.clock = simulation_time

        delivered = []

        while self.in_flight:

            arrival, _, message = self.in_flight[0]

            if arrival > self.clock:
                break

            heapq.heappop(self.in_flight)

            destination = message["destination"]

            if destination not in self.mesh.graph:

                self.statistics[
                    "destination_lost"
                ] += 1

                self.events.append({
                    "packet_id": message["packet_id"],
                    "status": "DESTINATION_LOST",
                    "time": self.clock
                })

                continue

            path = message["path"]

            valid = all(
                node in self.mesh.graph
                for node in path
            ) and all(
                self.mesh.graph.has_edge(a, b)
                for a, b in zip(path, path[1:])
            )

            if not valid:

                self.statistics[
                    "route_invalidated"
                ] += 1

                self.events.append({
                    "packet_id": message["packet_id"],
                    "status": "ROUTE_INVALIDATED",
                    "time": self.clock
                })

                continue

            message["processed_at"] = self.clock

            self.inboxes.setdefault(
                destination, []
            ).append(message)

            self.statistics["delivered"] += 1

            self.statistics["total_latency_s"] += (
                message["delivery_latency_s"]
            )

            event = {
                "packet_id": message["packet_id"],
                "source": message["source"],
                "destination": destination,
                "status": "DELIVERED",
                "priority": message["priority"],
                "path": path,
                "time": arrival
            }

            self.events.append(event)
            delivered.append(event)

        return delivered

    def receive(self, drone_id, message_types=None):

        if message_types is None:

            return self.inboxes.pop(drone_id, [])

        if isinstance(message_types, str):

            message_types = {message_types}

        else:

            message_types = set(message_types)

        selected = []
        remaining = []

        for message in self.inboxes.get(drone_id, []):

            if message["message_type"] in message_types:

                selected.append(message)

            else:

                remaining.append(message)

        if remaining:

            self.inboxes[drone_id] = remaining

        else:

            self.inboxes.pop(drone_id, None)

        return selected

    def metrics(self):

        report = dict(self.statistics)

        report["queued"] = len(self.outgoing)

        report["in_flight"] = len(self.in_flight)

        dropped = (
            report["transmission_failed"]
            + report["destination_lost"]
            + report["route_invalidated"]
        )

        report["dropped"] = dropped

        completed = report["delivered"] + dropped

        report["delivery_ratio_percent"] = (
            100.0 * report["delivered"] / completed
            if completed else None
        )

        report["average_latency_ms"] = (
            1000.0 * report["total_latency_s"]
            / report["delivered"]
            if report["delivered"] else None
        )

        report["simulation_time_s"] = self.clock

        return report
