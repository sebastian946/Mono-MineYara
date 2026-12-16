"""Caps the size of request bodies before anything reads them.

FastAPI parses a multipart form (spooling files to disk) and a JSON body (into memory) before
it runs any dependency, login included, so without this anyone could send gigabytes. The
middleware refuses a declared Content-Length over the limit at once, and stops a body sent
without one as soon as it grows past the limit.
"""

from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class BodyTooLarge(HTTPException):
    """An HTTPException so FastAPI's body parsing re-raises it instead of answering 400."""

    def __init__(self) -> None:
        super().__init__(status_code=413, detail="Request body too large")


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp, default_max_bytes: int, max_bytes_by_path: dict[str, int]):
        self.app = app
        self.default_max_bytes = default_max_bytes
        self.max_bytes_by_path = max_bytes_by_path

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        max_bytes = self.max_bytes_by_path.get(scope["path"].rstrip("/"), self.default_max_bytes)

        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None:
            try:
                too_large = int(declared) > max_bytes
            except ValueError:
                await JSONResponse({"detail": "Invalid Content-Length"}, status_code=400)(scope, receive, send)
                return
            if too_large:
                await JSONResponse({"detail": "Request body too large"}, status_code=413)(scope, receive, send)
                return

        received = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > max_bytes:
                    raise BodyTooLarge()
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except BodyTooLarge:
            if not response_started:
                await JSONResponse({"detail": "Request body too large"}, status_code=413)(scope, receive, send)
