"""Permanent Centralized Player Data Enrichment Service (Sections 22 & 23).

- Scans canonical Player records for missing biographical fields & career statistics.
- Integrates Cricsheet Register (`people.csv`) for external IDs (Cricinfo, Cricbuzz, BCCI, BigBash)
  and Wikipedia Cricketer Infoboxes for DOB, batting/bowling style, and separated format career stats
  (Test, ODI, T20I, Domestic T20, First-Class / List A).
- Caches retrieved payloads locally, detects cross-source conflicts without silently overwriting
  verified data, never coerces missing values to 0, and records EnrichmentSource + EnrichmentJob history.
"""

from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import requests
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.db.models import (
    EnrichmentJob,
    EnrichmentSource,
    Player,
    PlayerAlias,
    PlayerGlobalStat,
    PlayerStat,
    Season,
    SeasonPlayer,
)
from app.services.player_identity import KNOWN_CANONICAL_ALIASES, normalize_player_name

CACHE_DIR = Path(__file__).resolve().parent.parent.parent / "scripts" / ".cache"
WIKI_PLAYER_CACHE = CACHE_DIR / "wiki_players"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
WIKI_PLAYER_CACHE.mkdir(parents=True, exist_ok=True)

WIKI_API = "https://en.wikipedia.org/w/api.php"
CRICSHEET_PEOPLE_URL = "https://cricsheet.org/register/people.csv"
HEADERS = {"User-Agent": "IPLHistoricalAuctionSimulator/1.0 (educational-research)"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


DEFAULT_SOURCES = [
    {
        "name": "Cricsheet People Register",
        "source_type": "dataset",
        "supported_competitions_json": ["IPL", "T20I", "BBL", "Global"],
        "available_fields_json": ["cricsheet_id", "cricinfo_id", "cricbuzz_id", "bcci_id", "bigbash_id"],
        "retrieval_method": "CSV download & local cache (cricsheet.org/register/people.csv)",
        "reliability_score": 0.96,
    },
    {
        "name": "Cricsheet Match Archives",
        "source_type": "dataset",
        "supported_competitions_json": ["IPL", "T20I", "BBL"],
        "available_fields_json": ["matches", "runs", "batting_average", "strike_rate", "wickets", "economy", "catches"],
        "retrieval_method": "ZIP JSON archive & local cache (cricsheet.org/downloads/)",
        "reliability_score": 0.98,
    },
    {
        "name": "Wikipedia Cricketer Infobox",
        "source_type": "api",
        "supported_competitions_json": ["Test", "ODI", "T20I", "First-Class", "List A", "Domestic T20"],
        "available_fields_json": ["date_of_birth", "batting_style", "bowling_style", "career_stats"],
        "retrieval_method": "MediaWiki Parse API with local JSON cache",
        "reliability_score": 0.88,
    },
    {
        "name": "ICC / BCCI / National Cricket Boards",
        "source_type": "web",
        "supported_competitions_json": ["T20I", "ODI", "Test", "IPL", "BBL", "Vitality Blast"],
        "available_fields_json": ["career_stats", "awards", "verification"],
        "retrieval_method": "Curated verified board records",
        "reliability_score": 0.97,
    },
]


def ensure_default_sources(db: Session) -> None:
    for src in DEFAULT_SOURCES:
        existing = db.query(EnrichmentSource).filter(EnrichmentSource.name == src["name"]).first()
        if not existing:
            db.add(EnrichmentSource(**src))
    db.flush()


def _parse_int(val: str) -> Optional[int]:
    t = re.sub(r"[,*†\s]", "", val or "")
    if not t or t in ("-", "—", "–", "N/A"):
        return None
    m = re.match(r"^-?\d+$", t)
    return int(t) if m else None


def _parse_float(val: str) -> Optional[float]:
    t = re.sub(r"[,*†\s]", "", val or "")
    if not t or t in ("-", "—", "–", "N/A"):
        return None
    m = re.match(r"^-?\d+(?:\.\d+)?$", t)
    return float(t) if m else None


def _normalize_bat_style(raw: str) -> Optional[str]:
    t = (raw or "").lower()
    if "right" in t:
        return "Right-hand bat"
    if "left" in t:
        return "Left-hand bat"
    return raw.strip()[:40] if raw and raw.strip() else None


def _normalize_dob(raw: str) -> Optional[str]:
    m = re.search(r"(\d{4}-\d{2}-\d{2})", raw or "")
    return m.group(1) if m else None


def enrich_from_cricsheet_register(db: Session) -> tuple[int, int]:
    """Attach verified external IDs (Cricinfo, Cricbuzz, BCCI, Cricsheet) to canonical Player rows."""
    csv_path = CACHE_DIR / "people.csv"
    if not csv_path.exists():
        resp = requests.get(CRICSHEET_PEOPLE_URL, headers=HEADERS, timeout=25)
        resp.raise_for_status()
        csv_path.write_text(resp.text, encoding="utf-8")

    by_norm: dict[str, dict] = {}
    with csv_path.open("r", encoding="utf-8", errors="ignore") as f:
        reader = csv.DictReader(f)
        for row in reader:
            for key_col in ("unique_name", "name"):
                nm = normalize_player_name(row.get(key_col) or "")
                if nm and nm not in by_norm:
                    by_norm[nm] = row

    players = db.query(Player).all()
    aliases = db.query(PlayerAlias).all()
    aliases_by_pid: dict[int, list[str]] = {}
    for al in aliases:
        aliases_by_pid.setdefault(al.player_id, []).append(al.normalized_name)

    enriched = 0
    fields_recovered = 0
    for pl in players:
        cands = [normalize_player_name(pl.full_name)] + aliases_by_pid.get(pl.id, [])
        matched_row = next((by_norm[c] for c in cands if c in by_norm), None)
        if not matched_row:
            continue
        sids = dict(pl.source_ids_json or {})
        added_here = 0
        for dst, src_col in (
            ("cricsheet_id", "identifier"),
            ("cricinfo_id", "key_cricinfo"),
            ("cricbuzz_id", "key_cricbuzz"),
            ("bcci_id", "key_bcci"),
            ("bigbash_id", "key_bigbash"),
        ):
            val = (matched_row.get(src_col) or "").strip()
            if val and dst not in sids:
                sids[dst] = val
                added_here += 1
        if added_here > 0:
            pl.source_ids_json = sids
            enriched += 1
            fields_recovered += added_here

    src = db.query(EnrichmentSource).filter(EnrichmentSource.name == "Cricsheet People Register").first()
    if src:
        src.last_synced_at = utcnow()
        src.status = "active"
    db.flush()
    return enriched, fields_recovered


def _fetch_wiki_player_html(player: Player) -> Optional[tuple[str, str]]:
    """Fetch and locally cache Wikipedia cricketer infobox HTML."""
    cache_file = WIKI_PLAYER_CACHE / f"{player.slug}.json"
    if cache_file.exists():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        return cached.get("html"), cached.get("title", player.full_name)

    for title in (f"{player.full_name} (cricketer)", player.full_name):
        try:
            resp = requests.get(
                WIKI_API,
                params={"action": "parse", "page": title, "prop": "text", "redirects": 1, "format": "json"},
                headers=HEADERS,
                timeout=12,
            )
            data = resp.json()
            if "parse" in data:
                html = data["parse"]["text"]["*"]
                if "infobox" in html and any(k in html.lower() for k in ("batting", "bowling", "career statistics")):
                    resolved_title = data["parse"].get("title", title)
                    cache_file.write_text(
                        json.dumps({"title": resolved_title, "html": html}),
                        encoding="utf-8",
                    )
                    return html, resolved_title
        except Exception:
            continue
    return None


def enrich_player_from_wikipedia(db: Session, player: Player) -> dict:
    """Recover DOB, batting/bowling styles, and separated format career stats for a canonical Player."""
    fetched = _fetch_wiki_player_html(player)
    if not fetched:
        return {"enriched": False, "fields": 0, "stats": 0, "conflicts": 0}

    html, resolved_title = fetched
    soup = BeautifulSoup(html, "lxml")
    ib = soup.select_one("table.infobox")
    if not ib:
        return {"enriched": False, "fields": 0, "stats": 0, "conflicts": 0}

    fields_recovered = 0
    stats_added = 0
    conflicts = 0

    for tr in ib.select("tr"):
        th = tr.select_one("th")
        td = tr.select_one("td")
        if not th or not td:
            continue
        k = th.get_text(" ", strip=True).lower()
        v = td.get_text(" ", strip=True)
        if "born" in k and not player.date_of_birth:
            dob = _normalize_dob(v)
            if dob:
                player.date_of_birth = dob
                fields_recovered += 1
        elif k == "batting" and not player.batting_style:
            bs = _normalize_bat_style(v)
            if bs:
                player.batting_style = bs
                fields_recovered += 1
        elif k == "bowling" and not player.bowling_style:
            bws = re.sub(r"\[[^\]]*\]", "", v).strip()[:60]
            if bws and bws.lower() not in ("—", "-", "none"):
                player.bowling_style = bws
                fields_recovered += 1
        elif "national side" in k:
            nat_clean = re.sub(r"\([^)]*\)|\[[^\]]*\]", "", v).strip()
            if nat_clean and nat_clean.lower() != player.nationality.lower():
                player.nationality = nat_clean[:60]
                player.is_overseas = nat_clean.lower() != "india"
                fields_recovered += 1

    # Parse career statistics table inside the infobox (Test, ODI, T20I, FC, LA, T20)
    FMT_MAP = {
        "test": ("test", "ICC Test Cricket"),
        "tests": ("test", "ICC Test Cricket"),
        "odi": ("odi", "ICC Men's ODI"),
        "odis": ("odi", "ICC Men's ODI"),
        "t20i": ("t20i", "ICC Men's T20I"),
        "t20is": ("t20i", "ICC Men's T20I"),
        "t20": ("domestic_t20", "Career T20 (Domestic & Franchise)"),
        "fc": ("domestic_other", "First-Class Cricket"),
        "first-class": ("domestic_other", "First-Class Cricket"),
        "la": ("domestic_other", "List A Cricket"),
        "list a": ("domestic_other", "List A Cricket"),
    }

    wiki_url = f"https://en.wikipedia.org/wiki/{resolved_title.replace(' ', '_')}"
    today_str = utcnow().strftime("%Y-%m-%d")

    for sub_tbl in ib.select("table"):
        rows = sub_tbl.select("tr")
        if len(rows) < 3:
            continue
        hdr_cells = [c.get_text(" ", strip=True).lower() for c in rows[0].select("th, td")]
        if not any("competition" in h or "matches" in h for h in hdr_cells):
            continue
        col_formats: list[tuple[int, str, str]] = []
        for idx, h in enumerate(hdr_cells):
            h_clean = re.sub(r"\[[^\]]*\]", "", h).strip()
            if h_clean in FMT_MAP:
                fmt_key, comp_name = FMT_MAP[h_clean]
                col_formats.append((idx, fmt_key, comp_name))
        if not col_formats:
            continue

        parsed_by_col: dict[int, dict] = {idx: {} for idx, _, _ in col_formats}
        for r in rows[1:]:
            cells = [c.get_text(" ", strip=True) for c in r.select("th, td")]
            if len(cells) < 2:
                continue
            metric = cells[0].lower()
            for idx, _, _ in col_formats:
                if idx >= len(cells):
                    continue
                val = cells[idx]
                if "matches" in metric:
                    parsed_by_col[idx]["matches"] = _parse_int(val)
                elif "runs scored" in metric:
                    parsed_by_col[idx]["runs"] = _parse_int(val)
                elif "batting average" in metric:
                    parsed_by_col[idx]["batting_average"] = _parse_float(val)
                elif "100s/50s" in metric and "/" in val:
                    parts = val.split("/")
                    parsed_by_col[idx]["hundreds"] = _parse_int(parts[0])
                    parsed_by_col[idx]["fifties"] = _parse_int(parts[1])
                elif "top score" in metric:
                    ts = val.strip()[:16]
                    if ts and ts not in ("-", "—"):
                        parsed_by_col[idx]["highest_score"] = ts
                elif "wickets" in metric:
                    parsed_by_col[idx]["wickets"] = _parse_int(val)
                elif "bowling average" in metric:
                    parsed_by_col[idx]["bowling_average"] = _parse_float(val)
                elif "best bowling" in metric:
                    bb = val.strip()[:16]
                    if bb and bb not in ("-", "—"):
                        parsed_by_col[idx]["best_bowling"] = bb

        for idx, fmt_key, comp_name in col_formats:
            rec = parsed_by_col[idx]
            if not rec.get("matches"):
                continue
            existing = (
                db.query(PlayerGlobalStat)
                .filter(
                    PlayerGlobalStat.player_id == player.id,
                    PlayerGlobalStat.format == fmt_key,
                    PlayerGlobalStat.competition == comp_name,
                )
                .first()
            )
            if existing:
                # Detect conflict rather than silently overwriting verified board data
                if (
                    existing.runs is not None
                    and rec.get("runs") is not None
                    and abs(existing.runs - rec["runs"]) > max(5, int(existing.runs * 0.05))
                ):
                    existing.verification_status = "discrepancy_flagged"
                    existing.discrepancy_note = (
                        f"{existing.source_org} reports {existing.runs} runs vs Wikipedia ({rec['runs']} runs)."
                    )
                    conflicts += 1
                continue

            db.add(
                PlayerGlobalStat(
                    player_id=player.id,
                    format=fmt_key,
                    competition=comp_name,
                    matches=rec.get("matches"),
                    runs=rec.get("runs"),
                    batting_average=rec.get("batting_average"),
                    highest_score=rec.get("highest_score"),
                    hundreds=rec.get("hundreds"),
                    fifties=rec.get("fifties"),
                    wickets=rec.get("wickets"),
                    bowling_average=rec.get("bowling_average"),
                    best_bowling=rec.get("best_bowling"),
                    source_org="Wikipedia Cricketer Infobox",
                    source_url=wiki_url,
                    last_updated=today_str,
                    verification_status="verified",
                )
            )
            stats_added += 1

    has_global = db.query(PlayerGlobalStat).filter(PlayerGlobalStat.player_id == player.id).count() > 0
    if player.batting_style and (player.bowling_style or player.primary_role == "BAT") and has_global:
        player.enrichment_status = "cross_checked" if player.source_ids_json else "verified"
    elif fields_recovered > 0 or stats_added > 0 or has_global:
        player.enrichment_status = "partially_available"
    player.last_enriched_at = utcnow()
    db.flush()
    return {"enriched": (fields_recovered > 0 or stats_added > 0), "fields": fields_recovered, "stats": stats_added, "conflicts": conflicts}


def get_data_quality_report(db: Session) -> dict:
    """Return full database completeness metrics, source statuses, job history, and conflicts."""
    ensure_default_sources(db)
    total_players = db.query(Player).count()
    missing_nat = db.query(Player).filter((Player.nationality == None) | (Player.nationality == "") | (Player.nationality == "Unknown")).count()  # noqa: E711
    missing_dob = db.query(Player).filter((Player.date_of_birth == None) | (Player.date_of_birth == "")).count()  # noqa: E711
    missing_bat = db.query(Player).filter((Player.batting_style == None) | (Player.batting_style == "")).count()  # noqa: E711
    missing_bowl = db.query(Player).filter((Player.bowling_style == None) | (Player.bowling_style == "")).count()  # noqa: E711

    with_global = db.query(PlayerGlobalStat.player_id).distinct().count()
    with_intl = (
        db.query(PlayerGlobalStat.player_id)
        .filter(PlayerGlobalStat.format.in_(["t20i", "odi", "test"]))
        .distinct()
        .count()
    )
    fully_enriched = (
        db.query(Player)
        .filter(
            Player.batting_style != None,  # noqa: E711
            Player.date_of_birth != None,  # noqa: E711
        )
        .count()
    )
    partially_enriched = max(0, with_global - fully_enriched)
    missing_stats = max(0, total_players - with_global)

    conflicts_rows = (
        db.query(PlayerGlobalStat)
        .filter(PlayerGlobalStat.verification_status == "discrepancy_flagged")
        .all()
    )
    completeness_pct = round(
        ((total_players - missing_nat) + (total_players - missing_bat) + with_global) / max(1, total_players * 3) * 100.0,
        1,
    )

    sources = db.query(EnrichmentSource).order_by(EnrichmentSource.id).all()
    jobs = db.query(EnrichmentJob).order_by(EnrichmentJob.id.desc()).limit(15).all()

    return {
        "total_players": total_players,
        "fully_enriched": fully_enriched,
        "partially_enriched": partially_enriched,
        "missing_stats": missing_stats,
        "awaiting_verification": len(conflicts_rows),
        "completeness_pct": completeness_pct,
        "missing_by_field": {
            "nationality": missing_nat,
            "date_of_birth": missing_dob,
            "batting_style": missing_bat,
            "bowling_style": missing_bowl,
            "international_stats": max(0, total_players - with_intl),
        },
        "sources": [
            {
                "id": s.id,
                "name": s.name,
                "source_type": s.source_type,
                "competitions": s.supported_competitions_json,
                "last_synced_at": s.last_synced_at.isoformat() if s.last_synced_at else None,
                "reliability_score": s.reliability_score,
                "status": s.status,
            }
            for s in sources
        ],
        "jobs": [
            {
                "id": j.id,
                "scope": j.scope,
                "target_key": j.target_key,
                "status": j.status,
                "total_scanned": j.total_scanned,
                "players_enriched": j.players_enriched,
                "fields_recovered": j.fields_recovered,
                "stats_added": j.stats_added,
                "conflicts_flagged": j.conflicts_flagged,
                "error_message": j.error_message,
                "summary": j.summary_json,
                "started_at": j.started_at.isoformat(),
                "completed_at": j.completed_at.isoformat() if j.completed_at else None,
            }
            for j in jobs
        ],
        "conflicts": [
            {
                "stat_id": c.id,
                "player_id": c.player_id,
                "player_name": c.player.full_name if c.player else "Player",
                "format": c.format,
                "competition": c.competition,
                "source_org": c.source_org,
                "discrepancy_note": c.discrepancy_note,
            }
            for c in conflicts_rows
        ],
    }


def run_enrichment_job(
    db: Session,
    scope: str = "all",
    target_key: Optional[str] = None,
    max_wiki_fetches: int = 40,
) -> dict:
    """Execute an incremental, idempotent enrichment job across all players, a season, or one player."""
    ensure_default_sources(db)
    before = get_data_quality_report(db)
    job = EnrichmentJob(scope=scope, target_key=target_key, status="running")
    db.add(job)
    db.commit()
    db.refresh(job)

    try:
        reg_enriched, reg_fields = enrich_from_cricsheet_register(db)

        if scope == "player" and target_key:
            if target_key.isdigit():
                targets = db.query(Player).filter(Player.id == int(target_key)).all()
            else:
                targets = db.query(Player).filter(Player.slug == target_key).all()
        elif scope == "season" and target_key and target_key.isdigit():
            season = db.query(Season).filter(Season.year == int(target_key)).first()
            pids = [sp.player_id for sp in db.query(SeasonPlayer).filter(SeasonPlayer.season_id == season.id).all()] if season else []
            targets = db.query(Player).filter(Player.id.in_(pids)).all() if pids else []
        else:
            # Prioritize incomplete players first
            targets = (
                db.query(Player)
                .filter((Player.batting_style == None) | (Player.date_of_birth == None))  # noqa: E711
                .order_by(Player.id)
                .limit(max_wiki_fetches)
                .all()
            )

        wiki_enriched = 0
        wiki_fields = 0
        wiki_stats = 0
        wiki_conflicts = 0
        for pl in targets[:max_wiki_fetches]:
            res = enrich_player_from_wikipedia(db, pl)
            if res["enriched"]:
                wiki_enriched += 1
            wiki_fields += res["fields"]
            wiki_stats += res["stats"]
            wiki_conflicts += res["conflicts"]

        wiki_src = db.query(EnrichmentSource).filter(EnrichmentSource.name == "Wikipedia Cricketer Infobox").first()
        if wiki_src:
            wiki_src.last_synced_at = utcnow()
            wiki_src.status = "active"

        db.commit()
        after = get_data_quality_report(db)

        job.status = "completed"
        job.total_scanned = len(targets)
        job.players_enriched = reg_enriched + wiki_enriched
        job.fields_recovered = reg_fields + wiki_fields
        job.stats_added = wiki_stats
        job.conflicts_flagged = wiki_conflicts
        job.completed_at = utcnow()
        job.summary_json = {
            "before_completeness_pct": before["completeness_pct"],
            "after_completeness_pct": after["completeness_pct"],
            "register_players_enriched": reg_enriched,
            "wiki_players_enriched": wiki_enriched,
        }
        db.commit()
    except Exception as exc:
        db.rollback()
        job = db.query(EnrichmentJob).filter(EnrichmentJob.id == job.id).first()
        if job:
            job.status = "failed"
            job.error_message = str(exc)[:500]
            job.completed_at = utcnow()
            db.commit()

    return get_data_quality_report(db)


def resolve_stat_conflict(db: Session, stat_id: int, action: str = "approve") -> tuple[bool, str]:
    row = db.query(PlayerGlobalStat).filter(PlayerGlobalStat.id == stat_id).first()
    if not row:
        return False, "Stat record not found."
    if action == "approve":
        row.verification_status = "verified"
        row.discrepancy_note = None
    else:
        db.delete(row)
    db.commit()
    return True, f"Conflict {action}d."
