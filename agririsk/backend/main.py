"""AgriRisk AI FastAPI Backend Application.

Actuarial & Climate Risk Survival Analysis API under El Niño Weather Anomalies.
Loads trained survival models once during startup lifespan.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.api.auth import auth_router
from backend.api.routes import router
from backend.config import settings
from backend.ml.scenarios import load_trained_cox_model


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load model artifacts and initialize database tables at startup."""
    try:
        from backend.pricing.db import init_db

        init_db()
    except Exception as exc:
        print(f"Warning: Database initialization error: {exc}")

    try:
        cph, metadata = load_trained_cox_model()
        app.state.cox_model = cph
        app.state.model_metadata = metadata
    except Exception as exc:
        app.state.cox_model = None
        app.state.model_metadata = None
        app.state.model_load_error = str(exc)
    yield


app = FastAPI(
    title="AgriRisk AI API",
    description="Actuarial & Climate Risk Survival Analysis API under El Niño Weather Anomalies",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Consistent error handling format
@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        headers=exc.headers,
        content={
            "error": {
                "code": f"HTTP_{exc.status_code}",
                "message": exc.detail,
                "details": None,
            }
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Input validation failed. Please check the request parameters.",
                "details": exc.errors(),
            }
        },
    )


class HealthResponse(BaseModel):
    status: str
    version: str
    data_source_note: str


@app.get("/health", response_model=HealthResponse, tags=["Health"])
def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=settings.APP_VERSION,
        data_source_note=(
            "Simulated data: PMFBY claim-level data is synthetic/simulated from documented "
            "data-generating processes. Climate indices (ONI, rainfall) are real/external."
        ),
    )


# Mount routes at root and with /api prefix for proxy compatibility
app.include_router(auth_router)
app.include_router(auth_router, prefix="/api")
app.include_router(router, tags=["Risk & Actuarial Intelligence"])
app.include_router(router, prefix="/api", tags=["API Proxied"])
