class GossipSynchronizer:

    def __init__(
        self,
        maps,
        mesh,
        network,
        batch_size=250
    ):

        if type(batch_size) is not int or batch_size <= 0:

            raise ValueError("Invalid batch size")

        self.maps = maps
        self.mesh = mesh
        self.network = network

        self.batch_size = batch_size

        self.rounds = 0

        self.stats = {
            "summaries_sent": 0,
            "updates_sent": 0,
            "observations_integrated": 0,
            "duplicates_rejected": 0
        }

    def advertise(self):

        submitted = 0

        for source in sorted(self.maps):

            if source not in self.mesh.graph:
                continue

            known_ids = self.maps[source].known_ids()

            for destination in self.mesh.neighbours(
                source
            ):

                if destination not in self.maps:
                    continue

                self.network.submit(
                    source,
                    destination,
                    "GOSSIP_SUMMARY",
                    {
                        "known_ids": known_ids
                    },
                    priority=0
                )

                submitted += 1

                self.stats["summaries_sent"] += 1

        return submitted

    def process_messages(self):

        processed = 0

        for destination in sorted(self.maps):

            if destination not in self.mesh.graph:
                continue

            messages = self.network.receive(
                destination
            )

            for message in messages:

                source = message["source"]

                message_type = message["message_type"]

                payload = message["payload"]

                if message_type == "GOSSIP_SUMMARY":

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

                        self.stats[
                            "updates_sent"
                        ] += 1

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

                else:

                    raise ValueError(
                        "Unexpected gossip message type"
                    )

                processed += 1

        return processed

    def flush(self):

        for _ in range(1000):

            metrics = self.network.metrics()

            if (
                metrics["queued"] == 0
                and metrics["in_flight"] == 0
            ):

                return

            self.network.dispatch(limit=100)

            self.network.advance(
                self.network.clock + 1.0
            )

            self.process_messages()

        raise RuntimeError(
            "Gossip network flush limit exceeded"
        )

    def round(self):

        self.rounds += 1

        before = self.stats[
            "observations_integrated"
        ]

        self.advertise()

        self.flush()

        return {
            "round": self.rounds,
            "new_observations": (
                self.stats[
                    "observations_integrated"
                ] - before
            ),
            **self.metrics()
        }

    def metrics(self):

        online = [
            drone_id
            for drone_id in sorted(self.maps)
            if drone_id in self.mesh.graph
        ]

        all_ids = set()

        for drone_id in online:

            all_ids.update(
                self.maps[drone_id].known_ids()
            )

        counts = {
            drone_id: len(
                self.maps[drone_id].observations
            )
            for drone_id in online
        }

        expected = len(all_ids)

        complete = sum(
            set(self.maps[drone_id].known_ids())
            == all_ids
            for drone_id in online
        )

        consistency = (
            100.0 * sum(counts.values())
            / (len(online) * expected)
            if online and expected
            else 100.0 if online else 0.0
        )

        return {
            "rounds": self.rounds,
            "online_drones": len(online),
            "unique_online_observations": expected,
            "observations_per_drone": counts,
            "fully_synchronized_drones": complete,
            "observation_completeness_percent":
                consistency,
            "converged": (
                bool(online)
                and complete == len(online)
            ),
            **self.stats
        }
