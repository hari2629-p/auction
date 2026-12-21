from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes_results import router as results_router
from app.api.routes_rooms import router as rooms_router
from app.api.routes_seasons import router as seasons_router
from app.api.ws import router as ws_router
from app.config import CORS_ORIGINS
from app.data.seed import init_db, seed_all
from app.db.database import SessionLocal


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_all(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="IPL Historical Auction Simulator API",
    version="0.1.0",
    description="Authoritative multiplayer backend for historical IPL auctions (2008–2026 + 2007 pre-IPL setup).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(seasons_router)
app.include_router(rooms_router)
app.include_router(results_router)
app.include_router(ws_router)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "ipl-auction-simulator"}
