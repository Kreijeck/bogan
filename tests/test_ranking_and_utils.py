import pytest

from bogan.db.models import Game, db, rank_player_positions
from bogan.main.lib.boardgame_ranking import (
    calculate_player_statistics,
    calculate_win_statistics,
)
from bogan.main.lib.event_analysis import (
    _normalize_player_filter,
    get_event,
    prepare_all_rankings,
)
from bogan.main.lib.player_stats import get_player_stats
from bogan.main.lib.year_review import get_year_review
from bogan.utils import ensure_event_file, nested_get


def test_event_file_is_seeded_once_and_not_overwritten(tmp_path):
    default, target = tmp_path / "default.yaml", tmp_path / "instance" / "events.yaml"
    default.write_text("A: 1\n", encoding="utf-8")
    ensure_event_file(str(target), str(default))
    assert target.read_text(encoding="utf-8") == "A: 1\n"

    target.write_text("B: 2\n", encoding="utf-8")
    ensure_event_file(str(target), str(default))
    assert target.read_text(encoding="utf-8") == "B: 2\n"


class FakePos:
    def __init__(self, id, win, points):
        self.id, self.win, self.points = id, win, points


def ranks(positions):
    return [(pp.id, rank) for pp, rank in rank_player_positions(positions)]


def test_ranking_win_beats_points():
    assert ranks([FakePos(1, False, 50), FakePos(2, True, 5)]) == [(2, 1), (1, 2)]


def test_ranking_ties_share_place_and_skip_next():
    positions = [FakePos(1, False, 10), FakePos(2, False, 10), FakePos(3, False, 5)]
    assert ranks(positions) == [(1, 1), (2, 1), (3, 3)]


def test_ranking_none_points_count_as_zero():
    assert ranks([FakePos(1, False, None), FakePos(2, False, 0.0), FakePos(3, False, 1)]) == [(3, 1), (1, 2), (2, 2)]


def test_game_sorted_players_use_shared_ranking(app):
    game = Game.query.one()
    assert [(p["name"], p["position"]) for p in game.get_sorted_players()] == [("Anna", 1), ("Ben", 2), ("Carl", 3)]


def test_duplicate_bgg_play_id_is_rejected(app):
    from sqlalchemy.exc import IntegrityError

    from bogan.db.models import db

    existing = Game.query.one()
    db.session.add(Game(game_bgg_id=existing.game_bgg_id, boardgame_id=existing.boardgame_id, location_id=existing.location_id))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


@pytest.mark.parametrize(
    ("keys", "cast", "expected"),
    [
        (["a", "b"], None, 1),
        (["list", 1], None, "y"),
        (["list", 5], None, None),
        (["missing", "x"], None, None),
        (["a", "b"], str, "1"),
    ],
)
def test_nested_get(keys, cast, expected):
    data = {"a": {"b": 1}, "list": ["x", "y"]}
    assert nested_get(data, keys, cast) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, []), ("None", []), (" Anna ", ["Anna"]), (["Anna", None, "None", " Ben "], ["Anna", "Ben"])],
)
def test_normalize_player_filter(value, expected):
    assert _normalize_player_filter(value) == expected


def test_event_ranking_respects_included_players(app):
    event = get_event("Testevent 2026")
    all_players = [name for name, _ in prepare_all_rankings(event)["ranking_default"]]
    assert set(all_players) == {"Anna", "Ben", "Carl"}

    # Whitelist: Partien mit Spielern außerhalb der Liste fallen komplett heraus
    event["included_players"] = ["Anna", "Ben"]
    assert prepare_all_rankings(event)["games"] == []


def test_event_ranking_respects_ignored_players(app):
    event = get_event("Testevent 2026")
    event["ignored_player"] = ["Carl"]
    names = [name for name, _ in prepare_all_rankings(event)["ranking_default"]]
    assert set(names) == {"Anna", "Ben"}


def test_lost_coop_game_has_no_winner_anywhere(app, client):
    game = Game.query.one()
    game.boardgame.koop = True
    for pp in game.player_pos:
        pp.win, pp.points = False, 0
    db.session.commit()

    assert [s["wins"] for s in calculate_win_statistics([game])] == [0] * 3
    assert [s["wins"] for s in calculate_player_statistics([game])] == [0] * 3
    stats = get_player_stats("Anna", db.session)
    assert (stats["wins"], stats["avg_position"], stats["recent_games"][0]["won"]) == (0, 0, False)
    assert get_year_review(db.session, 2026)["top_winners"] == []
    for url in ["/", "/games", "/boardgame/1001", f"/game/{game.id}", "/player/Anna", "/event/Testevent 2026"]:
        page = client.get(url).get_data(as_text=True)
        assert "Verloren" in page and "Sieger!" not in page and "Sieg!" not in page, url
