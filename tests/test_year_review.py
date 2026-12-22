from datetime import date

from bogan.db.models import Boardgame, Game, Location, Player, PlayerPos, db
from bogan.main.lib.year_review import default_review_year, get_year_review


def test_default_year_shows_previous_year_in_january_and_falls_back_to_latest():
    assert default_review_year(date(2026, 12, 22), [2026, 2025]) == 2026
    assert default_review_year(date(2027, 1, 10), [2027, 2026]) == 2026
    assert default_review_year(date(2026, 6, 1), [2024, 2023]) == 2024
    assert default_review_year(date(2026, 6, 1), []) is None


def test_year_review_counts_and_records(app):
    # Seed: 1 Partie 2026 (Anna gewinnt, 60 min). Zusätzlich eine Partie 2025 mit demselben Spiel
    # und eine 2026 mit einem Bot, der nicht in die Spielerwertung zählt.
    boardgame = db.session.query(Boardgame).one()
    location = db.session.query(Location).one()
    anna = db.session.query(Player).filter_by(name="Anna").one()
    bot = Player(name="Bot")
    db.session.add_all([
        Game(game_bgg_id=6001, datum=date(2025, 5, 1), playtime=30, boardgame=boardgame, location=location,
             player_pos=[PlayerPos(player=anna, win=True, points=3)]),
        Game(game_bgg_id=6002, datum=date(2026, 3, 20), playtime=120, boardgame=boardgame, location=location,
             player_pos=[PlayerPos(player=anna, win=False, points=99), PlayerPos(player=bot, win=True, points=1)]),
    ])
    db.session.commit()

    review = get_year_review(db.session, 2026)
    assert review["total_games"] == 2
    assert review["total_hours"] == 3
    assert review["change_percent"] == 100
    assert review["top_boardgames"][0]["count"] == 2
    assert review["new_boardgames"] == []  # erstmals 2025 gespielt
    # Vollständige Liste, bei Gleichstand alphabetisch; Bot wird ignoriert
    assert [(p["name"], p["count"]) for p in review["top_players"]] == [("Anna", 2), ("Ben", 1), ("Carl", 1)]
    assert review["top_winners"][0] == {"name": "Anna", "wins": 1, "win_rate": 50.0}
    assert review["busiest_month"] == {"name": "März", "number": 3, "count": 2}
    assert review["longest_game"]["minutes"] == 120
    assert "highest_score" not in review

    assert get_year_review(db.session, 2020) is None


def test_lists_beyond_top_3_are_collapsible(client):
    game = db.session.query(Game).one()
    game.player_pos.append(PlayerPos(player=Player(name="Dora"), win=False, points=1))
    db.session.commit()

    html = client.get("/").get_data(as_text=True)
    assert "Alle 4 Spieler anzeigen" in html
    details = html[html.index("Alle 4 Spieler anzeigen"):]
    assert "4. Dora" in details[: details.index("</details>")]


def test_busiest_month_links_to_filtered_games(client):
    html = client.get("/").get_data(as_text=True)
    assert "/games?jahr=2026&amp;monat=3" in html

    filtered = client.get("/games?jahr=2026&monat=3").get_data(as_text=True)
    assert "Partien im März 2026" in filtered and "Testspiel" in filtered
    assert "Testspiel" not in client.get("/games?jahr=2026&monat=4").get_data(as_text=True)
    # Ungültige Werte zeigen einfach alle Partien
    assert "Alle Partien" in client.get("/games?jahr=2026&monat=13").get_data(as_text=True)


def test_landing_page_shows_year_review(client):
    html = client.get("/").get_data(as_text=True)
    assert "Jahresrückblick 2026" in html
    # Ungültiges Jahr fällt auf das Standardjahr zurück
    assert "Jahresrückblick 2026" in client.get("/?jahr=1999").get_data(as_text=True)
