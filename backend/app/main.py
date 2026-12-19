import logging
from secrets import compare_digest

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import DBAPIError

from app.config import Settings, settings
from app.routers import measurements, predict, towers

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)
# HTTP wire metadata can include provider tokens or exact query coordinates.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


def create_app(config: Settings = settings) -> FastAPI:
    app = FastAPI(
        title="Signal Lens API",
        description="Conditional link estimates from imported regional map data. Not measured signal or a coverage guarantee.",
        version="0.2.0",
    )
    app.include_router(predict.router)
    app.include_router(towers.router)

    token = config.private_measurement_token()
    if token is not None:
        bearer = HTTPBearer(auto_error=False)

        def require_measurement_access(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
            presented = credentials.credentials if credentials else ""
            if not (32 <= len(presented) <= 128 and compare_digest(presented.encode("utf-8"), token)):
                raise HTTPException(401, "Private measurement authorization required.",
                                    headers={"WWW-Authenticate": "Bearer"})

        app.include_router(measurements.router, dependencies=[Depends(require_measurement_access)])
    elif config.measurements_enabled:
        log.warning("Measurement storage disabled: a valid separate bearer token is required.")

    @app.middleware("http")
    async def privacy_headers(request: Request, call_next):
        response = await call_next(request)
        # Coordinates and research rows should not be cached or sent as a referrer.
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _error: RequestValidationError):
        # Framework defaults echo rejected coordinates/body input and may fail
        # to encode NaN/Infinity. The contract is a clean, non-reflecting 422.
        return JSONResponse(status_code=422, content={"detail": "Invalid request parameters."})

    @app.exception_handler(DBAPIError)
    async def unavailable_storage(_request: Request, _error: DBAPIError):
        log.warning("Regional data storage unavailable.")
        return JSONResponse(status_code=503, content={"detail": "Regional data storage unavailable."})

    @app.get("/health")
    def health():
        """Keyless process liveness only; does not establish data readiness."""
        return {"status": "ok"}

    return app


app = create_app()
