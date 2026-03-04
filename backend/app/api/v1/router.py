"""
API v1 router — mounts all endpoint routers under /api/v1.
"""
from fastapi import APIRouter

from app.api.v1.endpoints import (
    agencies,
    analytics,
    appeals,
    chat,
    claims,
    ingestion,
)

api_router = APIRouter()

api_router.include_router(
    agencies.router,
    prefix="/agencies",
    tags=["agencies"],
)

api_router.include_router(
    claims.router,
    prefix="/claims",
    tags=["claims"],
)

api_router.include_router(
    ingestion.router,
    prefix="/ingest",
    tags=["ingestion"],
)

api_router.include_router(
    appeals.router,
    prefix="/appeals",
    tags=["appeals"],
)

api_router.include_router(
    analytics.router,
    prefix="/analytics",
    tags=["analytics"],
)

api_router.include_router(
    chat.router,
    prefix="/chat",
    tags=["chat"],
)
