# IPL Historical Auction Simulator — Project Documentation

## 1. Overview

The **IPL Historical Auction Simulator** is an authoritative multiplayer web application that lets up to **8 human players** (with strategic AI franchises filling remaining slots) run historical Indian Premier League (IPL) player auctions across seasons **2007–2026** (with verified playable datasets for **2008**, **2016**, **2018**, and **2025**).

Every auction enforces season-specific rules—purse currency (`INR` Lakhs/Crores or `USD` Thousands/Millions), squad size caps, overseas limits, retentions, Right to Match (RTM) cards, and 2025+ final counter-bid rules—and concludes with a multi-factor, retrospective evaluation using **actual corresponding-season statistics**, reproducible scenario simulations, and a per-franchise season report.

---

## 2. Tech Stack

| Layer | Technologies |
| --- | --- |
| **Backend** | Python, FastAPI, Uvicorn, SQLAlchemy 2.0, Pydantic v2, WebSockets, SQLite / PostgreSQL (`psycopg2-binary`) |
| **Frontend** | React 18, TypeScript 5.6, Vite 6, Tailwind CSS 3.4, Recharts, Lucide React |
| **Testing** | `pytest`, `pytest-asyncio`, `httpx` (FastAPI `TestClient`), `tsc --noEmit` |

---

## 3. Repository Structure

```text
auction/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── routes_results.py     # Results, reweighting, and completed room history
│   │   │   ├── routes_rooms.py       # Room lifecycle, bidding, skip, RTM, pause/resume, finish
│   │   │   ├── routes_seasons.py     # Season catalog and season detail endpoints
│   │   │   └── ws.py                 # WebSocket room synchronization & disconnect AI takeover
│   │   ├── data/
│   │   │   ├── players_2008.py       # Verified 2008 inaugural auction dataset
│   │   │   ├── players_2016.py       # Verified 2016 dataset
│   │   │   ├── players_2018.py       # Verified 2018 pool (222 players, retentions, Cricsheet stats, standings)
│   │   │   ├── players_2025.py       # Verified 2025 mega auction dataset
│   │   │   ├── seasons_catalog.py    # 2007–2026 season metadata, franchises, and auction rules
│   │   │   └── seed.py               # Idempotent DB seeder & lightweight SQLite schema migrations
│   │   ├── db/
│   │   │   ├── database.py           # SQLAlchemy engine & session management
│   │   │   └── models.py             # 14 ORM tables (seasons, teams, players, rooms, bids, purchases, results)
│   │   ├── schemas/
│   │   │   └── api_schemas.py        # Pydantic request/response schemas
│   │   ├── services/
│   │   │   ├── ai_engine.py          # 6 AI personalities, 3 difficulties, valuation & RTM decisions
│   │   │   ├── auction_engine.py     # Authoritative auction state machine, RTM ownership, skip logic
│   │   │   ├── evaluation_engine.py  # Multi-factor scoring, 7 scenario sims, franchise season reports
│   │   │   ├── multiplayer.py        # Room creation/joining, WebSocket manager & async tick loop
│   │   │   └── rule_engine.py        # Purse, reserve, overseas, squad-cap, and RTM validation
│   │   ├── config.py                 # DB URL, CORS origins, player/timer constants
│   │   └── main.py                   # FastAPI app entrypoint & lifespan seeder
│   ├── scripts/
│   │   └── import_2018_data.py       # Automated Wikipedia + Cricsheet scraper/importer for IPL 2018
│   ├── tests/
│   │   ├── test_auction_mvp.py       # Core MVP, rules, RTM, AI, and API integration tests
│   │   └── test_2018_complete.py     # IPL 2018 pool, RTM attribution, skip, scenarios & report tests
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── Navbar.tsx            # Top navigation bar
│   │   │   └── PlayerAvatar.tsx      # Player avatar / initials badge
│   │   ├── lib/
│   │   │   ├── format.ts             # Currency formatting (₹ Lakhs/Cr, $K/$M) & role badges
│   │   │   └── sound.ts              # Auction sound effects
│   │   ├── pages/
│   │   │   ├── LandingPage.tsx       # Home landing view
│   │   │   ├── SeasonSelectPage.tsx  # Historical season selector (2007–2026)
│   │   │   ├── LobbyBrowserPage.tsx  # Browse/create/join rooms
│   │   │   ├── LobbyRoomPage.tsx     # Franchise selection, AI config & ready-up
│   │   │   ├── RetentionsPage.tsx    # Historical retentions & draft picks viewer
│   │   │   ├── AuctionRoomPage.tsx   # Live auction room (bid, skip, RTM, host controls, lot board)
│   │   │   ├── SquadPage.tsx         # Franchise squad breakdown
│   │   │   ├── ResultsPage.tsx       # Rankings, metric guide, scenarios, season reports & standings
│   │   │   └── HistoryPage.tsx       # Completed auction history
│   │   ├── api.ts                    # REST & WebSocket client
│   │   ├── App.tsx                   # Top-level state & WebSocket subscription
│   │   └── types.ts                  # TypeScript interfaces
│   ├── package.json
│   └── vite.config.ts
├── docker-compose.yml
├── README.md
└── start.ps1
```

---

## 4. Database Schema

Defined in `backend/app/db/models.py` across 14 tables:
- **Historical & Reference Data:** `seasons`, `teams`, `season_teams`, `players`, `season_players`, `player_stats`, `auction_rules`, `retentions`
- **Multiplayer & Live State:** `auction_rooms`, `auction_participants`, `auction_teams`, `bids`, `auction_purchases`, `auction_results`

Key invariants enforced at both the database and application layers:
- `uq_purchase_room_player` prevents any player from being purchased twice in the same room.
- `AuctionPurchase` tracks `auction_team_id` (final owner), `highest_bidding_team_id` (original high bidder), and `rtm_claiming_team_id` (RTM claimer) separately.
- Missing historical stats are stored as `NULL` with `stats_available=False` and are never coerced to `0`.

---

## 5. Auction Engine & Rules

### Room & Lobby
- Up to `MAX_HUMAN_PLAYERS = 8` human participants per room; remaining franchises are controlled by AI.
- Supports `historical` or `scaled` purse modes, `auto` (Bot Auto-Close) or `manual` (Host Hammer) modes, and `easy` / `medium` / `hard` AI difficulties.
- Disconnected human players are temporarily managed by AI (`is_disconnected_ai_takeover`) and automatically reclaim control on WebSocket reconnect.

### Bidding, Skip Player & AI Behaviour
- **Minimum Squad Target:** `effective_min_squad = 15`, `effective_max_squad = max(15, rule.max_squad_size)`. Purse reserve checks prevent teams from spending funds needed to fill remaining minimum slots.
- **Skip Player (`POST /api/rooms/{code}/skip`):**
  - Any human participant can skip the current player independently without affecting other human bidders.
  - When all active human participants skip, the player is **not** marked unsold immediately; AI franchises evaluate their purse, role needs, overseas cap, and valuation to bid or pass. If no AI bids, the lot closes as `UNSOLD` and returns in Accelerated Round 2.
- **AI Personalities:** 6 distinct profiles (`balanced`, `aggressive`, `economical`, `star_collector`, `bowling_specialist`, `batting_specialist`) calibrated so AI teams sit out covered roles and leave room for competitive human bidding.

### Right to Match (RTM)
- **Classic RTM (e.g., 2018):** When bidding closes, if the player's previous franchise has RTM cards, purse, and squad capacity, `rtm_pending` opens. Exercising RTM transfers final ownership (`auction_team_id`, `final_winner_auction_team_id`, `current_bidder_auction_team_id`, `rtm_claiming_team_id`) and purse deduction to the RTM-claiming team while preserving `highest_bidding_team_id` for transparency.
- **Updated RTM (2025+):** After an initial RTM match (`rtm_counter`), the highest bidder gets one final counter-bid raise before the RTM team makes a final match/decline decision (`rtm_final_match`).

### Host-Only Ending
- Exhausting the player pool pauses the room in `lot_phase = "pool_exhausted"` instead of auto-completing.
- Ending the auction requires the host to confirm in the **End Auction** modal (and passes `force=True` if any franchise has fewer than 15 players).

---

## 6. Data-Import Pipeline (IPL 2018)

`backend/scripts/import_2018_data.py` builds `backend/app/data/players_2018.py` from verified primary sources:
- **Wikipedia (`List_of_2018_Indian_Premier_League_personnel_changes`):** 18 retained players, 169 sold players (with set numbers, reserve prices, roles, `[RTM]` markers, and previous teams), and 11 replacement players.
- **Verified Unsold Pool:** 24 notable unsold players from the 2018 mega-auction with verified base prices and nationalities.
- **Cricsheet (`ipl_male_json.zip`):** Ball-by-ball aggregation across all **60 IPL 2018 matches** producing verified batting, bowling, and fielding statistics for **129** active players (93 non-playing/unsold players remain `stats_available=False`).
- **Official 2018 Standings (`2018_Indian_Premier_League`):** Stored separately in `ACTUAL_SEASON_2018` so real-world tournament results are never mixed with simulated projections.

---

## 7. Evaluation Engine, Scenarios & Season Reports

Implemented in `backend/app/services/evaluation_engine.py`:
- **Sample-Size Reliability:** Player scores are damped by appearance count (`0.45 + 0.55 * min(1.0, matches / 10.0)`) so single-match cameos do not outrank consistent full-season performers.
- **Multi-Factor Scoring:**
  - **Performance (default 50%):** Best legal Playing XI rating scaled by XI completeness (`0.35 + 0.65 * min(1.0, len(xi) / 11.0)`).
  - **Balance (default 30%):** 10-point role coverage (openers, middle order, finishers, wicketkeeping, powerplay/death bowling, spin, all-rounders, bowling volume, overseas cap).
  - **Depth (default 20%):** Bench size and backup role coverage toward the 15-player target.
  - **Auction Efficiency (20% holistic blend):** Evaluates *only* auction and RTM purchases on value-for-money and role gaps filled beyond the retained core.
- **7 Controlled Scenario Simulations:** `average`, `best_case`, `injury_availability`, `poor_form`, `balanced_squad`, `bowling_dominant`, and `batting_dominant`, using a recorded deterministic random seed (`{room_code}:{year}:{purchases}`).
- **Franchise Season Report:** Per-team breakdown covering **Team Overview**, **Team Composition**, **Auction Performance** (best buy, best value, biggest bargain, overpriced buy, best RTM, alternatives), and **Season Performance** (actual historical record vs. simulated squad projections).

---

## 8. API & WebSocket Endpoints

### REST Endpoints
- `GET /api/health` — Service health check
- `GET /api/seasons` & `GET /api/seasons/{year}` — Season catalog and full rules/teams/retentions/pool
- `GET /api/rooms` & `POST /api/rooms` — List or create rooms
- `POST /api/rooms/{code}/join` & `GET /api/rooms/{code}` — Join/reconnect and fetch room state
- `POST /api/rooms/{code}/select-team`, `/ready`, `/config` — Lobby setup
- `POST /api/rooms/{code}/start`, `/pause`, `/resume`, `/close-lot`, `/finish-now` — Host auction controls
- `POST /api/rooms/{code}/bid`, `/skip`, `/rtm`, `/rtm-counter` — Participant bidding & RTM actions
- `GET /api/rooms/{code}/lots` — Full pool status board (`retained`, `sold`, `active`, `unsold`, `upcoming`)
- `GET /api/rooms/{code}/results` & `POST /api/rooms/{code}/results/reweight` — Evaluation, scenarios & reports
- `GET /api/history` — Completed rooms archive

### WebSocket
- `WS /ws/rooms/{code}?token={session_token}` — Real-time room state broadcasts and heartbeat (`ping`/`pong`).

---

## 9. Running & Testing Locally

### Backend
```powershell
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

### Tests & Typechecking
```powershell
# Backend test suite (12 tests)
cd backend
python -m pytest -v

# Frontend TypeScript check
cd frontend
npx tsc --noEmit
```
