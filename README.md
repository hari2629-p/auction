# IPL Historical Auction Simulator — MVP

A full-stack multiplayer historical IPL Auction Simulator covering **IPL 2008–2026**, with **2007** accurately represented as a pre-IPL setup entry.

## Key Features

- **Authoritative FastAPI + WebSocket Backend**: All bidding, increments, purse deductions, squad limits, overseas caps, RTM decisions, and player allocations are enforced server-side.
- **1–8 Human Multiplayer + Automatic AI Fill**: Create rooms with unique 6-character codes, prevent duplicate franchise claims, enforce a max of 8 humans, and let AI automatically occupy all remaining franchise slots.
- **Disconnect Recovery & Temporary AI Takeover**: Session tokens let dropped players reconnect seamlessly; while disconnected during a live auction, AI temporarily manages their franchise.
- **Bot Auctioneer (Auto-Hammer & Manual Hammer)**:
  - **Bot Auto-Hammer**: Calls *"Going once..."* → *"Going twice! Last call!"* and closes the lot when the countdown ends.
  - **Manual Hammer**: Holds the lot at `HOLD` once the timer hits `0.0s` until the Host explicitly clicks **Drop Hammer** (switchable live during the auction).
- **Dynamic, Non-Escalating AI Bidding**:
  - 6 personalities (`Aggressive`, `Economical`, `Balanced`, `Star Collector`, `Bowling Specialist`, `Batting Specialist`) and 3 difficulty levels (`Easy`, `Medium`, `Hard`).
  - Uses per-slot budget pacing, role-need drop-offs, and selective lot interest so AI franchises never mindlessly escalate every lot.
  - Lots are dynamically shuffled within Marquee, Mid-Tier, and Uncapped pools per room.
- **Live Scouting, Market Forecasts & Predictions**:
  - Every new lot displays verified corresponding-season scouting stats, **Squad Fit**, **Market Forecast** price range, **Likely Suitors**, and a **🎯 Your Call** prediction mini-game (`Bargain`, `Fair`, `Bidding War`, `Unsold`) with streak tracking.
  - Broadcast **SOLD!** / **UNSOLD** popup overlays and optional Web Audio API sound cues.
- **Season-Accurate Historical Rules**:
  - **2007**: Dedicated Pre-IPL informational timeline (not playable).
  - **2008** (`verified_playable`): Inaugural USD `$5.0M` purse, 8 original franchises (incl. Deccan Chargers), no RTM, verified 2008 stats.
  - **2016** (`verified_playable`): `₹66 Cr` purse, RPS & Gujarat Lions replacing CSK & RR via Dec 2015 draft picks, no RTM, 41 verified players with 2016 stats.
  - **2018** (`verified_playable`): Mega Auction `₹80 Cr` purse, CSK & RR return, **142 verified players** (18 official Jan 2018 retentions, 19 classic RTM buys, 99 auction buys, 6 marquee unsold, 47 verified 2018 stat lines).
  - **2025** (`verified_playable`): 10-team Mega Auction `₹120 Cr` purse, official retentions, **updated RTM with one final counter-bid raise**, Impact Player recommendation, 31 verified players with 2025 stats.
  - **Other seasons (2009–2015, 2017, 2019–2024, 2026)**: Historical franchise lists, purses, and rules verified; player pools marked **`metadata_only` (incomplete)** until imported rather than fabricating stats.
- **Historical Performance Evaluation Engine**:
  - Configurable weights (**65% actual corresponding-season performance**, **25% squad balance**, **10% squad depth**).
  - Missing statistics (`null`) are **never coerced to zero**; they are flagged as `Unrated`.
  - Selects Best Playing XI respecting `max_overseas_in_xi = 4` (plus Impact Sub for 2023+), weakness analysis, Recharts comparisons (`Component Scores` and `Spend vs Total Score`), and awards.

## Project Structure

```
backend/
  app/
    api/          # REST & WebSocket routes (seasons, rooms, results, history, ws)
    data/         # Historical season catalog (2007-2026), verified datasets, seeder
    db/           # SQLAlchemy 2.0 relational schema (14 required tables)
    schemas/      # Pydantic v2 schemas
    services/     # rule_engine, evaluation_engine, ai_engine, auction_engine, multiplayer
  scripts/
    import_ipl_2018_csvs.py  # Validates & imports data/ipl_2018/*.csv + generates report
    import_season_data.py    # Generic JSON historical season importer
    scrape_ipl_wiki.py       # Wikipedia IPL personnel table scraper -> JSON
  tests/
    test_auction_mvp.py      # Pytest suite (isolated temp DB)
data/
  ipl_2018/                  # Complete verified IPL 2018 CSVs + validation report
frontend/
  src/
    components/   # Navbar, PlayerAvatar
    lib/          # formatters, Web Audio sound effects
    pages/        # Landing, SeasonSelect, LobbyBrowser, LobbyRoom, Retentions,
                  # AuctionRoom, Squad, Results, History
```

## Quick Start

### Option A: Windows One-Click Script
```powershell
.\start.ps1
```

### Option B: Manual Startup

#### 1. Backend (Python 3.11+)
```powershell
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```
By default, SQLite (`backend/ipl_auction.db`) is created and seeded automatically on startup.

To use **PostgreSQL**, set `DATABASE_URL` (or run `docker compose up db`):
```powershell
$env:DATABASE_URL="postgresql+psycopg2://ipl:ipl_password@localhost:5432/ipl_auction"
python scripts/import_ipl_2018_csvs.py
python -m uvicorn app.main:app --reload --port 8000
```

#### 2. Frontend (Node 20+)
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

## Data Provenance & Integrity Notice
- Historical rules, franchise participation, purses, and retentions are curated from official IPLT20 announcements, Wikipedia historical records, and verified cricket stat portals (cited per row in `data/ipl_2018/*.csv`).
- Player stats reflect their **exact corresponding IPL season only**. Unverified fields are stored as `null` rather than invented.
- Simulated auction rankings evaluate drafted squads using statistical & balance heuristics and do **not** claim the simulated winner won the actual historical IPL tournament.
