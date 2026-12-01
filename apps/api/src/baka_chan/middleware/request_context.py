from asyncio import CancelledError
from time import perf_counter
from uuid import uuid4

import structlog
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from structlog.contextvars import bound_contextvars


class RequestContextMiddleware:
    def __init__(
        self, app: ASGIApp, logger: structlog.typing.FilteringBoundLogger
    ) -> None:
        self.app = app
        self.logger = logger.bind(component="http")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        started = perf_counter()
        status: int | None = None

        async def send_with_request_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        with bound_contextvars(request_id=request_id):
            try:
                await self.app(scope, receive, send_with_request_id)
            except CancelledError:
                self.logger.info("http.request_cancelled")
                raise
            else:
                route = getattr(scope.get("route"), "path", None)
                if status in (401, 403):
                    self.logger.warning(
                        "auth.request_denied", route=route, status=status
                    )
                self.logger.info(
                    "http.request_completed",
                    method=scope["method"],
                    route=route,
                    status=status,
                    duration_ms=round((perf_counter() - started) * 1000, 2),
                )
