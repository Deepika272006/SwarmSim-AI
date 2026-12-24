import asyncio
import json
import re
import secrets
from http.cookies import SimpleCookie

from starlette.responses import JSONResponse


class PublicDemoAccess:

    def __init__(self):
        self.sessions = {}
        self.lock = asyncio.Lock()
        self.total_requests = 0

    async def handle(self, app, scope, receive, send):

        method = scope["method"]
        path = scope["path"]

        deployment = re.fullmatch(
            r"/api/deployments/(dep_[a-f0-9]+)", path
        )

        mission = re.fullmatch(
            r"/api/missions/(SWARM-[a-f0-9]+)/"
            r"(approve|abort|fail/(?:[1-9]|10))", path
        )

        create = method == "POST" and path == "/api/deployments"
        plan = method == "POST" and path == "/api/plan"
        update = method == "PUT" and deployment
        control = method == "POST" and mission
        validate = (
            method == "POST"
            and path == "/api/deployments/validate-location"
        )

        if not (create or plan or update or control or validate):
            return False

        async def reject(message, status=403):
            await JSONResponse(
                {"detail": message},
                status_code=status,
                headers={"Cache-Control": "no-store"}
            )(scope, receive, send)
            return True

        headers = dict(scope.get("headers", []))
        host = headers.get(b"host", b"")

        if not host or headers.get(b"origin") != b"https://" + host:
            return await reject("Cross-origin request rejected")

        body = bytearray()

        while True:
            message = await receive()

            if message["type"] == "http.disconnect":
                return True

            body.extend(message.get("body", b""))

            if len(body) > 32768:
                return await reject("Request too large", 413)

            if not message.get("more_body", False):
                break

        try:
            payload = json.loads(body) if body else {}
        except (ValueError, UnicodeError):
            return await reject("Invalid JSON", 400)

        if not isinstance(payload, dict):
            return await reject("Invalid request", 400)

        cookie = SimpleCookie()

        try:
            cookie.load(headers.get(b"cookie", b"").decode("latin1"))
        except Exception:
            return await reject("Invalid session")

        item = cookie.get("swarmsim_demo")
        sid = item.value if item else None

        async with self.lock:

            if self.total_requests >= 3000:
                return await reject("Demo request capacity reached", 429)

            self.total_requests += 1

            if sid not in self.sessions:
                if len(self.sessions) >= 100:
                    return await reject("Demo session capacity reached", 429)

                sid = secrets.token_urlsafe(32)

                self.sessions[sid] = {
                    "deployments": set(),
                    "missions": set(),
                    "requests": 0
                }

            session = self.sessions[sid]

            if session["requests"] >= 100:
                return await reject("Session request limit reached", 429)

            session["requests"] += 1

            if create and len(session["deployments"]) >= 5:
                return await reject("Deployment limit reached", 429)

            if plan:
                if len(session["missions"]) >= 3:
                    return await reject("Mission limit reached", 429)

                dep_id = payload.get("deployment_id")

                if not isinstance(dep_id, str) or dep_id not in session["deployments"]:
                    return await reject("Select your own deployment")

            if update and deployment.group(1) not in session["deployments"]:
                return await reject("Deployment belongs to another session")

            if control and mission.group(1) not in session["missions"]:
                return await reject("Mission belongs to another session")

            if validate and payload.get("mode", "LIGHTWEIGHT") != "LIGHTWEIGHT":
                return await reject("Lightweight simulation only")

            sent = False
            response_body = bytearray()
            status = 500

            async def replay():
                nonlocal sent

                if not sent:
                    sent = True
                    return {
                        "type": "http.request",
                        "body": bytes(body),
                        "more_body": False
                    }

                return await receive()

            async def capture(message):
                nonlocal status

                if message["type"] == "http.response.start":
                    status = message["status"]
                    message = dict(message)

                    h = [
                        (k, v)
                        for k, v in message.get("headers", [])
                        if k.lower() != b"cache-control"
                    ]

                    h.append((b"cache-control", b"no-store"))

                    h.append((
                        b"set-cookie",
                        (
                            f"swarmsim_demo={sid}; Path=/; "
                            "Secure; HttpOnly; SameSite=Strict"
                        ).encode()
                    ))

                    message["headers"] = h

                elif message["type"] == "http.response.body":
                    if create or plan:
                        response_body.extend(message.get("body", b""))

                        if not message.get("more_body", False):
                            if 200 <= status < 300:
                                try:
                                    result = json.loads(response_body)

                                    if create:
                                        session["deployments"].add(result["id"])

                                    if plan:
                                        session["missions"].add(
                                            result["configuration"]["mission_id"]
                                        )

                                except (ValueError, KeyError, TypeError):
                                    pass

                await send(message)

            await app(scope, replay, capture)

        return True
