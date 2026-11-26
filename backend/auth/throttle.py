"""Per-process throttling of expensive browser operations in the single-worker deployment."""

from collections import deque
from time import monotonic
from starlette.responses import JSONResponse


class RequestLimits:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] == "http" and scope["method"] == "POST":
            if path in {"/api/auth/login", "/api/auth/register"}:
                group, limit = "auth", 40
            elif path.endswith(("/ask", "/mcp/play")) or "/evolution/" in path:
                group, limit = "compute", 90
            else:
                return await self.app(scope, receive, send)
            key = ((scope.get("client") or ("local",))[0], group)
            now = monotonic()
            windows = scope["app"].state.rate_windows
            q = windows.setdefault(key, deque())
            while q and q[0] <= now - 60:
                q.popleft()
            if len(q) >= limit:
                return await JSONResponse(
                    {"detail": "Rate limit reached. Retry in one minute."},
                    429,
                    headers={"Retry-After": "60"},
                )(scope, receive, send)
            q.append(now)
            windows.move_to_end(key)
            if len(windows) > 4096:
                windows.popitem(last=False)
        await self.app(scope, receive, send)
