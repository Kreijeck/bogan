import re

import pytest
import yaml

from bogan.db.models import User


def csrf_token(client, url):
    return re.search(r'name="csrf_token" value="([^"]+)"', client.get(url).get_data(as_text=True)).group(1)


@pytest.mark.parametrize("url", ["/", "/games", "/boardgames", "/players", "/player/Anna", "/boardgame/1001", "/game/1"])
def test_public_pages_render(client, url):
    assert client.get(url).status_code == 200


@pytest.mark.parametrize("url", ["/games", "/player/Anna", "/boardgame/1001"])
def test_game_search_finds_german_month(client, url):
    searchable = re.findall(r'data-searchable="([^"]*)"', client.get(url).get_data(as_text=True))
    assert any("01.03.2026 märz 2026" in text for text in searchable)


def test_event_page_renders_ranking(client):
    html = client.get("/event/Testevent 2026").get_data(as_text=True)
    assert "Anna" in html and "Carl" in html


@pytest.mark.parametrize("url", ["/event/gibt-es-nicht", "/game/999"])
def test_unknown_entries_return_404(client, url):
    assert client.get(url).status_code == 404


def test_new_event_is_available_without_restart(client, events_file):
    events = yaml.safe_load(events_file.read_text(encoding="utf-8"))
    events["Neues Event"] = {"location": "Wohnzimmer", "datum_start": "01.01.2026", "datum_ende": "02.01.2026"}
    events_file.write_text(yaml.safe_dump(events, allow_unicode=True), encoding="utf-8")
    assert client.get("/event/Neues Event").status_code == 200


def test_post_without_csrf_token_is_rejected(client):
    assert client.post("/auth/login", data={"name": "admin", "password": "admin-pw"}).status_code == 400


def test_signup_requires_correct_secret(client):
    data = {"name": "neu", "password": "pw123456", "signup_secret": "falsch"}
    client.post("/auth/signup", data={**data, "csrf_token": csrf_token(client, "/auth/signup")})
    assert User.query.filter_by(name="neu").first() is None

    data["signup_secret"] = "test-signup"
    client.post("/auth/signup", data={**data, "csrf_token": csrf_token(client, "/auth/signup")})
    assert User.query.filter_by(name="neu").first() is not None


def test_admin_requires_login(client):
    response = client.get("/admin/")
    assert response.status_code == 302 and "/auth/login" in response.location


@pytest.mark.parametrize("url", ["/admin/", "/admin/events", "/admin/users", "/admin/database"])
def test_admin_pages_render(admin_client, url):
    assert admin_client.get(url).status_code == 200


def test_failed_update_is_shown_to_admins_only(client, admin_client):
    import json

    import bogan.config as cfg

    with open(cfg.UPDATE_STATUS_JSON, "w", encoding="utf-8") as f:
        json.dump({"success": False, "error": "BGGApiError: offline", "finished": "2026-12-22T04:00:00"}, f)
    assert "BGGApiError: offline" in admin_client.get("/").get_data(as_text=True)
    assert "BGGApiError: offline" in admin_client.get("/admin/").get_data(as_text=True)
    admin_client.get("/auth/logout")
    assert "DB-Update" not in client.get("/").get_data(as_text=True)


def test_admin_can_add_event(admin_client, events_file):
    admin_client.post(
        "/admin/events/add",
        data={
            "csrf_token": csrf_token(admin_client, "/admin/events"),
            "name": "Admin Event",
            "location": "Wohnzimmer",
            "start_date": "2026-05-01",
            "end_date": "2026-05-03",
        },
    )
    events = yaml.safe_load(events_file.read_text(encoding="utf-8"))
    assert events["Admin Event"]["datum_start"] == "01.05.2026"
