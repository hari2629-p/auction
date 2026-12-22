# IPL Historical Auction Simulator — Project Documentation

## 1. Overview

The **IPL Historical Auction Simulator** is an authoritative multiplayer web application that lets up to **8 human players** (with strategic AI franchises filling remaining slots) run historical Indian Premier League (IPL) player auctions across **2007–2026**, with **all 19 IPL seasons (2008–2026)** playable using verified historical datasets and **2007** accurately represented as a pre-IPL setup entry.

The complete gameplay progression follows:
1. **Lobby & Auction Setup** (with dynamic **Auction Manual** and **Skip Entire Auction** unanimous-consent voting)
2. **Live Auction** (IPL-style bid increments, **Skip Player**, **Auto-Skip** toggle, **Demand-Based Accelerated Auction**, classic & 2025+ **RTM** with automatic pass on insufficient purse)
3. **Squad Management Intelligence** (Purse Allocation Doughnut Chart, Safe Bidding Budget, role gap analysis, AI Intelligence Dashboard)
4. **Playing XI Builder & Confirmation** (Manual 11-player lineup + batting order + C/VC/WK/bowlers, **Auto Lineup**, season-specific overseas XI enforcement)
5. **Dynamic Tournament Simulation & Alternate Realities** (`1x / 5x / 10x / 25x / 50x` reproducible runs, match scorecards, player breakthroughs, probability comparison, and **Actual Historical Standings** kept strictly separate)

---

## 2. Tech Stack

| Layer | Technologies |
| --- | --- |
| **Backend** | Python, FastAPI, Uvicorn, SQLAlchemy 2.0, Pydantic v2, WebSockets, SQLite / PostgreSQL (`psycopg2-binary`) |
| **Frontend** | React 18, TypeScript 5.6, Vite 6, Tailwind CSS 3.4, Recharts, Lucide React |
| **Testing** | `pytest` (22 tests), `pytest-asyncio`, `httpx` (FastAPI `TestClient`), `tsc --noEmit` |

---

## 3. Repository Structure

```text
auction/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── routes_results.py     # Results, reweighting, lineups, tournament sim & history
│   │   │   ├── routes_rooms.py       # Room lifecycle, bidding, skip, auto-skip, skip-auction, accelerated, RTM
│   │   │   ├── routes_seasons.py     # Season catalog, /coverage dashboard, and season details
│   │   │   └── ws.py                 # WebSocket room synchronization & disconnect AI takeover
│   │   ├── data/
│   │   │   ├── players_2008.py       # Verified 2008 inaugural auction dataset
│   │   │   ├── players_2016.py       # Verified 2016 dataset
│   │   │   ├── players_2018.py       # Verified 2018 pool (222+ players, retentions, Cricsheet stats, standings)
│   │   │   ├── players_2025.py       # Verified 2025 mega auction dataset
│   │   │   ├── seasons_catalog.py    # 2007–2026 season metadata, franchises, rules, and bid increments
│   │   │   └── seed.py               # Idempotent DB seeder, canonical player resolution & SQLite migrations
│   │   ├── db/
│   │   │   ├── database.py           # SQLAlchemy engine & session management
│   │   │   └── models.py             # 15 ORM tables (incl. player_aliases, rooms, purchases, results)
│   │   ├── schemas/
│   │   │   └── api_schemas.py        # Pydantic v2 request/response schemas
│   │   ├── services/
│   │   │   ├── ai_engine.py          # Surplus-aware AI bidding, 6 personalities, 3 difficulties, AI squad completion
│   │   │   ├── auction_engine.py     # Authoritative state machine, RTM ownership, skip/auto-skip, accelerated mode
│   │   │   ├── evaluation_engine.py  # 4-tier player ratings, multi-factor scoring, 7 scenario sims, season reports
│   │   │   ├── multiplayer.py        # Room creation/joining, WebSocket manager, vote timeout & async tick loop
│   │   │   ├── player_identity.py    # Canonical player IDs, PlayerAlias resolution & duplicate consolidation
│   │   │   ├── rule_engine.py        # Purse, reserve, overseas, squad-cap, IPL increment & RTM eligibility checks
│   │   │   ├── squad_analysis.py     # Shared 10-role analysis, safe bidding budget, role labels & AI intelligence
│   │   │   └── tournament_engine.py  # Playing XI validation, Auto XI, dynamic match sim & Alternate Realities
│   │   ├── config.py                 # DB URL, CORS origins, player/timer constants
│   │   └── main.py                   # FastAPI app entrypoint & lifespan seeder
│   ├── scripts/
│   │   ├── import_2018_data.py       # Automated Wikipedia + Cricsheet scraper/importer for IPL 2018
│   │   └── import_all_seasons.py     # Reusable Cricsheet ingestion pipeline expanding 2008–2026
│   ├── tests/
│   │   ├── test_auction_mvp.py       # Core MVP, rules, RTM, AI, and API integration tests (8 tests)
│   │   ├── test_2018_complete.py     # 2018 pool, RTM attribution, skip, scenarios & report tests (4 tests)
│   │   ├── test_upgrade_features.py  # Skip Entire Auction, randomization, Playing XI & 2018/2025 sims (3 tests)
│   │   ├── test_new_requirements.py  # Canonical identity, accelerated auction, budget & 4-tier ratings (4 tests)
│   │   └── test_gameplay_upgrade.py  # Auto-Skip, RTM purse auto-pass, role labels & 25-seed realities (3 tests)
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── Navbar.tsx            # Top navigation bar (incl. Playing XI link)
│   │   │   └── PlayerAvatar.tsx      # Player avatar / initials badge
│   │   ├── lib/
│   │   │   ├── format.ts             # Currency formatting (₹ Lakhs/Cr, $K/$M) & role badges
│   │   │   └── sound.ts              # Auction sound effects
│   │   ├── pages/
│   │   │   ├── LandingPage.tsx       # Home landing view
│   │   │   ├── SeasonSelectPage.tsx  # Historical season selector + Data Availability Dashboard (2008–2026)
│   │   │   ├── LobbyBrowserPage.tsx  # Browse/create/join rooms
│   │   │   ├── LobbyRoomPage.tsx     # Franchise picker, AI config, Auction Manual & Skip Entire Auction modal
│   │   │   ├── RetentionsPage.tsx    # Historical retentions & draft picks viewer
│   │   │   ├── AuctionRoomPage.tsx   # Live auction (IPL Bid button, Skip, Auto-Skip, Accelerated, RTM, Team UI)
│   │   │   ├── SquadPage.tsx         # Squad Intelligence (Pie/Radar/Bar charts, Role Tips, AI Intelligence)
│   │   │   ├── LineupPage.tsx        # Post-Auction Playing XI Builder & Confirmation
│   │   │   ├── ResultsPage.tsx       # Evaluation, Scenarios, Season Reports, Alternate Realities & Standings
│   │   │   └── HistoryPage.tsx       # Completed auction history
│   │   ├── api.ts                    # REST & WebSocket client
│   │   ├── App.tsx                   # Top-level state, WebSocket sync & Stage transitions
│   │   └── types.ts                  # TypeScript interfaces
├── DOCS.md
├── README.md
├── docker-compose.yml
└── start.ps1
```

---

## 4. Database Schema & Canonical Identity

Defined in `backend/app/db/models.py` across **15 tables**:
- **Historical & Reference Data:** `seasons`, `teams`, `season_teams`, `players`, `player_aliases`, `season_players`, `player_stats`, `auction_rules`, `retentions`
- **Multiplayer & Live State:** `auction_rooms`, `auction_participants`, `auction_teams`, `bids`, `auction_purchases`, `auction_results`

### Canonical Player Identity (`player_identity.py`)
- `resolve_canonical_player` normalizes names, checks `player_aliases` and `KNOWN_CANONICAL_ALIASES` (e.g., `JP Duminy` → `Jean-Paul Duminy`, `Surya Kumar Yadav` → `Suryakumar Yadav`), and checks nationality compatibility before merging so different players with similar names are never falsely merged.
- `consolidate_duplicate_players` runs on startup in `seed_all` to merge any duplicate `Player` rows and re-point `SeasonPlayer`, `PlayerStat`, `Retention`, `AuctionPurchase`, and `Bid` foreign keys.

### Ownership & State Invariants
- `uq_purchase_room_player` prevents any player from being purchased twice in a room.
- `AuctionPurchase` tracks `auction_team_id` (final owner), `highest_bidding_team_id` (original high bidder), and `rtm_claiming_team_id` (RTM claimer) separately.
- `AuctionRoom` stores `skip_auction_vote_json`, `ai_completion_progress_json`, `accelerated_*` state, `lineups_locked`, and `tournament_sim_json`.
- `AuctionTeam` stores `submitted_xi_json` for the confirmed Playing XI.
- `AuctionParticipant` stores `auto_skip` for per-participant automatic lot skipping.

---

## 5. Auction Engine, Rules & AI

### Bidding, IPL Increments & Reserve Guard
- **Authoritative IPL Increments:** Fixed quick-jump buttons (`+50L`, `+1 Cr`, `+2 Cr`) were replaced by a single **Bid ₹X (+step)** button driven by `rule.bid_increments_json` (`get_next_valid_bid` / `get_bid_increment`).
- **Minimum Squad Target & Safe Bidding Budget:** `effective_min_squad = 15`, `effective_max_squad = max(15, rule.max_squad_size)`. `squad_analysis.py` computes `Safe Bidding Budget = Remaining Purse - Minimum Required Reserve` and surfaces a non-blocking **Reserve Warning** when a bid exceeds safe budget.
- **Overseas Limits:** Enforced consistently across live bids, RTM, AI bidding, AI squad completion (`max_overseas_in_squad`), and Playing XI selection (`max_overseas_in_xi`).

### Skip Player, Auto-Skip & Skip Entire Auction
- **Skip Player (`POST /api/rooms/{code}/skip`):** Independent per-lot skip. When all active humans skip, AI immediately evaluates and bids or closes the lot as `UNSOLD`.
- **Auto-Skip (`POST /api/rooms/{code}/auto-skip`):** Toggleable at any time during the auction; pre-populates `skipped_participant_ids_json` on each lot without exiting the room.
- **Skip Entire Auction (`POST /api/rooms/{code}/skip-auction/initiate`, `/vote`):** Displays a prominent full-screen confirmation modal to all connected human participants. Requires **unanimous approval** (`45s` timeout; disconnected participants never count as consenting). On approval, `complete_all_squads_by_ai` fills all franchises' remaining slots legally (`acquisition_type="ai_auto"` or `"rtm"`).

### Demand-Based Accelerated Auction
- Host initiates requirement collection (`POST /api/rooms/{code}/accelerated/start`), managers submit needed counts across 10 role categories (`/requirements`), and host launches a deduplicated randomized pool (`/launch`).
- Live **Needed vs Filled** progress updates after every purchase or RTM claim, and `/end` restores the normal auction queue without losing state.

### Right to Match (RTM) & Detailed Role Labels
- `check_rtm_eligibility` in `rule_engine.py` checks purse, squad cap, and overseas cap **before** opening `rtm_pending`; if financially or squad ineligible, `close_current_lot` logs `"Insufficient purse to exercise RTM."` (or cap reason) and finalizes the sale immediately.
- `get_detailed_role_labels` in `squad_analysis.py` generates multi-label position & phase tags (e.g., `Opener`, `Middle-Order Batter`, `Finisher`, `Pace/Spin All-Rounder`, `Fast/Leg/Off/LAO Spinner`, `Powerplay/Death-Overs Specialist`).

### Smarter AI Purse Utilization
- `compute_ai_valuation` in `ai_engine.py` uses surplus-aware `avg_per_slot` pacing and urgent-role detection (`WK`, unfilled roles) so AI teams actively compete rather than hoarding unused purse.

---

## 6. Evaluation, Playing XI Builder & Alternate Realities

### 4-Tier Player Rating & Fair Evaluation (`evaluation_engine.py`)
- Every player receives a `rating_status`:
  - `rated` (`3+` matches, confidence `0.75–1.00`)
  - `partially_rated` (`1–2` matches or partial stats, confidence `0.45–0.74`)
  - `estimated` (no match stats in that season; transparent pre-auction base-price tier `37.0–46.0` at `25%` confidence — never coerced to `0`)
  - `insufficient_data` (confidence `0.0`)
- Team evaluation reports `data_coverage_pct`, `auction_efficiency_score` (excluding retained players), `retained_core_score`, 7 controlled scenario simulations, and a 4-part **Franchise Season Report**.

### Playing XI Builder & Alternate Tournament Realities (`tournament_engine.py`)
- **Stage Progression:** Auction Completion → **Playing XI Builder** ([LineupPage.tsx](file:///d:/Github/auction/frontend/src/pages/LineupPage.tsx)) → **XI Confirmation** → **Tournament Simulation**.
- Supports manual 11-player selection, batting order reordering, Captain/Vice-Captain/Wicketkeeper/Primary Bowler designation, **Auto Lineup**, and season-specific validation.
- **Dynamic Tournament & Alternate Realities:**
  - Separates `career_ability`, `season_perf`, `consistency`, `pressure_factor`, and per-run `form_mult` (including controlled underdog breakthroughs and star slumps) across **12 match-specific scenarios**.
  - Runs **1, 5, 10, 25, or 50** independent simulations with stored seeds (`{base_seed}:run:{i}`), computing win/playoff probabilities, avg NRR, **Most Frequent MVPs / Breakouts / Largest Form Variation**, per-run scorecards, and data-driven explanations of why each franchise won or lost.
  - **Actual Historical Standings** (`ACTUAL_SEASON_2018`, etc.) are displayed separately and never overwritten.

---

## 7. Multi-Season Data Expansion (2008–2026)

- `backend/scripts/import_all_seasons.py` ingests match-by-match Cricsheet data (`ipl_male_json.zip`) across all **19 IPL seasons (2008–2026)** using canonical player identity resolution (`resolve_canonical_player`), adding **3,209** `SeasonPlayer` rows and **3,212** `PlayerStat` rows while preserving existing verified auction metadata (e.g., 2018 Wikipedia pool).
- `GET /api/seasons/coverage` powers the **Season Data Availability Dashboard** in [SeasonSelectPage.tsx](file:///d:/Github/auction/frontend/src/pages/SeasonSelectPage.tsx).

---

## 8. API & WebSocket Reference

### REST Endpoints
- `GET /api/health` — Service health check
- `GET /api/seasons`, `GET /api/seasons/coverage`, `GET /api/seasons/{year}` — Season catalog, data coverage dashboard, and full season details
- `GET /api/rooms`, `POST /api/rooms`, `POST /api/rooms/{code}/join`, `GET /api/rooms/{code}` — Room management
- `POST /api/rooms/{code}/select-team`, `/ready`, `/config` — Lobby setup
- `POST /api/rooms/{code}/start`, `/pause`, `/resume`, `/close-lot`, `/finish-now` — Host auction controls
- `POST /api/rooms/{code}/bid`, `/skip`, `/auto-skip`, `/rtm`, `/rtm-counter` — Participant bidding, skip & RTM
- `POST /api/rooms/{code}/skip-auction/initiate`, `/skip-auction/vote` — Unanimous Skip Entire Auction voting
- `POST /api/rooms/{code}/accelerated/start`, `/requirements`, `/launch`, `/end` — Demand-Based Accelerated Auction
- `GET /api/rooms/{code}/lots` — Full pool status board
- `GET /api/rooms/{code}/results`, `POST /api/rooms/{code}/results/reweight` — Evaluation, scenarios & reports
- `GET /api/rooms/{code}/lineups`, `POST /api/rooms/{code}/lineups/auto`, `/lineups/submit` — Playing XI Builder
- `POST /api/rooms/{code}/simulate-tournament` — Dynamic Tournament & Alternate Realities (`1..50` runs)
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
# Backend test suite (22 tests)
cd backend
python -m pytest -v

# Frontend TypeScript check
cd frontend
npx tsc --noEmit
```
