# IPL Historical Auction Simulator — MVP

A functional, multiplayer historical IPL Auction Simulator covering **IPL 2008–2026**, with **2007** accurately represented as a pre-IPL setup entry.

## Key Features

- **Authoritative FastAPI + WebSocket Backend**: All bidding, increments, purse deductions, squad limits, overseas caps, RTM decisions, and player allocations are enforced server-side.
- **1–8 Human Multiplayer + Automatic AI Fill**: Create rooms with unique 6-character codes, prevent duplicate franchise claims, enforce a max of 8 humans, and let AI automatically occupy all remaining franchise slots (works for 1+9, 2+8, ..., 8+2 in 10-team seasons or 1+7..8+0 in 8-team seasons).
- **Disconnect Recovery & Temporary AI Takeover**: Session tokens let dropped players reconnect seamlessly; while disconnected during a live auction, AI temporarily manages their franchise.
- **Season-Accurate Historical Rules**:
  - **2007**: Dedicated Pre-IPL informational timeline (not playable).
  - **2008** (`verified_playable`): Inaugural USD `$5.0M` purse, 8 original franchises (incl. Deccan Chargers), no RTM.
  - **2016** (`verified_playable`): `₹66 Cr` purse, RPS & Gujarat Lions replacing CSK & RR via Dec 2015 draft picks, no RTM, exact 2016 stats (Kohli 973 runs, Warner 848, Bhuvneshwar 23 wkts, etc.).
  - **2018** (`verified_playable`): Mega Auction `₹80 Cr` purse, CSK & RR return, official Jan 2018 retentions, **classic Right to Match (RTM)** cards, exact 2018 stats.
  - **2025** (`verified_playable`): 10-team Mega Auction `₹120 Cr` purse, official 2025 retentions, **updated RTM with one final counter-bid raise**, Impact Player recommendation.
  - **Other seasons (2009–2015, 2017, 2019–2024, 2026)**: Historical franchise lists, purses, and rules verified; player pools marked **`metadata_only` (incomplete)** until imported via the pipeline rather than fabricating stats.
- **6 Strategic AI Personalities**: Aggressive, Economical, Balanced, Star Collector, Bowling Specialist, Batting Specialist — with Easy / Medium / Hard difficulty and mandatory purse-reserve math.
- **Historical Performance Evaluation Engine**:
  - Default configurable weights: **65% actual corresponding-season performance**, **25% squad balance**, **10% squad depth**.
  - Missing statistics (`null`) are **never coerced to zero**; they are flagged as unrated.
  - Selects Best Playing XI respecting `max_overseas_in_xi = 4` (plus Impact Sub for 2023+), weakness analysis, Recharts comparisons, awards, and clear distinction between Best Auction Squad, Best Projected XI, and Best Historical Stat Avg.

## Project Structure

```
backend/
  app/
    api/          # REST & WebSocket routes (seasons, rooms, results, history, ws)
    data/         # Historical season catalog (2007-2026) & verified datasets + seeder
    db/           # SQLAlchemy 2.0 relational schema (14 required tables)
    schemas/      # Pydantic v2 schemas
    services/     # rule_engine, evaluation_engine, ai_engine, auction_engine, multiplayer
  scripts/
    import_season_data.py   # Extensible JSON historical season importer
  tests/
    test_auction_mvp.py     # Pytest suite verifying all MVP acceptance criteria
frontend/
  src/
    components/   # Navbar, PlayerAvatar
    pages/        # Landing, SeasonSelect, LobbyBrowser, LobbyRoom, Retentions,
                  # AuctionRoom, Squad, Results, History
```

## Quick Start (Local)

### 1. Backend (Python 3.11+)
```powershell
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
By default, SQLite (`backend/ipl_auction.db`) is created and seeded automatically on startup with all 14 relational tables, foreign keys, and unique constraints.

To use **PostgreSQL**, set `DATABASE_URL` (or run `docker compose up db`):
```powershell
$env:DATABASE_URL="postgresql+psycopg2://ipl:ipl_password@localhost:5432/ipl_auction"
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (Node 20+)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api` and `/ws` directly to `http://127.0.0.1:8000`.

## Running Tests
```powershell
python -m pytest backend/tests/test_auction_mvp.py -v
```

## Importing Additional Historical Seasons
To expand coverage to any metadata-only season (e.g., 2022, 2024, 2026):
```powershell
python backend/scripts/import_season_data.py --file path/to/season_2022.json
```
See the docstring at the top of `backend/scripts/import_season_data.py` for the expected JSON schema and provenance fields.

## Data Provenance & Integrity Notice
- Historical rules, franchise participation, purses, and retentions are curated from official IPLT20 announcements and Wikipedia historical records.
- Player stats included in the verified playable seasons reflect their **exact corresponding IPL season only**. Unverified fields are stored as `null` rather than invented.
- Simulated auction rankings evaluate drafted squads using statistical & balance heuristics and do **not** claim the simulated winner won the actual historical IPL tournament.
