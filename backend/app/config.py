import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "ipl_auction.db"

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{DEFAULT_DB_PATH.as_posix()}",
)

# Comma-separated allowed CORS origins for local dev & deployments
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "https://ipl.sreedevss.in,http://localhost:8180,http://127.0.0.1:8180,http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

MAX_HUMAN_PLAYERS = 8
DEFAULT_BID_TIMER_SECONDS = 12
DEFAULT_RTM_TIMER_SECONDS = 12
