from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import PlayerStat, Retention, Season, SeasonPlayer
from app.services.player_enrichment_service import (
    get_data_quality_report,
    resolve_stat_conflict,
    run_enrichment_job,
)

router = APIRouter(prefix="/api/seasons", tags=["seasons"])


class EnrichTriggerRequest(BaseModel):
    scope: str = "all"
    target_key: str | None = None
    max_wiki_fetches: int = 30


class ConflictResolveRequest(BaseModel):
    action: str = "approve"


@router.get("")
def list_seasons(db: Session = Depends(get_db)):
    seasons = db.query(Season).order_by(Season.year.asc()).all()
    out = []
    for s in seasons:
        rule = s.rules
        eligible_count = (
            db.query(SeasonPlayer)
            .filter(SeasonPlayer.season_id == s.id, SeasonPlayer.is_auction_eligible == True)  # noqa: E712
            .count()
        )
        out.append(
            {
                "id": s.id,
                "year": s.year,
                "name": s.name,
                "is_pre_ipl": s.is_pre_ipl,
                "auction_format": s.auction_format,
                "auction_date": s.auction_date,
                "venue": s.venue,
                "currency": s.currency,
                "data_status": s.data_status,
                "data_notes": s.data_notes,
                "source_name": s.source_name,
                "source_url": s.source_url,
                "champion_note": s.champion_note,
                "team_count": len(s.season_teams),
                "player_count": eligible_count,
                "retentions_count": len(s.retentions),
                "total_purse": rule.total_purse if rule else 0.0,
                "rtm_enabled": rule.rtm_enabled if rule else False,
                "impact_player_enabled": rule.impact_player_enabled if rule else False,
                "max_overseas_in_squad": rule.max_overseas_in_squad if rule else 0,
                "min_squad_size": rule.min_squad_size if rule else 0,
                "max_squad_size": rule.max_squad_size if rule else 0,
            }
        )
    return out


@router.get("/coverage")
def seasons_coverage(db: Session = Depends(get_db)):
    """Return data availability & completeness metrics for every season (2008–2026)."""
    seasons = db.query(Season).filter(Season.is_pre_ipl == False).order_by(Season.year.asc()).all()  # noqa: E712
    out = []
    for s in seasons:
        sps = db.query(SeasonPlayer).filter(SeasonPlayer.season_id == s.id).all()
        total_pool = len(sps)
        retained_cnt = db.query(Retention).filter(Retention.season_id == s.id).count()
        sold_cnt = sum(1 for sp in sps if sp.historical_team_code and not sp.is_retained_historically)
        unsold_cnt = sum(1 for sp in sps if "unsold" in (sp.lot_set or "").lower())
        rep_cnt = sum(1 for sp in sps if "replacement" in (sp.lot_set or "").lower())
        stats_cnt = db.query(PlayerStat).filter(PlayerStat.season_id == s.id, PlayerStat.stats_available == True).count()  # noqa: E712
        verified_stats_cnt = db.query(PlayerStat).filter(PlayerStat.season_id == s.id, PlayerStat.stats_available == True, PlayerStat.is_verified == True).count()  # noqa: E712
        partial_stats_cnt = max(0, stats_cnt - verified_stats_cnt)
        missing_stats_cnt = max(0, total_pool - stats_cnt)
        missing_prices_cnt = sum(1 for sp in sps if sp.base_price is None or sp.base_price <= 0)
        unique_pids = {sp.player_id for sp in sps}
        dup_identities = max(0, total_pool - len(unique_pids))
        completeness = round((stats_cnt / max(1, total_pool)) * 100.0, 1) if total_pool > 0 else 0.0

        if s.data_status != "verified_playable" or total_pool == 0:
            readiness_cat = "metadata_only"
            readiness_reason = "Season metadata exists, but auction pool is insufficient."
        elif completeness >= 90.0 and dup_identities == 0:
            readiness_cat = "complete"
            readiness_reason = "Verified player pool, retentions, and season statistics."
        elif total_pool > 0 and stats_cnt > 0:
            readiness_cat = "playable_with_limitations"
            readiness_reason = f"{missing_stats_cnt} player(s) lack match stats (kept as NULL/estimated)."
        else:
            readiness_cat = "under_verification"
            readiness_reason = "Data collection and verification in progress."

        out.append(
            {
                "year": s.year,
                "name": s.name,
                "auction_format": s.auction_format,
                "data_status": s.data_status,
                "readiness_category": readiness_cat,
                "readiness_reason": readiness_reason,
                "pool_size": total_pool,
                "retained_count": retained_cnt,
                "sold_count": sold_cnt,
                "unsold_count": unsold_cnt,
                "replacement_count": rep_cnt,
                "season_stats_count": stats_cnt,
                "verified_stats_count": verified_stats_cnt,
                "partial_stats_count": partial_stats_cnt,
                "missing_stats_count": missing_stats_cnt,
                "missing_prices_count": missing_prices_cnt,
                "duplicate_identities": dup_identities,
                "completeness_pct": completeness,
            }
        )
    return out


@router.get("/data-quality")
def api_get_data_quality(db: Session = Depends(get_db)):
    return get_data_quality_report(db)


@router.post("/data-quality/enrich")
def api_run_enrichment(body: EnrichTriggerRequest, db: Session = Depends(get_db)):
    return run_enrichment_job(
        db,
        scope=body.scope,
        target_key=body.target_key,
        max_wiki_fetches=max(1, min(150, body.max_wiki_fetches)),
    )


@router.post("/data-quality/conflicts/{stat_id}/resolve")
def api_resolve_conflict(stat_id: int, body: ConflictResolveRequest, db: Session = Depends(get_db)):
    ok, msg = resolve_stat_conflict(db, stat_id, body.action)
    if not ok:
        raise HTTPException(status_code=404, detail=msg)
    return {"message": msg, "report": get_data_quality_report(db)}


@router.get("/{year}")
def get_season_detail(year: int, db: Session = Depends(get_db)):
    s = db.query(Season).filter(Season.year == year).first()
    if not s:
        raise HTTPException(status_code=404, detail=f"Season {year} not found.")
    rule = s.rules

    teams = [
        {
            "id": st.id,
            "team_id": st.team_id,
            "code": st.historical_code,
            "name": st.historical_name,
            "home_venue": st.home_venue,
            "primary_color": st.team.primary_color,
            "secondary_color": st.team.secondary_color,
            "rtm_cards_available": st.rtm_cards_available,
            "starting_purse_override": st.starting_purse_override,
            "notes": st.notes,
        }
        for st in s.season_teams
    ]

    retentions = [
        {
            "id": r.id,
            "team_code": r.team.code,
            "team_name": r.team.name,
            "player_name": r.player.full_name,
            "role": r.player.primary_role,
            "is_overseas": r.player.is_overseas,
            "cost": r.cost,
            "slot": r.retention_slot,
            "is_uncapped": r.is_uncapped,
            "is_draft_pick": r.is_draft_pick,
            "notes": r.notes,
        }
        for r in sorted(s.retentions, key=lambda x: (x.team_id, x.retention_slot))
    ]

    players = [
        {
            "id": sp.id,
            "player_id": sp.player_id,
            "full_name": sp.player.full_name,
            "nationality": sp.player.nationality,
            "is_overseas": sp.player.is_overseas,
            "primary_role": sp.player.primary_role,
            "sub_role": sp.player.sub_role,
            "base_price": sp.base_price,
            "lot_set": sp.lot_set,
            "is_retained_historically": sp.is_retained_historically,
            "rtm_eligible": sp.rtm_eligible,
            "previous_team_code": sp.previous_team.code if sp.previous_team else None,
            "historical_team_code": sp.historical_team_code,
            "stats_available": bool(sp.stats and sp.stats.stats_available),
            "stats": (
                {
                    "matches": sp.stats.matches,
                    "runs": sp.stats.runs,
                    "batting_average": sp.stats.batting_average,
                    "strike_rate": sp.stats.strike_rate,
                    "wickets": sp.stats.wickets,
                    "economy": sp.stats.economy,
                    "best_bowling": sp.stats.best_bowling,
                }
                if (sp.stats and sp.stats.stats_available)
                else None
            ),
            "data_provenance": sp.data_provenance,
        }
        for sp in sorted(s.season_players, key=lambda x: (x.lot_order, x.id))
    ]

    return {
        "id": s.id,
        "year": s.year,
        "name": s.name,
        "is_pre_ipl": s.is_pre_ipl,
        "auction_format": s.auction_format,
        "auction_date": s.auction_date,
        "venue": s.venue,
        "currency": s.currency,
        "data_status": s.data_status,
        "data_notes": s.data_notes,
        "source_name": s.source_name,
        "source_url": s.source_url,
        "champion_note": s.champion_note,
        "rules": (
            {
                "currency": rule.currency,
                "total_purse": rule.total_purse,
                "min_spend_pct": rule.min_spend_pct,
                "min_squad_size": rule.min_squad_size,
                "max_squad_size": rule.max_squad_size,
                "max_overseas_in_squad": rule.max_overseas_in_squad,
                "max_overseas_in_xi": rule.max_overseas_in_xi,
                "max_retentions": rule.max_retentions,
                "max_retentions_plus_rtm": rule.max_retentions_plus_rtm,
                "rtm_enabled": rule.rtm_enabled,
                "max_rtm_cards": rule.max_rtm_cards,
                "rtm_final_counter_bid_allowed": rule.rtm_final_counter_bid_allowed,
                "impact_player_enabled": rule.impact_player_enabled,
                "icon_player_rule": rule.icon_player_rule,
                "retention_slabs": rule.retention_slabs_json or [],
                "special_notes": rule.special_notes,
            }
            if rule
            else None
        ),
        "teams": teams,
        "retentions": retentions,
        "players": players,
    }


@router.get("/players/{player_id}/profile")
def get_player_global_profile(player_id: int, season_year: int | None = None, db: Session = Depends(get_db)):
    """Return canonical player profile with aliases, prior-season career rating, and global stats."""
    from app.db.models import Player, PlayerGlobalStat
    from app.services.evaluation_engine import (
        compute_career_rating_up_to_season,
        score_player_performance,
    )

    pl = db.query(Player).filter(Player.id == player_id).first()
    if not pl:
        raise HTTPException(status_code=404, detail=f"Player {player_id} not found.")

    eval_year = season_year or 2026
    career_prior = compute_career_rating_up_to_season(db, pl.id, eval_year)
    season_eval = None
    if season_year:
        s_row = db.query(Season).filter(Season.year == season_year).first()
        if s_row:
            sp_row = db.query(SeasonPlayer).filter(SeasonPlayer.season_id == s_row.id, SeasonPlayer.player_id == pl.id).first()
            if sp_row:
                season_eval = score_player_performance(sp_row, sp_row.stats)

    rows = db.query(PlayerGlobalStat).filter(PlayerGlobalStat.player_id == pl.id).all()
    grouped: dict[str, list[dict]] = {
        "ipl_career": [],
        "ipl_season": [],
        "t20i": [],
        "odi": [],
        "test": [],
        "domestic_t20": [],
        "domestic_other": [],
    }
    for r in rows:
        bucket = grouped.setdefault(r.format, [])
        bucket.append(
            {
                "id": r.id,
                "format": r.format,
                "competition": r.competition,
                "season_range": r.season_range,
                "matches": r.matches,
                "innings": r.innings,
                "runs": r.runs,
                "batting_average": r.batting_average,
                "strike_rate": r.strike_rate,
                "highest_score": r.highest_score,
                "hundreds": r.hundreds,
                "fifties": r.fifties,
                "fours": r.fours,
                "sixes": r.sixes,
                "overs": r.overs,
                "wickets": r.wickets,
                "economy": r.economy,
                "bowling_average": r.bowling_average,
                "bowling_strike_rate": r.bowling_strike_rate,
                "best_bowling": r.best_bowling,
                "catches": r.catches,
                "stumpings": r.stumpings,
                "awards": r.awards_json or [],
                "source_org": r.source_org,
                "source_url": r.source_url,
                "last_updated": r.last_updated,
                "verification_status": r.verification_status,
                "discrepancy_note": r.discrepancy_note,
            }
        )

    return {
        "player": {
            "id": pl.id,
            "slug": pl.slug,
            "full_name": pl.full_name,
            "nationality": pl.nationality,
            "is_overseas": pl.is_overseas,
            "primary_role": pl.primary_role,
            "sub_role": pl.sub_role,
            "batting_style": pl.batting_style,
            "bowling_style": pl.bowling_style,
            "date_of_birth": pl.date_of_birth,
            "enrichment_status": getattr(pl, "enrichment_status", "partially_available"),
            "source_ids": pl.source_ids_json or {},
            "photo_url": pl.photo_url,
            "aliases": [a.alias_name for a in pl.aliases],
        },
        "ratings": {
            "evaluation_season_year": eval_year,
            "career_up_to_season": career_prior,
            "selected_season": season_eval,
        },
        "stats_by_format": grouped,
    }
