from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.api.v1.router import api_router
from app.api.v1.endpoints.monitoring import router as monitoring_router
from app.api.middleware.tenant_middleware import TenantMiddleware
from app.infrastructure.persistence.postgres.connection import engine
from app.infrastructure.persistence.postgres.models.base import Base
from app.infrastructure.persistence.postgres.models import user_model, organization_model, refresh_token_model, github_models, engineering_event_model, organization_integration_model


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Initialize Database tables (In production, use Alembic)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    from app.infrastructure.persistence.neo4j.connection import Neo4jConnectionManager
    driver = Neo4jConnectionManager.get_driver()
    await driver.verify_connectivity()
    from app.infrastructure.persistence.neo4j.schema import init_neo4j_schema
    async with driver.session() as graph_session:
        await init_neo4j_schema(graph_session)
    yield
    # Shutdown: Dispose DB connection pool
    await engine.dispose()
    from app.infrastructure.persistence.neo4j.connection import Neo4jConnectionManager
    await Neo4jConnectionManager.close_driver()


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# CORS Setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Tenant Context Middleware
app.add_middleware(TenantMiddleware)

# Root Monitoring & Observability Endpoints (/healthz, /health/readiness, /metrics)
app.include_router(monitoring_router)

# Include API Router
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get("/health", tags=["Health"])
async def health_check():
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
