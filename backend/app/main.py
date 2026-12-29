import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from mangum import Mangum

from app.core.logging import LogFields, configure_logging, safe_log
from app.core.settings import get_settings

_logger = logging.getLogger("chilman")


def _route_template(request: Request) -> str:
    route = request.scope.get("route")
    return getattr(route, "path", None) or "unmatched"


def create_app() -> FastAPI:
    configure_logging(get_settings())
    app = FastAPI(title="Chilman proxy")

    @app.middleware("http")
    async def log_request(request: Request, call_next):
        request_id = uuid.uuid4().hex[:16]
        request.state.request_id = request_id
        started = time.monotonic()
        response = await call_next(request)
        duration_ms = int((time.monotonic() - started) * 1000)
        safe_log(
            _logger,
            logging.INFO,
            "request_completed",
            LogFields(
                request_id=request_id,
                route=_route_template(request),
                status=response.status_code,
                duration_ms=duration_ms,
            ),
        )
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "missing")
        safe_log(
            _logger,
            logging.ERROR,
            "unhandled_exception",
            LogFields(
                request_id=request_id,
                route=_route_template(request),
                status=500,
                exception_class=type(exc).__name__,
            ),
        )
        return JSONResponse(
            status_code=500,
            content={"error": "internal_error", "request_id": request_id},
        )

    @app.get("/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


handler = Mangum(create_app(), lifespan="off")
