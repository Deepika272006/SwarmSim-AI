import asyncio
import math
import time

from collections import deque
from statistics import mean


class RTFMonitor:

    def __init__(self, window=3.0, threshold=0.9):

        self.window = window
        self.threshold = threshold

        self.samples = deque()
        self.running_sum = 0.0

        self.process = None
        self.task = None

        self.started = None
        self.last_sample = None

        self.total_samples = 0
        self.minimum = math.inf

        self.error = None

    async def start(self):

        if self.process is not None:
            raise RuntimeError("RTF monitor already started")

        self.process = await asyncio.create_subprocess_exec(
            "gz", "topic", "-e", "-t", "/stats",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL
        )

        self.started = time.monotonic()

        self.task = asyncio.create_task(
            self.collect()
        )

    async def collect(self):

        try:

            while True:

                line = await self.process.stdout.readline()

                if not line:
                    raise RuntimeError("Gazebo stats stream ended")

                text = line.decode(
                    errors="replace"
                ).strip()

                if not text.startswith(
                    "real_time_factor:"
                ):
                    continue

                value = float(
                    text.split(":", 1)[1]
                )

                if not math.isfinite(value) or value < 0:
                    continue

                t = time.monotonic()

                self.samples.append((t, value))
                self.running_sum += value

                self.last_sample = t

                self.total_samples += 1

                self.minimum = min(
                    self.minimum, value
                )

                self.prune(t)

        except asyncio.CancelledError:
            raise

        except Exception as error:
            self.error = str(error)

    def prune(self, t):

        while (
            self.samples
            and t-self.samples[0][0] > self.window
        ):
            _, removed = self.samples.popleft()
            self.running_sum -= removed

    def value(self):

        t = time.monotonic()

        self.prune(t)

        if self.error is not None:
            return None

        if self.started is None:
            return None

        if t-self.started < self.window:
            return None

        if self.last_sample is None:
            return None

        if t-self.last_sample > 1.0:
            return None

        if len(self.samples) < 10:
            return None

        if self.samples[-1][0]-self.samples[0][0] < 2.5:
            return None

        return self.running_sum / len(self.samples)

    def healthy(self):

        value = self.value()

        return (
            value is not None
            and value >= self.threshold
        )

    async def wait_ready(self, timeout=30):

        deadline = time.monotonic()+timeout

        stable_since = None

        while time.monotonic() < deadline:

            if self.error:
                raise RuntimeError(self.error)

            if self.healthy():

                if stable_since is None:
                    stable_since = time.monotonic()

                if time.monotonic()-stable_since >= 5:
                    return

            else:
                stable_since = None

            await asyncio.sleep(0.1)

        raise TimeoutError(
            "Sustained RTF readiness failed"
        )

    async def stop(self):

        if self.task is not None:

            self.task.cancel()

            await asyncio.gather(
                self.task,
                return_exceptions=True
            )

        if self.process is not None:

            if self.process.returncode is None:

                self.process.terminate()

                try:

                    await asyncio.wait_for(
                        self.process.communicate(), 5
                    )

                except asyncio.TimeoutError:

                    self.process.kill()

                    await self.process.communicate()

        self.task = None
        self.process = None
