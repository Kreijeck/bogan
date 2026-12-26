"""
Elo-Wertung für Mehrspieler-Partien.

Jede Partie wird als Folge von Duellen gewertet: Jeder Spieler wird mit jedem Mitspieler verglichen
(besser platziert = Sieg, gleicher Platz = Unentschieden). Die Summe der Abweichungen vom erwarteten
Ergebnis wird mit K / (Anzahl Gegner) skaliert, damit große Runden nicht stärker zählen als kleine.

Nicht gewertet werden Koop-Spiele, Spieler aus cfg.IGNORED_PLAYERS sowie Partien mit weniger als
zwei gewerteten Spielern.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session, joinedload, selectinload

import bogan.config as cfg
from bogan.db.models import Game, PlayerPos

START_RATING = 1000
K_FACTOR = 32
# Unter dieser Anzahl gewerteter Partien gilt eine Wertung als vorläufig
MIN_GAMES = 5
# Brettspiele erscheinen auf der Elo-Seite erst ab dieser Anzahl gewerteter Partien ("mehr als 5x gespielt")
MIN_BOARDGAME_PLAYS = 6


@dataclass
class EloEntry:
    name: str
    rating: float = START_RATING
    games: int = 0
    peak: float = START_RATING
    last_change: float = 0.0
    last_played: date | None = None

    @property
    def provisional(self) -> bool:
        return self.games < MIN_GAMES


def expected_score(rating: float, opponent_rating: float) -> float:
    return 1 / (1 + 10 ** ((opponent_rating - rating) / 400))


def rating_changes(ratings: dict[str, float], positions: dict[str, int], k: float = K_FACTOR) -> dict[str, float]:
    """Elo-Änderung je Spieler für eine Partie (`positions`: Name -> Platz, 1 = bester)."""
    names = list(positions)
    opponents = len(names) - 1
    changes = {}
    for name in names:
        delta = 0.0
        for other in names:
            if other == name:
                continue
            actual = 1.0 if positions[name] < positions[other] else 0.5 if positions[name] == positions[other] else 0.0
            delta += actual - expected_score(ratings[name], ratings[other])
        changes[name] = k * delta / opponents
    return changes


def is_rated(game: Game) -> bool:
    return not game.boardgame.koop


def _rated_positions(game: Game, ignored: set[str]) -> dict[str, int] | None:
    """Platzierungen der gewerteten Spieler oder None, wenn die Partie nicht in die Elo eingeht."""
    if not is_rated(game):
        return None
    positions = {p["name"]: p["position"] for p in game.get_sorted_players() if p["name"] not in ignored}
    return positions if len(positions) >= 2 else None


def compute_elo(games: list[Game]) -> list[EloEntry]:
    """Berechnet die Elo-Wertung über `games` (chronologisch) und liefert die Spieler absteigend nach Wertung,
    vorläufige Wertungen stehen hinter allen anderen."""
    ignored = set(cfg.IGNORED_PLAYERS)
    entries: dict[str, EloEntry] = {}

    for game in sorted(games, key=lambda g: (g.datum or date.min, g.id)):
        positions = _rated_positions(game, ignored)
        if positions is None:
            continue

        for name in positions:
            entries.setdefault(name, EloEntry(name))
        changes = rating_changes({name: entries[name].rating for name in positions}, positions)

        for name, change in changes.items():
            entry = entries[name]
            entry.rating += change
            entry.games += 1
            entry.peak = max(entry.peak, entry.rating)
            entry.last_change = change
            entry.last_played = game.datum

    return sorted(entries.values(), key=lambda e: (e.provisional, -e.rating, e.name))


def elo_per_boardgame(games: list[Game], min_plays: int = MIN_BOARDGAME_PLAYS, top_n: int = 3) -> list[dict]:
    """Elo je Brettspiel für alle Spiele mit mindestens `min_plays` gewerteten Partien,
    sortiert nach Anzahl Partien. Je Spiel werden die besten `top_n` Spieler geliefert."""
    ignored = set(cfg.IGNORED_PLAYERS)
    games_by_boardgame: dict[int, list[Game]] = defaultdict(list)
    for game in games:
        if _rated_positions(game, ignored) is not None:
            games_by_boardgame[game.boardgame_id].append(game)

    result = []
    for boardgame_games in games_by_boardgame.values():
        if len(boardgame_games) < min_plays:
            continue
        boardgame = boardgame_games[0].boardgame
        result.append({
            "name": boardgame.name,
            "bgg_id": boardgame.bgg_id,
            "img_small": boardgame.img_small,
            "plays": len(boardgame_games),
            "top": compute_elo(boardgame_games)[:top_n],
        })
    return sorted(result, key=lambda entry: (-entry["plays"], entry["name"]))


def load_rated_games(session: Session) -> list[Game]:
    """Alle Partien inkl. Brettspiel und Spielern in wenigen Abfragen (für die Gesamtwertung)."""
    return (
        session.query(Game)
        .options(joinedload(Game.boardgame), selectinload(Game.player_pos).joinedload(PlayerPos.player))
        .all()
    )
