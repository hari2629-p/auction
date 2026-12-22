"""Canonical Player Identity & Alias Resolution Service.

Ensures every real-world cricketer has a single canonical Player ID across all seasons,
datasets, and sources, while never blindly merging different players with similar names.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Optional

from sqlalchemy.orm import Session

from app.db.models import (
    AuctionPurchase,
    Player,
    PlayerAlias,
    PlayerStat,
    Retention,
    SeasonPlayer,
)


def normalize_player_name(name: str) -> str:
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[.\-'’`]", " ", s)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def slugify_name(name: str) -> str:
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-zA-Z0-9]+", "-", s.strip().lower()).strip("-")


# Verified canonical alias table: normalized alias -> canonical full name
KNOWN_CANONICAL_ALIASES: dict[str, str] = {
    "jp duminy": "Jean-Paul Duminy",
    "j p duminy": "Jean-Paul Duminy",
    "jean paul duminy": "Jean-Paul Duminy",
    "jean-paul duminy": "Jean-Paul Duminy",
    "surya kumar yadav": "Suryakumar Yadav",
    "suryakumar yadav": "Suryakumar Yadav",
    "varun chakravarthy": "Varun Chakaravarthy",
    "varun chakaravarthy": "Varun Chakaravarthy",
    "lokesh rahul": "KL Rahul",
    "kl rahul": "KL Rahul",
    "k l rahul": "KL Rahul",
    "ab de villiers": "AB de Villiers",
    "a b de villiers": "AB de Villiers",
    "ms dhoni": "MS Dhoni",
    "m s dhoni": "MS Dhoni",
    "mahendra singh dhoni": "MS Dhoni",
    "faf du plessis": "Faf du Plessis",
    "francois du plessis": "Faf du Plessis",
    "mujeeb ur rahman": "Mujeeb Zadran",
    "mujeeb zadran": "Mujeeb Zadran",
    "rasikh salam": "Rasikh Salam",
    "rasikh dar": "Rasikh Salam",
    "t natarajan": "T Natarajan",
    "thangarasu natarajan": "T Natarajan",
    "krishnappa gowtham": "Krishnappa Gowtham",
    "k gowtham": "Krishnappa Gowtham",
    "prasidh krishna": "Prasidh Krishna",
    "m prasidh krishna": "Prasidh Krishna",
    "zaheer khan": "Zaheer Khan",
    "sandeep lamichhane": "Sandeep Lamichhane",
    "mohammad nabi": "Mohammad Nabi",
    "mohammed shami": "Mohammed Shami",
    "mohammed siraj": "Mohammed Siraj",
    "vyshak vijaykumar": "Vijaykumar Vyshak",
    "vijaykumar vyshak": "Vijaykumar Vyshak",
}


def register_alias(db: Session, player: Player, alias_name: str, source_name: Optional[str] = None) -> None:
    norm = normalize_player_name(alias_name)
    if not norm:
        return
    existing = db.query(PlayerAlias).filter(PlayerAlias.normalized_name == norm).first()
    if existing:
        return
    db.add(
        PlayerAlias(
            player_id=player.id,
            alias_name=alias_name.strip(),
            normalized_name=norm,
            source_name=source_name,
        )
    )
    db.flush()


def resolve_canonical_player(
    db: Session,
    full_name: str,
    nationality: Optional[str] = None,
    primary_role: str = "BAT",
    sub_role: Optional[str] = None,
    batting_style: Optional[str] = None,
    bowling_style: Optional[str] = None,
    photo_url: Optional[str] = None,
    source_name: Optional[str] = None,
) -> Player:
    """Resolve `full_name` to a canonical Player row, creating it if genuinely new."""
    norm = normalize_player_name(full_name)
    canonical_display = KNOWN_CANONICAL_ALIASES.get(norm, full_name.strip())
    canonical_norm = normalize_player_name(canonical_display)
    canonical_slug = slugify_name(canonical_display)

    # 1. Exact alias lookup (only if nationality matches or is unspecified)
    alias_row = db.query(PlayerAlias).filter(PlayerAlias.normalized_name == norm).first()
    if alias_row and alias_row.player:
        if not nationality or not alias_row.player.nationality or alias_row.player.nationality.lower() == nationality.lower():
            return alias_row.player

    alias_canon = db.query(PlayerAlias).filter(PlayerAlias.normalized_name == canonical_norm).first()
    if alias_canon and alias_canon.player:
        if not nationality or not alias_canon.player.nationality or alias_canon.player.nationality.lower() == nationality.lower():
            register_alias(db, alias_canon.player, full_name, source_name)
            return alias_canon.player

    # 2. Slug lookup
    by_slug = db.query(Player).filter(Player.slug == canonical_slug).first()
    if by_slug:
        # Guard against different nationality collision
        if nationality and by_slug.nationality and by_slug.nationality.lower() != nationality.lower():
            # Keep separate slug with nationality suffix
            unique_slug = f"{canonical_slug}-{slugify_name(nationality)}"
            by_u = db.query(Player).filter(Player.slug == unique_slug).first()
            if by_u:
                return by_u
            p = Player(
                slug=unique_slug,
                full_name=canonical_display,
                nationality=nationality,
                is_overseas=nationality.lower() != "india",
                primary_role=primary_role,
                sub_role=sub_role,
                batting_style=batting_style,
                bowling_style=bowling_style,
                photo_url=photo_url,
            )
            db.add(p)
            db.flush()
            return p
        register_alias(db, by_slug, full_name, source_name)
        return by_slug

    # 3. Create new canonical Player
    nat = nationality or "India"
    player = Player(
        slug=canonical_slug,
        full_name=canonical_display,
        nationality=nat,
        is_overseas=nat.lower() != "india",
        primary_role=primary_role,
        sub_role=sub_role,
        batting_style=batting_style,
        bowling_style=bowling_style,
        photo_url=photo_url,
    )
    db.add(player)
    db.flush()
    register_alias(db, player, canonical_display, source_name)
    if norm != canonical_norm:
        register_alias(db, player, full_name, source_name)
    return player


def _merge_two_players(db: Session, keep: Player, drop: Player) -> None:
    """Merge `drop` Player into canonical `keep` Player, updating all foreign keys safely."""
    register_alias(db, keep, drop.full_name, "identity_consolidation")

    # 1. Re-point SeasonPlayers (merge if same season_id exists on both)
    drop_sps = db.query(SeasonPlayer).filter(SeasonPlayer.player_id == drop.id).all()
    for dsp in drop_sps:
        ksp = (
            db.query(SeasonPlayer)
            .filter(SeasonPlayer.season_id == dsp.season_id, SeasonPlayer.player_id == keep.id)
            .first()
        )
        if not ksp:
            dsp.player_id = keep.id
        else:
            # Merge missing fields & stats into ksp, re-point purchases, then delete dsp
            if not ksp.expected_value_hint and dsp.expected_value_hint:
                ksp.expected_value_hint = dsp.expected_value_hint
            if dsp.rtm_eligible:
                ksp.rtm_eligible = True
                ksp.previous_team_id = ksp.previous_team_id or dsp.previous_team_id
            if dsp.is_retained_historically:
                ksp.is_retained_historically = True

            k_stat = db.query(PlayerStat).filter(PlayerStat.season_player_id == ksp.id).first()
            d_stat = db.query(PlayerStat).filter(PlayerStat.season_player_id == dsp.id).first()
            if d_stat and d_stat.stats_available and (not k_stat or not k_stat.stats_available):
                if k_stat:
                    db.delete(k_stat)
                    db.flush()
                d_stat.season_player_id = ksp.id
                d_stat.player_id = keep.id
            elif d_stat:
                db.delete(d_stat)

            for pur in db.query(AuctionPurchase).filter(AuctionPurchase.season_player_id == dsp.id).all():
                existing_pur = (
                    db.query(AuctionPurchase)
                    .filter(AuctionPurchase.room_id == pur.room_id, AuctionPurchase.season_player_id == ksp.id)
                    .first()
                )
                if existing_pur:
                    if pur.auction_team:
                        pur.auction_team.remaining_purse = round(pur.auction_team.remaining_purse + pur.price, 2)
                    db.delete(pur)
                else:
                    pur.season_player_id = ksp.id
                    pur.player_id = keep.id
            from app.db.models import AuctionRoom, Bid
            for bid in db.query(Bid).filter(Bid.season_player_id == dsp.id).all():
                bid.season_player_id = ksp.id
            for rm in db.query(AuctionRoom).filter(AuctionRoom.current_season_player_id == dsp.id).all():
                rm.current_season_player_id = ksp.id
            db.flush()
            db.delete(dsp)

    # 2. Re-point remaining PlayerStats, Retentions, AuctionPurchases, Aliases
    for st in db.query(PlayerStat).filter(PlayerStat.player_id == drop.id).all():
        st.player_id = keep.id
    for ret in db.query(Retention).filter(Retention.player_id == drop.id).all():
        existing_ret = (
            db.query(Retention)
            .filter(Retention.season_id == ret.season_id, Retention.player_id == keep.id)
            .first()
        )
        if existing_ret:
            db.delete(ret)
        else:
            ret.player_id = keep.id
    for pur in db.query(AuctionPurchase).filter(AuctionPurchase.player_id == drop.id).all():
        pur.player_id = keep.id
    for al in db.query(PlayerAlias).filter(PlayerAlias.player_id == drop.id).all():
        al.player_id = keep.id

    db.flush()
    db.delete(drop)
    db.flush()


def consolidate_duplicate_players(db: Session) -> dict:
    """Audit all Player records and consolidate verified duplicate identities."""
    players = db.query(Player).order_by(Player.id).all()
    by_canonical_key: dict[tuple[str, str], list[Player]] = {}
    uncertain: list[dict] = []

    for p in players:
        norm = normalize_player_name(p.full_name)
        canon_name = KNOWN_CANONICAL_ALIASES.get(norm, p.full_name.strip())
        canon_norm = normalize_player_name(canon_name)
        nat_key = (p.nationality or "").strip().lower()
        # Normalize West Indies island nationalities for known WI players if needed
        by_canonical_key.setdefault((canon_norm, nat_key), []).append(p)

    detected = 0
    consolidated = 0
    for (canon_norm, _nat), group in by_canonical_key.items():
        if len(group) <= 1:
            # Ensure canonical display name & alias exist
            p = group[0]
            register_alias(db, p, p.full_name, "audit")
            if canon_norm in KNOWN_CANONICAL_ALIASES:
                p.full_name = KNOWN_CANONICAL_ALIASES[canon_norm]
            continue

        detected += len(group) - 1
        # Prefer the player whose full_name already matches the canonical name
        canon_display = KNOWN_CANONICAL_ALIASES.get(canon_norm, group[0].full_name)
        keep = next((g for g in group if g.full_name == canon_display), group[0])
        keep.full_name = canon_display
        for dup in group:
            if dup.id != keep.id:
                _merge_two_players(db, keep, dup)
                consolidated += 1

    db.commit()
    return {
        "detected": detected,
        "consolidated": consolidated,
        "uncertain_for_review": uncertain,
    }
