import os
import re
import base64
import binascii
import secrets

from starlette.responses import PlainTextResponse


class CloudSecurityMiddleware:
    def __init__(self, app):
        self.app = app
        self.enabled = (
            os.getenv("SWARMSIM_CLOUD", "0") == "1"
            or os.getenv("RENDER", "").lower() == "true"
        )

        self.public_demo = (
            os.getenv("SWARMSIM_PUBLIC_DEMO", "0") == "1"
            and os.getenv("RENDER", "").lower() != "true"
        )

        self.username = os.getenv(
            "SWARMSIM_USERNAME", ""
        )
        self.password = os.getenv(
            "SWARMSIM_PASSWORD", ""
        )

        if self.enabled:
            if not self.username or len(self.password) < 16:
                raise RuntimeError(
                    "Cloud credentials are missing or too weak"
                )

    async def __call__(self, scope, receive, send):
        if not self.enabled:
            await self.app(scope, receive, send)
            return

        if scope["type"] == "websocket":
            await send({
                "type": "websocket.close",
                "code": 1008
            })
            return

        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        if (
            scope["path"] == "/healthz"
            and scope["method"] == "GET"
        ):
            response = PlainTextResponse("OK")
            await response(scope, receive, send)
            return

        if self.public_demo:
            path = scope["path"]
            method = scope["method"]

            public_pages = {
                "/", "/home", "/healthz",
                "/dashboard", "/command-center",
                "/deployment-planner",
                "/hybrid-dashboard",
                "/api/deployments/config",
                "/api/deployments",
                "/api/missions",
                "/api/history",
                "/api/geospatial/telemetry",
                "/live/telemetry.json",
                "/api/media",
                "/api/media/storage"
            }

            if method in ("GET", "HEAD") and (
                path in public_pages
                or path.startswith("/geospatial/")
                or path.startswith("/shared/")
                or re.fullmatch(
                    r"/api/missions/[A-Za-z0-9_-]+"
                    r"(?:/(?:lidar|mapping|network))?", path
                )
                or re.fullmatch(
                    r"/api/history/[A-Za-z0-9_-]+", path
                )
                or re.fullmatch(
                    r"/api/deployments/dep_[a-f0-9]+", path
                )
                or re.fullmatch(
                    r"/api/media/[a-f0-9]+/file", path
                )
            ):
                await self.app(scope, receive, send)
                return

        headers = dict(scope.get("headers", []))
        authorization = headers.get(
            b"authorization", b""
        )

        if (
            self.public_demo
            and scope["method"] == "POST"
            and scope["path"] == "/api/deployments/validate-location"
        ):
            origin = headers.get(b"origin", b"")
            host = headers.get(b"host", b"")

            if not host or origin != b"https://" + host:
                response = PlainTextResponse(
                    "Cross-origin request rejected",
                    status_code=403
                )
                await response(scope, receive, send)
                return

            await self.app(scope, receive, send)
            return

        authenticated = False

        try:
            scheme, encoded = authorization.split(b" ", 1)

            if scheme.lower() == b"basic":
                decoded = base64.b64decode(
                    encoded, validate=True
                )

                expected = (
                    self.username + ":" + self.password
                ).encode("utf-8")

                authenticated = secrets.compare_digest(
                    decoded, expected
                )

        except (ValueError, binascii.Error):
            pass

        if not authenticated:
            if self.public_demo:
                response = PlainTextResponse(
                    "Operation requires administrator access",
                    status_code=403,
                    headers={"Cache-Control": "no-store"}
                )
                await response(scope, receive, send)
                return

            response = PlainTextResponse(
                "SwarmSim AI - Authentication required",
                status_code=401,
                headers={
                    "WWW-Authenticate":
                        'Basic realm="SwarmSim AI"',
                    "Cache-Control": "no-store"
                }
            )
            await response(scope, receive, send)
            return

        # Reject cross-origin state-changing requests.
        if scope["method"] not in ("GET", "HEAD", "OPTIONS"):
            origin = headers.get(b"origin", b"")
            host = headers.get(b"host", b"")
            expected_origin = b"https://" + host

            if origin != expected_origin:
                response = PlainTextResponse(
                    "Cross-origin request rejected",
                    status_code=403
                )
                await response(scope, receive, send)
                return

        async def protected_send(message):
            if message["type"] == "http.response.start":
                message = dict(message)
                response_headers = [
                    (k, v)
                    for k, v in message.get("headers", [])
                    if k.lower() != b"cache-control"
                ]
                response_headers.append(
                    (b"cache-control", b"no-store")
                )
                message["headers"] = response_headers

            await send(message)

        await self.app(scope, receive, protected_send)
