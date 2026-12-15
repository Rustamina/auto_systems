from time import perf_counter

from fastapi import Request
from prometheus_client import Counter, Gauge, Histogram

DATABASE_UP = Gauge(
    "converter_database_up", "Whether the latest health check could read the conversions table."
)
REQUESTS = Counter(
    "converter_requests_total", "Requests to conversion endpoints.", ["method", "route", "status"]
)
DURATION = Histogram(
    "converter_request_duration_seconds",
    "Time to process conversion requests.",
    ["method", "route"],
    buckets=(0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)


async def observe_conversion(request: Request, call_next):
    started = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        # Use the route template so individual calculation IDs never become labels.
        route = getattr(request.scope.get("route"), "path", "")
        if route in ("/conversions", "/conversions/{conversion_id}") and request.method in ("GET", "POST"):
            REQUESTS.labels(request.method, route, f"{status // 100}xx").inc()
            DURATION.labels(request.method, route).observe(perf_counter() - started)
