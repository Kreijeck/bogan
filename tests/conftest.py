from datetime import date

import pytest
import yaml
from werkzeug.security import generate_password_hash

import bogan.config as cfg
from bogan import create_app
from bogan.db.models import Boardgame, Game, Location, Player, PlayerPos, User, db

EVENT_NAME = "Testevent 2026"


@pytest.fixture
def events_file(tmp_path, monkeypatch):
    path = tmp_path / "events.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                EVENT_NAME: {
                    "location": "Wohnzimmer",
                    "datum_start": "01.01.2026",
                    "datum_ende": "31.12.2026",
                    "ignored_player": None,
                    "included_players": None,
                }
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(cfg, "EVENT_YAML", str(path))
    return path


@pytest.fixture
def app(tmp_path, monkeypatch, events_file):
    monkeypatch.setattr(cfg, "FLASK_SECRET_KEY", "test-secret-key")
    monkeypatch.setattr(cfg, "SIGNUP_SECRET", "test-signup")
    monkeypatch.setattr(cfg, "UPDATE_STATUS_JSON", str(tmp_path / "update_status.json"))
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}"})

    with app.app_context():
        db.create_all()
        _seed()
        yield app
        db.session.remove()
        db.drop_all()


def _seed():
    location = Location(name="Wohnzimmer")
    boardgame = Boardgame(
        bgg_id=1001, name_primary="Testspiel", name="Testspiel", img="", img_small="",
        yearpublished=2020, minplayers=1, maxplayers=4, playtime=60, rating=7.5, weight=2.5, koop=False,
    )
    anna, ben, carl = Player(name="Anna"), Player(name="Ben"), Player(name="Carl")
    game = Game(game_bgg_id=5001, datum=date(2026, 3, 1), playtime=60, boardgame=boardgame, location=location)
    game.player_pos = [
        PlayerPos(player=anna, win=True, points=10),
        PlayerPos(player=ben, win=False, points=10),
        PlayerPos(player=carl, win=False, points=5),
    ]
    admin = User(name="admin", password=generate_password_hash("admin-pw"), role="admin")
    db.session.add_all([game, admin])
    db.session.commit()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def admin_client(client):
    admin = db.session.query(User).filter_by(name="admin").one()
    with client.session_transaction() as session:
        session["_user_id"] = str(admin.id)
        session["_fresh"] = True
    return client
