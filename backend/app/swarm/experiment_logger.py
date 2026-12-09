import json
from datetime import datetime
from pathlib import Path


class ExperimentLogger:

    def __init__(self):
        self.directory = Path("experiments")
        self.directory.mkdir(exist_ok=True)

    def save(self, detector, recovery, reintegration):

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        report = {
            "project": "SwarmSim AI",
            "timestamp": timestamp,
            "swarm_size": 10,
            "health_transitions": detector.events,
            "recovery_events": recovery.recovery_events,
            "reintegration_events": reintegration.events,
            "final_assignments": recovery.assignments,
            "summary": {
                "total_recoveries": len(
                    recovery.recovery_events
                ),
                "total_reintegrations": len(
                    reintegration.events
                ),
                "total_assigned_tasks": sum(
                    len(tasks)
                    for tasks in recovery.assignments.values()
                )
            }
        }

        filename = self.directory / (
            f"experiment_{timestamp}.json"
        )

        with open(filename, "w") as file:
            json.dump(report, file, indent=4)

        print(f"\nExperiment saved: {filename}")

        return filename
