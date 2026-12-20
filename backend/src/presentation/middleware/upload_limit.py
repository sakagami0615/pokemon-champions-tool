from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class UploadSizeLimitMiddleware:
    """Enforces request body size limits before multipart parsing on target routes."""

    def __init__(
        self,
        app: ASGIApp,
        path: str,
        max_bytes: int,
        detail: str,
        methods: frozenset[str] = frozenset({"POST"}),
    ) -> None:
        self.app = app
        self.path = path.rstrip("/")
        self.max_bytes = max_bytes
        self.detail = detail
        self.methods = methods

    def _matches(self, scope: Scope) -> bool:
        if scope["type"] != "http":
            return False
        if scope.get("method") not in self.methods:
            return False
        return scope.get("path", "").rstrip("/") == self.path

    def _parse_content_length(self, scope: Scope) -> int | None:
        lengths: list[int] = []
        for name, value in scope.get("headers", ()):
            if name.lower() == b"content-length":
                try:
                    parsed = int(value.decode("ascii").strip())
                except (UnicodeDecodeError, ValueError) as exc:
                    raise StarletteHTTPException(
                        status_code=400,
                        detail="不正な Content-Length ヘッダです。",
                    ) from exc
                if parsed < 0:
                    raise StarletteHTTPException(
                        status_code=400,
                        detail="不正な Content-Length ヘッダです。",
                    )
                lengths.append(parsed)
        if not lengths:
            return None
        if len(set(lengths)) > 1:
            raise StarletteHTTPException(
                status_code=400,
                detail="不正な Content-Length ヘッダです。",
            )
        return lengths[0]

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not self._matches(scope):
            await self.app(scope, receive, send)
            return

        try:
            content_length = self._parse_content_length(scope)
        except StarletteHTTPException as exc:
            response = JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
            await response(scope, receive, send)
            return

        if content_length is not None and content_length > self.max_bytes:
            response = JSONResponse({"detail": self.detail}, status_code=413)
            await response(scope, receive, send)
            return

        received_bytes = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                body = message.get("body", b"")
                received_bytes += len(body)
                if received_bytes > self.max_bytes:
                    raise StarletteHTTPException(status_code=413, detail=self.detail)
            return message

        async def tracked_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except StarletteHTTPException as exc:
            if response_started:
                raise
            response = JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
            await response(scope, receive, send)
