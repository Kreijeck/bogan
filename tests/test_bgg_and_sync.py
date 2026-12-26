import json
from datetime import datetime, timedelta

import pytest
import requests
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

import bogan.config as cfg
from bogan.db import ask_bgg, update_db
from bogan.db.models import Game
from bogan.utils import update_status_problem


class FakeResponse:
    def __init__(self, text, status=200):
        self.text, self.status_code, self.ok, self.url = text, status, status < 400, "https://bgg.test"


PLAYS_PAGE = '<plays><play id="{id}"><players><player name="Anna"/></players></play></plays>'
EMPTY_PAGE = "<plays></plays>"


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(ask_bgg.time, "sleep", lambda _: None)


def test_api_call_raises_after_network_errors(monkeypatch):
    calls = []

    def fail(*args, **kwargs):
        calls.append(1)
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(ask_bgg.requests, "get", fail)
    with pytest.raises(ask_bgg.BGGApiError, match="offline"):
        ask_bgg.bgg_api_call_get("plays", {}, repeat=3)
    assert len(calls) == 3


def test_api_call_raises_on_error_status(monkeypatch):
    monkeypatch.setattr(ask_bgg.requests, "get", lambda *a, **k: FakeResponse("", status=503))
    with pytest.raises(ask_bgg.BGGApiError, match="503"):
        ask_bgg.bgg_api_call_get("plays", {})


def test_api_call_retries_until_success(monkeypatch):
    responses = iter([FakeResponse("", status=429), FakeResponse(PLAYS_PAGE.format(id=1))])
    monkeypatch.setattr(ask_bgg.requests, "get", lambda *a, **k: next(responses))
    result = ask_bgg.bgg_api_call_get("plays", {}, nested_paras=["plays", "play"], tag2list=ask_bgg.TAG2LIST_PLAY)
    assert result[0]["@id"] == "1"


def test_ask_games_from_reads_all_pages_until_empty(monkeypatch):
    pages = {1: PLAYS_PAGE.format(id=1), 2: PLAYS_PAGE.format(id=2), 3: EMPTY_PAGE}
    monkeypatch.setattr(ask_bgg.requests, "get", lambda url, params, **k: FakeResponse(pages[params["page"]]))
    assert [game["@id"] for game in ask_bgg.ask_games_from("user")] == ["1", "2"]


def test_ask_games_from_fails_instead_of_returning_partial_list(monkeypatch):
    def get(url, params, **kwargs):
        if params["page"] == 1:
            return FakeResponse(PLAYS_PAGE.format(id=1))
        raise requests.Timeout("timeout")

    monkeypatch.setattr(ask_bgg.requests, "get", get)
    with pytest.raises(ask_bgg.BGGApiError):
        ask_bgg.ask_games_from("user")




def test_sync_aborts_when_bgg_returns_no_games(app):
    from bogan.db.models import db

    with pytest.raises(update_db.EmptySourceError):
        update_db.sync_games(db.session, [])
    assert Game.query.count() == 1


def test_sync_deletes_games_missing_on_bgg(app, monkeypatch):
    from bogan.db.models import db

    monkeypatch.setattr(update_db, "ask_boardgame", lambda ids, names=None: [])
    other_play = {"@id": "9999", "item": {"@objectid": "1001"}, "@location": "Wohnzimmer"}
    result = update_db.sync_games(db.session, [other_play])
    assert result == {"games_from_bgg": 1, "deleted": 1}
    assert Game.query.filter_by(game_bgg_id=5001).first() is None


def test_status_file_records_failure_and_keeps_last_success(tmp_path, monkeypatch):
    status_file = tmp_path / "status.json"
    monkeypatch.setattr(update_db, "update_db", lambda **kw: {"games_from_bgg": 3, "deleted": 0})
    assert update_db.run_with_status(str(status_file), from_api=True) is True
    first = json.loads(status_file.read_text(encoding="utf-8"))

    def fail(**kwargs):
        raise ask_bgg.BGGApiError("offline")

    monkeypatch.setattr(update_db, "update_db", fail)
    assert update_db.run_with_status(str(status_file), from_api=True) is False
    status = json.loads(status_file.read_text(encoding="utf-8"))
    assert status["success"] is False and "offline" in status["error"]
    assert status["last_success"] == first["last_success"]
    assert "fehlgeschlagen" in update_status_problem(status)


def test_stale_update_is_reported():
    old = (datetime.now() - timedelta(hours=48)).isoformat(timespec="seconds")
    assert "Cronjob" in update_status_problem({"success": True, "last_success": old})
    assert update_status_problem({"success": True, "last_success": datetime.now().isoformat()}) is None


def test_only_a_new_database_is_stamped_with_the_latest_migration(tmp_path):
    def revision(engine):
        with engine.connect() as connection:
            return MigrationContext.configure(connection).get_current_revision()

    new = create_engine(f"sqlite:///{tmp_path / 'new.db'}")
    update_db.create_tables(new)
    assert revision(new) == ScriptDirectory(cfg.DB_MIGRATE_DIR).get_current_head()

    old = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with old.begin() as connection:
        connection.execute(text("CREATE TABLE player_pos (id INTEGER PRIMARY KEY)"))
    update_db.create_tables(old)
    assert revision(old) is None
