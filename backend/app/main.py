"""TREZORA AI FastAPI Entrypoint."""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.agentic_routes import router as agentic_router
from app.api.treasury_routes import router as treasury_router
from app.core.config import get_settings
from app.database.init_db import create_tables, seed_database
from app.database.session import SessionLocal

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_tables()
    db = SessionLocal()
    try:
        seed_database(db, force_reset=False)
    finally:
        db.close()
    yield


app = FastAPI(
    title="TREZORA AI API",
    description="Autonomous Intelligence for Global Treasury — Corporate Treasury Intelligence & Multi-Agent Optimization Backend (Synthetic Demonstration Prototype).",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(treasury_router, prefix="/api")
app.include_router(agentic_router, prefix="/api")


@app.get("/")
def root():
    return {
        "product": "TREZORA AI",
        "tagline": "Autonomous Intelligence for Global Treasury.",
        "docs": "/docs",
        "health": "/api/health",
        "synthetic_demo_mode": True,
    }
