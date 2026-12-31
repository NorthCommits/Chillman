import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from app.api.chat import router as chat_router
from app.api.playground import router as playground_router
from app.api.users import router as users_router
from app.core.errors import ChilmanError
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
    async def log_request(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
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

    @app.exception_handler(ChilmanError)
    async def chilman_error(request: Request, exc: ChilmanError) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "missing")
        safe_log(
            _logger,
            logging.WARNING,
            "chilman_error",
            LogFields(
                request_id=request_id,
                route=_route_template(request),
                status=exc.status_code,
                exception_class=type(exc).__name__,
                provider_error_code=exc.provider_error_code,
            ),
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": "proxy_error", "reason": exc.reason, "request_id": request_id},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "missing")
        safe_log(
            _logger,
            logging.WARNING,
            "validation_failed",
            LogFields(
                request_id=request_id,
                route=_route_template(request),
                status=422,
            ),
        )
        return JSONResponse(
            status_code=422,
            content={"error": "bad_request", "request_id": request_id},
        )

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

    app.include_router(chat_router)
    app.include_router(playground_router)
    app.include_router(users_router)

    return app
