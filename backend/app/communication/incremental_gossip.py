import math

from backend.app.communication.gossip_sync import (
    GossipSynchronizer
)


class IncrementalGossip(GossipSynchronizer):

    MESSAGE_TYPES = {
        "GOSSIP_SUMMARY",
        "GOSSIP_UPDATE"
    }

    def __init__(
        self,
        maps,
        mesh,
        network,
        batch_size=250,
        advertisement_interval=2.0,
        dispatch_budget=20
    ):

        super().__init__(
            maps,
            mesh,
            network,
            batch_size
        )

        if (
            not math.isfinite(advertisement_interval)
            or advertisement_interval <= 0
        ):

            raise ValueError(
                "Invalid advertisement interval"
            )

        if (
            type(dispatch_budget) is not int
            or dispatch_budget <= 0
        ):

            raise ValueError(
                "Invalid dispatch budget"
            )

        self.advertisement_interval = (
            advertisement_interval
        )

        self.dispatch_budget = dispatch_budget

        self.last_advertisement = None

        self.tick_count = 0
        self.processed_messages = 0
        self.dispatched_packets = 0
        self.deferred_rounds = 0

        self.maximum_queue_depth = 0

        self.last_tick_time = None

    def process_messages(self):

        processed = 0

        for destination in sorted(self.maps):

            if destination not in self.mesh.graph:

                continue

            messages = self.network.receive(
                destination,
                message_types=self.MESSAGE_TYPES
            )

            for message in messages:

                source = message["source"]

                message_type = message["message_type"]

                payload = message["payload"]

                if message_type == "GOSSIP_SUMMARY":

                    if source not in self.mesh.graph:

                        continue

                    missing = self.maps[
                        destination
                    ].export_missing(
                        payload["known_ids"],
                        limit=self.batch_size
                    )

                    if missing["observations"]:

                        self.network.submit(
                            destination,
                            source,
                            "GOSSIP_UPDATE",
                            missing,
                            priority=0
                        )

                        self.stats["updates_sent"] += 1

                elif message_type == "GOSSIP_UPDATE":

                    result = self.maps[
                        destination
                    ].merge(payload)

                    self.stats[
                        "observations_integrated"
                    ] += result["added"]

                    self.stats[
                        "duplicates_rejected"
                    ] += result["duplicates"]

                processed += 1

        self.processed_messages += processed

        return processed

    def pending_gossip(self):

        queued = sum(
            packet.message_type in self.MESSAGE_TYPES
            for _, _, packet
            in self.network.outgoing
        )

        in_flight = sum(
            message["message_type"] in self.MESSAGE_TYPES
            for _, _, message
            in self.network.in_flight
        )

        inbox = sum(
            message["message_type"] in self.MESSAGE_TYPES
            for drone_id, messages
            in self.network.inboxes.items()
            if drone_id in self.mesh.graph
            for message in messages
        )

        return queued + in_flight + inbox

    def tick(
        self,
        simulation_time,
        allow_advertisement=True
    ):

        if not math.isfinite(simulation_time):

            raise ValueError(
                "Invalid simulation time"
            )

        if simulation_time < self.network.clock:

            raise ValueError(
                "Network clock ahead of simulation"
            )

        if (
            self.last_tick_time is not None
            and simulation_time <= self.last_tick_time
        ):

            raise ValueError(
                "Tick time must increase"
            )

        self.network.advance(
            simulation_time
        )

        processed = self.process_messages()

        advertised = 0

        due = (
            self.last_advertisement is None
            or simulation_time
            - self.last_advertisement
            + 1e-9
            >= self.advertisement_interval
        )

        if allow_advertisement and due:

            if self.pending_gossip() == 0:

                advertised = self.advertise()

                self.rounds += 1

                self.last_advertisement = (
                    simulation_time
                )

            else:

                self.deferred_rounds += 1

        self.maximum_queue_depth = max(
            self.maximum_queue_depth,
            len(self.network.outgoing)
        )

        dispatched = self.network.dispatch(
            limit=self.dispatch_budget
        )

        self.dispatched_packets += len(dispatched)

        self.tick_count += 1

        self.last_tick_time = simulation_time

        return {
            "simulation_time_s": simulation_time,
            "advertisements": advertised,
            "processed_messages": processed,
            "dispatched_packets": len(dispatched),
            "queued_packets":
                len(self.network.outgoing),
            "in_flight_packets":
                len(self.network.in_flight),
            "pending_gossip":
                self.pending_gossip()
        }

    def flush(self):

        raise RuntimeError(
            "Blocking flush disabled in incremental mode"
        )

    def round(self):

        raise RuntimeError(
            "Use tick() in incremental mode"
        )

    def metrics(self):

        return {
            **super().metrics(),
            "mode": "INCREMENTAL",
            "ticks": self.tick_count,
            "advertisement_interval_s":
                self.advertisement_interval,
            "dispatch_budget":
                self.dispatch_budget,
            "processed_messages":
                self.processed_messages,
            "dispatched_packets":
                self.dispatched_packets,
            "deferred_round_ticks":
                self.deferred_rounds,
            "maximum_queue_depth":
                self.maximum_queue_depth,
            "pending_gossip":
                self.pending_gossip(),
            "network_time_s":
                self.network.clock
        }
