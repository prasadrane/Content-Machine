"""In-memory per-IP POST rate limit (shared quota guard)."""

from __future__ import annotations

import re
import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse


# A run advances one step per request and is capped by its own daily limit.
_AGENT_STEP = re.compile(r"^/api/workflow/agent/runs/[^/]+/advance/?$")


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Token window: at most `limit_per_min` POST /api/* requests per IP per 60s.

    Agent steps are counted apart, at `agent_steps_per_min`, so a run cannot block saving.
    """

    def __init__(self, app, limit_per_min: int = 10, agent_steps_per_min: int = 30):
        super().__init__(app)
        self.limit_per_min = limit_per_min
        self.agent_steps_per_min = agent_steps_per_min
        self._hits: dict[tuple[str, bool], list[float]] = {}

    async def dispatch(self, request: Request, call_next):
        if request.method == "POST" and request.url.path.startswith("/api/"):
            step = bool(_AGENT_STEP.match(request.url.path))
            limit = self.agent_steps_per_min if step else self.limit_per_min
            key = (request.client.host if request.client else "unknown", step)
            now = time.time()
            window = [t for t in self._hits.get(key, []) if now - t < 60.0]
            if len(window) >= limit:
                return JSONResponse(
                    {"detail": "Request rate limit reached. Try again in a minute."},
                    status_code=429,
                )
            window.append(now)
            self._hits[key] = window
        return await call_next(request)
