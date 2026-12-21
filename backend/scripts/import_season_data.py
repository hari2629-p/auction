"""Extensible historical IPL season data import pipeline.

Usage:
    python scripts/import_season_data.py --file path/to/season_2022.json

Expected JSON format:
{
  "year": 2022,
  "source_name": "Official IPL / Cricsheet / ESPNcricinfo",
  "source_url": "https://...",
  "data_status": "verified_playable",
  "players": [
    {
      "slug": "jos-buttler",
      "full_name": "Jos Buttler",
      "nationality": "England",
      "is_overseas": true,
      "primary_role": "WK",
      "sub_role": "opener",
      "base_price": 200.0,
      "lot_set": "Marquee",
      "lot_order": 1,
      "historical_team_code": "RR",
      "stats": { "matches": 17, "runs": 863, "batting_average": 57.53, "strike_rate": 149.05 }
    }
  ],
  "retentions": [
    { "team_code": "RR", "slug": "sanju-samson", "cost": 1400.0, "slot": 1 }
  ]
}
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.database import SessionLocal
from app.db.models import Player, PlayerStat, Retention, Season, SeasonPlayer, Team


REQUIRED_PLAYER_FIELDS = {"slug", "full_name", "nationality", "is_overseas", "primary_role", "base_price"}


def import_season_json(path: Path) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    year = payload["year"]
    source_name = payload.get("source_name", "External Import")
    source_url = payload.get("source_url")

    db = SessionLocal()
    try:
        season = db.query(Season).filter(Season.year == year).first()
        if not season:
            raise ValueError(f"Season {year} does not exist in catalog. Add season metadata first.")
        if season.is_pre_ipl:
            raise ValueError("Cannot import player stats into pre-IPL 2007 setup entry.")

        imported_players = 0
        imported_stats = 0
        for pdata in payload.get("players", []):
            missing = REQUIRED_PLAYER_FIELDS - set(pdata.keys())
            if missing:
                raise ValueError(f"Player record missing fields {missing}: {pdata}")
            if pdata["primary_role"] not in {"BAT", "BOWL", "AR", "WK"}:
                raise ValueError(f"Invalid primary_role for {pdata['slug']}: {pdata['primary_role']}")

            player = db.query(Player).filter(Player.slug == pdata["slug"]).first()
            if not player:
                player = Player(
                    slug=pdata["slug"],
                    full_name=pdata["full_name"],
                    nationality=pdata["nationality"],
                    is_overseas=bool(pdata["is_overseas"]),
                    primary_role=pdata["primary_role"],
                    sub_role=pdata.get("sub_role"),
                    batting_style=pdata.get("batting_style"),
                    bowling_style=pdata.get("bowling_style"),
                    photo_url=pdata.get("photo_url"),
                )
                db.add(player)
                db.flush()

            prev_team_id = None
            if pdata.get("previous_team_code"):
                t = db.query(Team).filter(Team.code == pdata["previous_team_code"]).first()
                prev_team_id = t.id if t else None

            sp = (
                db.query(SeasonPlayer)
                .filter(SeasonPlayer.season_id == season.id, SeasonPlayer.player_id == player.id)
                .first()
            )
            if not sp:
                sp = SeasonPlayer(
                    season_id=season.id,
                    player_id=player.id,
                    base_price=float(pdata["base_price"]),
                    is_capped=pdata.get("is_capped", True),
                    is_auction_eligible=pdata.get("is_auction_eligible", True),
                    is_retained_historically=pdata.get("is_retained_historically", False),
                    lot_set=pdata.get("lot_set", "General"),
                    lot_order=int(pdata.get("lot_order", 100)),
                    previous_team_id=prev_team_id,
                    rtm_eligible=bool(pdata.get("rtm_eligible", False)),
                    historical_team_code=pdata.get("historical_team_code"),
                    expected_value_hint=pdata.get("expected_value_hint"),
                    powerplay_bowler=bool(pdata.get("powerplay_bowler", False)),
                    death_bowler=bool(pdata.get("death_bowler", False)),
                    is_opener=bool(pdata.get("is_opener", False)),
                    is_finisher=bool(pdata.get("is_finisher", False)),
                    data_provenance=f"Imported: {source_name}",
                )
                db.add(sp)
                db.flush()
                imported_players += 1

            sdict = pdata.get("stats")
            stat = db.query(PlayerStat).filter(PlayerStat.season_player_id == sp.id).first()
            if sdict and not stat:
                db.add(
                    PlayerStat(
                        season_player_id=sp.id,
                        season_id=season.id,
                        player_id=player.id,
                        matches=sdict.get("matches"),
                        batting_innings=sdict.get("batting_innings"),
                        runs=sdict.get("runs"),
                        batting_average=sdict.get("batting_average"),
                        strike_rate=sdict.get("strike_rate"),
                        highest_score=sdict.get("highest_score"),
                        fifties=sdict.get("fifties"),
                        hundreds=sdict.get("hundreds"),
                        fours=sdict.get("fours"),
                        sixes=sdict.get("sixes"),
                        overs=sdict.get("overs"),
                        wickets=sdict.get("wickets"),
                        economy=sdict.get("economy"),
                        bowling_average=sdict.get("bowling_average"),
                        bowling_strike_rate=sdict.get("bowling_strike_rate"),
                        best_bowling=sdict.get("best_bowling"),
                        dot_balls=sdict.get("dot_balls"),
                        catches=sdict.get("catches"),
                        stumpings=sdict.get("stumpings"),
                        is_verified=bool(sdict.get("is_verified", True)),
                        stats_available=True,
                        source_name=source_name,
                    )
                )
                imported_stats += 1

        for rdata in payload.get("retentions", []):
            team = db.query(Team).filter(Team.code == rdata["team_code"]).first()
            player = db.query(Player).filter(Player.slug == rdata["slug"]).first()
            if not team or not player:
                continue
            existing = (
                db.query(Retention)
                .filter(Retention.season_id == season.id, Retention.player_id == player.id)
                .first()
            )
            if not existing:
                db.add(
                    Retention(
                        season_id=season.id,
                        team_id=team.id,
                        player_id=player.id,
                        cost=float(rdata["cost"]),
                        retention_slot=int(rdata.get("slot", 1)),
                        is_uncapped=bool(rdata.get("is_uncapped", False)),
                        is_draft_pick=bool(rdata.get("is_draft_pick", False)),
                        notes=rdata.get("notes"),
                    )
                )

        if payload.get("data_status"):
            season.data_status = payload["data_status"]
        season.source_name = source_name
        if source_url:
            season.source_url = source_url
        db.commit()
        print(f"Imported IPL {year}: +{imported_players} players, +{imported_stats} verified stat records.")
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Import verified historical IPL season data.")
    parser.add_argument("--file", required=True, type=Path, help="Path to JSON dataset file")
    args = parser.parse_args()
    import_season_json(args.file)
