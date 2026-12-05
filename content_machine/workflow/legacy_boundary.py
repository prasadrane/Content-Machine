"""Keep unscoped legacy APIs out of hosted creator workspaces."""
import os

from starlette.responses import JSONResponse
from starlette.routing import Match


def iter_routes(routes):
    """Yield concrete routes, expanding FastAPI's included-router wrappers.

    Older FastAPI copies included routes onto the app; newer releases keep one
    wrapper per ``include_router`` call that has no ``path`` of its own. Expand
    those so path checks see every registered endpoint on either version.
    """
    for route in routes:
        expand = getattr(route, 'effective_route_contexts', None)
        if not hasattr(route, 'path') and callable(expand):
            yield from iter_routes(expand())
        else:
            yield route


class LegacyBoundaryMiddleware:
    """Reject legacy API paths before executing their route or dependencies."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'http':
            path = scope.get('path', '')
            hosted = 'VERCEL' in os.environ or os.environ.get(
                'CONTENT_MACHINE_DEPLOYMENT_MODE', ''
            ).strip().lower() == 'hosted'
            api = path == '/api' or path.startswith('/api/')
            workflow = path == '/api/workflow' or path.startswith('/api/workflow/')
            public = path in {'/api/health', '/api/meta'} and scope.get('method') in {'GET', 'HEAD'}
            if hosted and api and not workflow and not public:
                # Match registrations, not the SPA catch-all. Method mismatches
                # still identify a private legacy route and must fail before
                # body parsing, dependencies, storage or provider invocation.
                registered = any(
                    getattr(route, 'path', '').startswith('/api/')
                    and route.matches(scope)[0] != Match.NONE
                    for route in iter_routes(getattr(scope.get('app'), 'routes', ()))
                )
                response = JSONResponse(
                    status_code=410 if registered else 404,
                    content={'code': 'legacy_unavailable',
                             'detail': 'This legacy feature is unavailable in hosted workspaces.'}
                    if registered else {'detail': 'Not Found'},
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
