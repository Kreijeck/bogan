from bogan.db import update_db
from bogan.db.models import Boardgame, Game, PlayerPos, db
from bogan.main.lib.role_stats import calculate_role_statistics, missing_role_players, split_roles


def test_split_roles_separates_combinations_and_drops_team():
    assert split_roles("Team 1 - Licht／Wasser／") == ["Licht", "Wasser"]
    assert split_roles("Team 2") == []
    assert split_roles("Teufel") == ["Teufel"]
    assert split_roles(None) == []


def _game(*positions):
    return Game(player_pos=[PlayerPos(player=player, role=role, win=win, points=0) for player, role, win in positions])


def test_role_statistics_overall_and_per_player(app):
    game = Game.query.one()
    anna, ben, carl = (pp.player for pp in game.player_pos)
    games = [
        _game((anna, "Teufel", True), (ben, "Mensch", False), (carl, "Mensch", False)),
        _game((anna, "Mensch", False), (ben, "Teufel", False), (carl, None, True)),
    ]

    mensch, teufel = sorted(calculate_role_statistics(games), key=lambda role: role["name"])

    assert (teufel["plays"], teufel["wins"], teufel["win_rate"]) == (2, 1, 50)
    assert [(p["name"], p["wins"], p["plays"]) for p in teufel["players"]] == [("Anna", 1, 1), ("Ben", 0, 1)]
    assert (mensch["plays"], mensch["wins"], mensch["avg_points"]) == (3, 0, None)


def test_role_cut_off_by_bgg_is_completed_only_if_unambiguous(app):
    anna, ben, carl = (pp.player for pp in Game.query.one().player_pos)
    games = [
        _game(
            (anna, "Magnet／Säure／Sand", True),
            (ben, "Team 1 - Lava／Licht／Eis／Erde／Mag", False),  # 32 Zeichen: "Mag" -> "Magnet"
            (carl, "Team 2 - Erde／Luft／Säure／Blitz／S", False),  # "S" passt auf Säure und Sand
        )
    ]

    plays = {role["name"]: role["plays"] for role in calculate_role_statistics(games)}

    assert plays["Magnet"] == 2
    assert not {"Mag", "S"} & plays.keys()


def test_sync_stores_role_and_boardgame_page_shows_it(app, client, monkeypatch):
    monkeypatch.setattr(update_db, "ask_boardgame", lambda ids, names=None: [])
    monkeypatch.setattr(update_db.cfg, "ROLE_BOARDGAME_IDS", {1001})
    play = {
        "@id": "5001",
        "@date": "2026-03-01",
        "@length": "60",
        "@location": "Wohnzimmer",
        "item": {"@objectid": "1001"},
        "players": {"player": [{"@name": "Anna", "@win": "1", "@color": "Teufel"}]},
    }
    boardgame = Boardgame.query.one()
    monkeypatch.setattr(update_db, "get_boardgames", lambda session, games: {1001: boardgame})

    update_db.sync_games(db.session, [play])

    assert PlayerPos.query.one().role == "Teufel"
    page = client.get("/boardgame/1001").get_data(as_text=True)
    assert "Rollen-Statistik" in page and "Teufel" in page

    monkeypatch.setattr(update_db.cfg, "ROLE_BOARDGAME_IDS", set())
    assert "Rollen-Statistik" not in client.get("/boardgame/1001").get_data(as_text=True)

def test_games_with_missing_roles_are_marked(app, client, monkeypatch):
    game = Game.query.one()
    assert missing_role_players(game) == []  # Spiel ohne Rollenstatistik

    monkeypatch.setattr(update_db.cfg, "ROLE_BOARDGAME_IDS", {1001})
    game.player_pos[0].role = "Teufel"
    game.player_pos[1].role = "Team 1"  # nur Team, keine Rolle
    db.session.commit()
    assert missing_role_players(game) == ["Ben", "Carl"]

    boardgame_page = client.get("/boardgame/1001").get_data(as_text=True)
    assert "1 von 1 Partien ohne vollständige Rollen" in boardgame_page and "01.03.2026" in boardgame_page
    assert "Rollen fehlen für:</strong> Ben, Carl" in client.get(f"/game/{game.id}").get_data(as_text=True)
    assert "Rollen fehlen" in client.get("/games").get_data(as_text=True)
