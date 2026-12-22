from datetime import date

import pytest

from bogan.db.models import Boardgame, Game, Location, Player, PlayerPos, db
from bogan.main.lib.elo import (
    K_FACTOR,
    START_RATING,
    compute_elo,
    elo_per_boardgame,
    rating_changes,
)


def test_two_equal_players_win_and_lose_half_k():
    changes = rating_changes({"A": 1000, "B": 1000}, {"A": 1, "B": 2})
    assert changes == {"A": K_FACTOR / 2, "B": -K_FACTOR / 2}


def test_tie_between_equal_players_changes_nothing():
    assert rating_changes({"A": 1000, "B": 1000}, {"A": 1, "B": 1}) == {"A": 0, "B": 0}


def test_multiplayer_changes_are_zero_sum_and_capped():
    changes = rating_changes({"A": 1200, "B": 1000, "C": 900, "D": 1000}, {"A": 4, "B": 1, "C": 2, "D": 2})
    assert sum(changes.values()) == pytest.approx(0)
    assert all(abs(change) <= K_FACTOR for change in changes.values())
    assert changes["B"] > 0 > changes["A"]


def test_upset_win_gains_more_than_expected_win():
    upset = rating_changes({"weak": 900, "strong": 1100}, {"weak": 1, "strong": 2})["weak"]
    expected = rating_changes({"weak": 900, "strong": 1100}, {"weak": 2, "strong": 1})["strong"]
    assert upset > expected > 0


def _add_game(bgg_id, boardgame, results, day=1):
    location = db.session.query(Location).one()
    game = Game(game_bgg_id=bgg_id, datum=date(2026, 4, day), playtime=30, boardgame=boardgame, location=location)
    db.session.add(game)
    for name, win, points in results:
        player = db.session.query(Player).filter_by(name=name).first() or Player(name=name)
        game.player_pos.append(PlayerPos(player=player, win=win, points=points))
    return game


def test_compute_elo_skips_koop_solo_and_ignored_players(app):
    koop = Boardgame(bgg_id=2002, name_primary="Koop", name="Koop", img="", img_small="", yearpublished=2020,
                     minplayers=1, maxplayers=4, playtime=60, rating=7, weight=2, koop=True)
    normal = db.session.query(Boardgame).filter_by(bgg_id=1001).one()
    _add_game(7001, koop, [("Anna", True, 1), ("Ben", True, 1)])
    _add_game(7002, normal, [("Anna", True, 10)], day=2)  # Solo
    _add_game(7003, normal, [("Ben", True, 10), ("Bot", False, 50)], day=3)  # nur Bot als Gegner
    db.session.commit()

    entries = {e.name: e for e in compute_elo(db.session.query(Game).all())}
    # Gewertet wird nur die Seed-Partie (Anna 1., Ben 2., Carl 3.)
    assert {name: e.games for name, e in entries.items()} == {"Anna": 1, "Ben": 1, "Carl": 1}
    assert entries["Anna"].rating > START_RATING > entries["Carl"].rating
    assert all(e.provisional for e in entries.values())


def test_elo_per_boardgame_requires_more_than_five_plays(app, client):
    boardgame = db.session.query(Boardgame).filter_by(bgg_id=1001).one()
    for day in range(2, 6):  # mit der Seed-Partie 5 gewertete Partien
        _add_game(8000 + day, boardgame, [("Anna", True, 10), ("Ben", False, 5)], day=day)
    db.session.commit()
    assert elo_per_boardgame(db.session.query(Game).all()) == []

    _add_game(8010, boardgame, [("Anna", True, 10), ("Ben", False, 5)], day=10)
    db.session.commit()
    [entry] = elo_per_boardgame(db.session.query(Game).all())
    assert entry["plays"] == 6
    assert [e.name for e in entry["top"]] == ["Anna", "Ben", "Carl"]

    html = client.get("/elo").get_data(as_text=True)
    assert "Elo je Brettspiel" in html and "/boardgame/1001" in html


def test_elo_page_and_boardgame_section_render(client):
    html = client.get("/elo").get_data(as_text=True)
    assert "Elo-Rangliste" in html and "Anna" in html and "Vorläufige Wertungen" in html

    html = client.get("/boardgame/1001").get_data(as_text=True)
    assert "Elo in Testspiel" in html and "vorläufig" in html
