
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.custody_routes import router as custody_router
from app.api.evidence_routes import router as evidence_router
from app.api.ledger_routes import router as ledger_router
from app.api.merkle_routes import router as merkle_router
from app.api.reports_routes import router as reports_router
from app.api.verification_routes import router as verification_router
from app.api.anchoring_routes import router as anchoring_router

from app.config.settings import settings
from app.database.init_db import init_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)


# Register API routers
app.include_router(evidence_router, prefix=settings.API_V1_PREFIX)
app.include_router(custody_router, prefix=settings.API_V1_PREFIX)
app.include_router(ledger_router, prefix=settings.API_V1_PREFIX)
app.include_router(merkle_router, prefix=settings.API_V1_PREFIX)
app.include_router(verification_router, prefix=settings.API_V1_PREFIX)
app.include_router(reports_router, prefix=settings.API_V1_PREFIX)
app.include_router(anchoring_router, prefix=settings.API_V1_PREFIX)


# Root endpoint
@app.get("/")
def home():
    return {
        "message": "Welcome to ForenSight Blockchain API",
        "status": "running",
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/health"
    }


# Health check endpoint
@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION
    }
