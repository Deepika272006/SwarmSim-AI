import asyncio


class MissionGuard:

    def __init__(
        self,
        safety_check,
        abort_controller,
        interval=0.25
    ):

        self.safety_check = safety_check
        self.abort_controller = abort_controller
        self.interval = interval
        self.aborted = False

    async def monitor(self):

        while True:

            if not self.safety_check():
                raise RuntimeError(
                    "Mission safety violation"
                )

            await asyncio.sleep(self.interval)

    async def execute(self, operation):

        if self.aborted or self.abort_controller.aborted:
            raise RuntimeError("Mission restart prohibited")

        if not self.safety_check():
            self.aborted = True
            raise RuntimeError("Preflight safety rejected")

        mission = asyncio.create_task(operation())
        monitor = asyncio.create_task(self.monitor())

        try:

            done, _ = await asyncio.wait(
                [mission, monitor],
                return_when=asyncio.FIRST_COMPLETED
            )

            if monitor in done:
                monitor.result()

            result = mission.result()

            if not self.safety_check():
                raise RuntimeError(
                    "Final safety check failed"
                )

            return result

        except (Exception, asyncio.CancelledError) as error:

            self.aborted = True

            mission.cancel()
            monitor.cancel()

            await asyncio.gather(
                mission,
                monitor,
                return_exceptions=True
            )

            recovery = await self.abort_controller.abort(
                str(error) or "Mission cancelled"
            )

            print("RECOVERY STATUS:", recovery["status"])

            raise

        finally:

            monitor.cancel()

            await asyncio.gather(
                monitor,
                return_exceptions=True
            )
