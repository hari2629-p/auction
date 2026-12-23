from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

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


FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="frontend_assets")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path == "api" or full_path.startswith("api/") or full_path.startswith("ws/"):
        raise HTTPException(status_code=404, detail="Not Found")
    if not FRONTEND_DIST.is_dir():
        raise HTTPException(status_code=404, detail="Frontend build not found. Run 'npm run build' in frontend/.")
    dist_root = FRONTEND_DIST.resolve()
    if full_path:
        candidate = (dist_root / full_path).resolve()
        if str(candidate).startswith(str(dist_root)) and candidate.is_file():
            return FileResponse(str(candidate))
    index_file = dist_root / "index.html"
    if not index_file.is_file():
        raise HTTPException(status_code=404, detail="Frontend index.html not found.")
    return FileResponse(str(index_file))
