from time import perf_counter

from prometheus_client import CONTENT_TYPE_LATEST, Histogram, generate_latest
from starlette.responses import Response

request_duration = Histogram(
    "eventops_http_request_duration_seconds",
    "Time spent serving API requests",
    ("method", "route", "status"),
)


def install_metrics(app):
    @app.middleware("http")
    async def track_request(request, call_next):
        started = perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = getattr(request.scope.get("route"), "path", "")
            if route.startswith("/api/"):
                request_duration.labels(request.method, route, str(status)).observe(
                    perf_counter() - started
                )

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})
