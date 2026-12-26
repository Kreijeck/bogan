"""
Rollenstatistik

Wertet für ein Brettspiel aus, wie gut Rollen/Fraktionen abschneiden - insgesamt und je Spieler.
"""

import re
from typing import Any

import bogan.config as cfg
from bogan.db.models import rank_player_positions

# BG Stats trennt mehrere Rollen eines Spielers mit U+FF0F (nicht mit dem normalen "/")
ROLE_SEPARATOR = "／"
# BGG kürzt das Feld "color" nach dieser Länge
BGG_COLOR_MAX_LENGTH = 32
TEAM_PREFIX = re.compile(r"^Team\s*\d+\s*(?:-\s*|$)")


def split_roles(value: str | None) -> list[str]:
    """Zerlegt einen Eintrag wie "Team 1 - Licht／Wasser" in einzelne Rollen (ohne Teamangabe)."""
    if not value:
        return []
    parts = TEAM_PREFIX.sub("", value.strip()).split(ROLE_SEPARATOR)
    return list(dict.fromkeys(part.strip() for part in parts if part.strip()))


def missing_role_players(game) -> list[str]:
    """Spieler einer Partie ohne eingetragene Rolle; leer, wenn das Spiel keine Rollenstatistik hat."""
    if game.boardgame is None or game.boardgame.bgg_id not in cfg.ROLE_BOARDGAME_IDS:
        return []
    # Solopartien zählen wie in get_games_by nicht zur Statistik
    if game.location is not None and game.location.name == "Solospiel":
        return []
    return [pp.player.name for pp in game.player_pos if not split_roles(pp.role)]


def _is_cut_off(value: str | None, roles: list[str]) -> bool:
    """Ist die letzte Rolle einer Kombination möglicherweise von BGG abgeschnitten?"""
    return len(roles) > 1 and len(value) >= BGG_COLOR_MAX_LENGTH and not value.endswith(ROLE_SEPARATOR)


def _roles_per_position(positions: list) -> list[list[str]]:
    """Rollen je PlayerPos. Abgeschnittene Namen werden nur ergänzt, wenn sie eindeutig sind, sonst verworfen."""
    split = [(pp.role, split_roles(pp.role)) for pp in positions]
    known = {role for value, roles in split for role in (roles[:-1] if _is_cut_off(value, roles) else roles)}

    result = []
    for value, roles in split:
        if _is_cut_off(value, roles) and roles[-1] not in known:
            matches = [role for role in known if role.startswith(roles[-1])]
            roles = roles[:-1] + (matches if len(matches) == 1 else [])
        result.append(list(dict.fromkeys(roles)))
    return result


def _summarize(entries: list[tuple]) -> dict[str, Any]:
    """Kennzahlen für eine Liste von (PlayerPos, Platzierung)."""
    plays = len(entries)
    wins = sum(1 for pp, _ in entries if pp.win)
    # Spiele ohne Punktwertung melden 0 Punkte
    points = [pp.points for pp, _ in entries if pp.points]
    return {
        "plays": plays,
        "wins": wins,
        "win_rate": wins / plays * 100,
        "avg_position": sum(rank for _, rank in entries) / plays,
        "avg_points": sum(points) / len(points) if points else None,
    }


def _ranking_key(stats: dict) -> tuple:
    return (-stats["win_rate"], -stats["plays"], stats["name"])


def calculate_role_statistics(games: list) -> list[dict[str, Any]]:
    """
    Args:
        games: Liste der Game-Objekte für ein Brettspiel

    Returns:
        Liste je Rolle (beste Siegquote zuerst), mit den Kennzahlen je Spieler unter "players"
    """
    ranked = [entry for game in games for entry in rank_player_positions(game.player_pos)]
    by_role: dict[str, list[tuple]] = {}
    for entry, roles in zip(ranked, _roles_per_position([pp for pp, _ in ranked])):
        for role in roles:
            by_role.setdefault(role, []).append(entry)

    result = []
    for role, entries in by_role.items():
        by_player: dict[str, list[tuple]] = {}
        for pp, rank in entries:
            by_player.setdefault(pp.player.name, []).append((pp, rank))
        players = [{"name": name, **_summarize(player_entries)} for name, player_entries in by_player.items()]
        result.append({"name": role, **_summarize(entries), "players": sorted(players, key=_ranking_key)})

    return sorted(result, key=_ranking_key)
