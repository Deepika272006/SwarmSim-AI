import asyncio
import time


class AbortController:

    def __init__(
        self,
        drone,
        safe_prearm_rejection=None
    ):

        self.safe_prearm_rejection = safe_prearm_rejection

        self.drone = drone
        self.aborted = False
        self.events = []
        self.result = None
        self.lock = asyncio.Lock()

    def record(self, event, detail=None):

        self.events.append({
            "timestamp": time.time(),
            "event": event,
            "detail": detail
        })

        print(f"ABORT: {event}", detail or "")

    async def verify_landing(self, timeout):

        deadline = time.monotonic() + timeout
        attempts = 0

        async def read_once(factory):

            stream = factory()

            try:
                return await anext(stream)
            finally:
                await stream.aclose()

        while time.monotonic() < deadline:

            attempts += 1

            remaining = deadline - time.monotonic()

            tasks = [
                asyncio.create_task(
                    read_once(self.drone.telemetry.armed)
                ),
                asyncio.create_task(
                    read_once(self.drone.telemetry.in_air)
                )
            ]

            try:

                armed, airborne = await asyncio.wait_for(
                    asyncio.gather(*tasks),
                    timeout=min(5.0, remaining)
                )

                print(
                    f"RECOVERY CHECK {attempts} | "
                    f"Armed: {armed} | "
                    f"In-air: {airborne}",
                    flush=True
                )

                if armed is False and airborne is False:
                    return True

            except Exception as error:

                self.record(
                    "RECOVERY_TELEMETRY_RETRY",
                    f"{type(error).__name__}: {error}"
                )

            finally:

                for task in tasks:
                    if not task.done():
                        task.cancel()

                await asyncio.gather(
                    *tasks,
                    return_exceptions=True
                )

            remaining = deadline - time.monotonic()

            if remaining > 0:
                await asyncio.sleep(min(0.5, remaining))

        raise TimeoutError(
            f"Landing not verified within {timeout}s "
            f"after {attempts} attempts"
        )

    async def abort(
        self,
        reason,
        landing_timeout=300
    ):

        async with self.lock:

            if self.result is not None:
                return self.result

            self.aborted = True

            self.record(
                "MISSION_ABORTED",
                reason
            )

            safe_to_skip = False

            if self.safe_prearm_rejection is not None:

                try:
                    safe_to_skip = (
                        self.safe_prearm_rejection() is True
                    )
                except Exception:
                    safe_to_skip = False

            if safe_to_skip:

                self.record(
                    "PREARM_REJECTED_GROUNDED"
                )

                self.result = {
                    "reason": reason,
                    "hold_accepted": False,
                    "land_accepted": False,
                    "landing_verified": False,
                    "grounded_verified": True,
                    "restart_allowed": False,
                    "events": self.events,
                    "status": "PREARM_REJECTED"
                }

                return self.result

            hold_accepted = False
            land_accepted = False
            landing_verified = False

            try:

                await asyncio.wait_for(
                    self.drone.action.hold(),
                    timeout=5
                )

                hold_accepted = True
                self.record("HOLD_ACCEPTED")

            except Exception as error:

                self.record(
                    "HOLD_FAILED",
                    str(error)
                )

            try:

                await asyncio.wait_for(
                    self.drone.action.land(),
                    timeout=10
                )

                land_accepted = True
                self.record("LAND_ACCEPTED")

            except Exception as error:

                self.record(
                    "LAND_COMMAND_FAILED",
                    str(error)
                )

            try:

                landing_verified = await self.verify_landing(
                    landing_timeout
                )

                self.record(
                    "LANDED_AND_DISARMED"
                )

            except Exception as error:

                self.record(
                    "LANDING_UNVERIFIED",
                    f"{type(error).__name__}: {error}"
                )

            self.result = {
                "reason": reason,
                "hold_accepted": hold_accepted,
                "land_accepted": land_accepted,
                "landing_verified": landing_verified,
                "restart_allowed": False,
                "events": self.events,
                "status": (
                    "ABORT_COMPLETED"
                    if landing_verified
                    else "RECOVERY_UNVERIFIED"
                )
            }

            return self.result
