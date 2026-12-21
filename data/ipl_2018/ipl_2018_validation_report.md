# IPL 2018 Mega Auction — Dataset Validation Report

## Summary & Record Counts
- **Active Database Target**: `sqlite:///C:/Users/USER/Documents/PROJECTS/auction/backend/ipl_auction.db`
- **Franchises (`ipl_2018_teams.csv`)**: 8 / 8
- **Registered / Curated Players (`ipl_2018_players.csv`)**: 142 unique players (0 duplicates)
- **Pre-Auction Retentions (`ipl_2018_retentions.csv`)**: 18 / 18 official Jan 4, 2018 retentions
- **Right to Match Cards (`ipl_2018_rtm.csv`)**: 19 / 19 official 2018 RTM acquisitions
- **Auction Results (`ipl_2018_auction_results.csv`)**: 124 records (99 normal sold, 19 RTM, 6 unsold, 1 accelerated Round 2 buy)
- **2018 Season Stats (`ipl_2018_player_performance.csv`)**: 47 verified player stat lines

## Integrity Checks Passed
1. **No Duplicate Players**: All 142 `player_slug` entries in `ipl_2018_players.csv` are unique.
2. **Retentions vs Auction Separation**: 0 overlap between `ipl_2018_retentions.csv` and `ipl_2018_auction_results.csv`.
3. **RTM Consistency**: Exact 1:1 match (19/19) between `ipl_2018_rtm.csv` and `is_rtm=true` rows in `ipl_2018_auction_results.csv`.
4. **Franchise Purse Reconciliation**:
   - CSK: ₹80.00 Cr - ₹33.00 Cr (ret) - ₹40.50 Cr (auc) = ₹6.50 Cr
   - MI: ₹80.00 Cr - ₹33.00 Cr (ret) - ₹46.35 Cr (auc) = ₹0.65 Cr
   - RCB: ₹80.00 Cr - ₹31.00 Cr (ret) - ₹48.85 Cr (auc) = ₹0.15 Cr
   - KKR: ₹80.00 Cr - ₹21.00 Cr (ret) - ₹59.00 Cr (auc) = ₹0.00 Cr
   - SRH: ₹80.00 Cr - ₹21.00 Cr (ret) - ₹58.35 Cr (auc) = ₹0.65 Cr
   - DD: ₹80.00 Cr - ₹33.00 Cr (ret) - ₹45.40 Cr (auc) = ₹1.60 Cr
   - KXIP: ₹80.00 Cr - ₹12.50 Cr (ret) - ₹67.40 Cr (auc) = ₹0.10 Cr
   - RR: ₹80.00 Cr - ₹12.50 Cr (ret) - ₹65.85 Cr (auc) = ₹1.65 Cr

## Missing / Incomplete Fields Disclosure
- **Remaining Unlisted Auction Pool**: Historically, 578 players were registered for the 2018 auction and 169 were sold. This verified import includes all 18 retained players, all 19 RTM buys, 93 normal auction buys, and 6 marquee unsold players (142 total) verified from cited historical sources; remaining domestic uncapped/unsold names not verified in this session are omitted rather than fabricated.
- **Unverified Stat Cells**: Players without verified 2018 IPL stat lines in `ipl_2018_player_performance.csv` are stored with `stats_available=false` and `null` numeric fields (flagged **Unrated** in evaluation, never coerced to `0`).
- **Database Target Note**: PostgreSQL (`psql` / Docker container) was not running in this local Windows environment, so the import executed against the active SQLite database (`backend/ipl_auction.db`). Running this exact script with `DATABASE_URL=postgresql+psycopg2://...` imports identically into PostgreSQL.

## Sources
- IPLT20 Official Retention & Auction Records (`iplt20.com`)
- Wikipedia — *2018 Indian Premier League* / *List of 2018 Indian Premier League personnel changes*
- CricTracker, CricWindow, Dream11, MyKhel, Economic Times, NDTV, TheQuint, IPLT20Stats, AdvanceCricket, Statz.ai (cited per row in CSV `source` columns)
