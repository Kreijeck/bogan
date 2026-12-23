"""
Jahresrückblick für die Startseite.

Berechnet Kennzahlen, Top-Listen und Rekorde aller Partien eines Kalenderjahres.
"""

from collections import Counter
from datetime import date

from sqlalchemy import extract, func
from sqlalchemy.orm import Session, joinedload, selectinload

import bogan.config as cfg
from bogan.db.models import Game, PlayerPos

GERMAN_MONTHS = [
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
]


def search_date_text(day: date | None) -> str:
    """Datum für die Live-Suchen (data-searchable), z.B. "24.06.2026 juni 2026"."""
    if not day:
        return ""
    return f"{day.strftime('%d.%m.%Y')} {GERMAN_MONTHS[day.month - 1].lower()} {day.year}"


def available_years(session: Session) -> list[int]:
    """Alle Jahre mit mindestens einer Partie, neuestes zuerst."""
    years = session.query(extract("year", Game.datum)).filter(Game.datum.isnot(None)).distinct().all()
    return sorted((int(year) for (year,) in years), reverse=True)


def default_review_year(today: date, years: list[int]) -> int | None:
    """Im Januar wird noch das Vorjahr gezeigt, sonst das laufende Jahr; ohne Partien das letzte Jahr mit Daten."""
    preferred = today.year if today.month > 1 else today.year - 1
    if preferred in years:
        return preferred
    return years[0] if years else None


def _games_in_year(session: Session, year: int) -> list[Game]:
    return (
        session.query(Game)
        .filter(Game.datum >= date(year, 1, 1), Game.datum <= date(year, 12, 31))
        .options(
            joinedload(Game.boardgame),
            joinedload(Game.location),
            selectinload(Game.player_pos).joinedload(PlayerPos.player),
        )
        .order_by(Game.datum)
        .all()
    )


def _count_games_in_year(session: Session, year: int) -> int:
    return session.query(Game).filter(Game.datum >= date(year, 1, 1), Game.datum <= date(year, 12, 31)).count()


def _first_play_dates(session: Session) -> dict[int, date]:
    """Datum der allerersten Partie je Brettspiel (über alle Jahre)."""
    rows = session.query(Game.boardgame_id, func.min(Game.datum)).group_by(Game.boardgame_id).all()
    return dict(rows)


def _ranked(counter: Counter, sort_name=lambda key: key) -> list[tuple]:
    """Einträge nach Anzahl absteigend, bei Gleichstand alphabetisch (stabile Reihenfolge)."""
    return sorted(counter.items(), key=lambda item: (-item[1], sort_name(item[0])))


def get_year_review(session: Session, year: int) -> dict | None:
    """Erstellt den Jahresrückblick für `year` oder None, wenn in dem Jahr keine Partien gespielt wurden."""
    games = _games_in_year(session, year)
    if not games:
        return None

    ignored = set(cfg.IGNORED_PLAYERS)
    boardgame_counter: Counter[int] = Counter()
    boardgames = {}
    plays_per_player: Counter[str] = Counter()
    wins_per_player: Counter[str] = Counter()
    month_counter: Counter[int] = Counter()
    play_days = set()
    total_minutes = 0

    for game in games:
        boardgame_counter[game.boardgame.id] += 1
        boardgames[game.boardgame.id] = game.boardgame
        month_counter[game.datum.month] += 1
        play_days.add(game.datum)
        if game.playtime and game.playtime > 0:
            total_minutes += game.playtime

        for player in game.get_sorted_players():
            if player["name"] in ignored:
                continue
            plays_per_player[player["name"]] += 1
            if player["position"] == 1:
                wins_per_player[player["name"]] += 1

    def boardgame_entry(boardgame_id: int, count: int) -> dict:
        bg = boardgames[boardgame_id]
        return {"name": bg.name, "bgg_id": bg.bgg_id, "img_small": bg.img_small, "count": count}

    first_plays = _first_play_dates(session)
    new_boardgame_ids = [bg_id for bg_id in boardgames if first_plays.get(bg_id) and first_plays[bg_id].year == year]
    new_boardgames = sorted(
        (boardgame_entry(bg_id, boardgame_counter[bg_id]) for bg_id in new_boardgame_ids),
        key=lambda entry: (-entry["count"], entry["name"]),
    )

    # Vollständige Listen (absteigend, bei Gleichstand alphabetisch); das Template zeigt die Top 3 und klappt den Rest auf
    top_boardgames = [
        boardgame_entry(bg_id, count) for bg_id, count in _ranked(boardgame_counter, lambda bg_id: boardgames[bg_id].name)
    ]
    top_players = [{"name": name, "count": count} for name, count in _ranked(plays_per_player)]
    top_winners = [
        {"name": name, "wins": wins, "win_rate": round(100 * wins / plays_per_player[name], 1)}
        for name, wins in _ranked(wins_per_player)
    ]

    longest = max((g for g in games if g.playtime), key=lambda g: g.playtime, default=None)
    busiest_month, busiest_month_count = month_counter.most_common(1)[0]

    previous_count = _count_games_in_year(session, year - 1)
    change_percent = round(100 * (len(games) - previous_count) / previous_count) if previous_count else None

    return {
        "year": year,
        "total_games": len(games),
        "total_hours": round(total_minutes / 60),
        "distinct_boardgames": len(boardgames),
        "active_players": len(plays_per_player),
        "play_days": len(play_days),
        "previous_year_games": previous_count,
        "change_percent": change_percent,
        "top_boardgames": top_boardgames,
        "top_players": top_players,
        "top_winners": top_winners,
        "new_boardgames": new_boardgames,
        "busiest_month": {
            "name": GERMAN_MONTHS[busiest_month - 1],
            "number": busiest_month,
            "count": busiest_month_count,
        },
        "longest_game": {
            "boardgame": longest.boardgame.name,
            "minutes": longest.playtime,
            "game_id": longest.id,
            "datum_fmt": longest.datum.strftime("%d.%m.%Y"),
        } if longest else None,
    }
