from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required

from bogan.db.ask_bgg import BGGApiError, ask_boardgame, search_boardgame
from bogan.db.models import Boardgame, db
from bogan.utils import Logger

# Add Logging
logger = Logger().setup_logger(__file__)

vote = Blueprint("vote", __name__, url_prefix="vote", template_folder="templates")


@vote.route("/")
def index():
    boardgames = Boardgame.query.order_by("name").all()
    return render_template("vote_index.html", boardgames=boardgames)


@vote.route("/add_game", methods=["POST", "GET"])
@login_required
def add_game():
    boardgames = Boardgame.query.order_by("name").all()

    # POST Request
    if request.method == "POST":
        # Search a Boardgame
        button_pressed = request.form.get("button_pressed")
        logger.info(f"Button {button_pressed} wurde gedrückt")

        # Suche Brettspiel
        if button_pressed == "search_bg":
            search = request.form.get("search_input")
            try:
                found_games = search_boardgame(search=search)
            except BGGApiError:
                logger.exception("BGG-Suche fehlgeschlagen")
                flash("BoardGameGeek ist gerade nicht erreichbar. Bitte versuche es später erneut.", "error")
                return redirect(url_for("tools.vote.add_game"))

            return render_template(
                "vote_add_game.html", found_games=found_games, boardgames=boardgames
            )

        # Füge Brettspiel hinzu
        elif button_pressed == "add_bg":
            game_id = (request.form.get("game_id") or "").strip()
            if not game_id.isdigit():
                flash("Bitte wähle zuerst ein Spiel aus der Suche aus.", "error")
                return redirect(url_for("tools.vote.add_game"))

            if Boardgame.query.filter_by(bgg_id=int(game_id)).first():
                logger.warning(f"Spiel mit BGG-ID {game_id} existiert bereits in der Datenbank")
                flash("Dieses Spiel ist bereits vorhanden.", "info")
                return redirect(url_for("tools.vote.add_game"))

            # Spieldaten zustandslos neu von BGG laden, statt Suchergebnisse global zwischenzuspeichern
            try:
                results = ask_boardgame(game_id)
            except BGGApiError:
                logger.exception(f"BGG-Abfrage für Spiel {game_id} fehlgeschlagen")
                results = []
            if not results:
                flash("Das Spiel konnte nicht von BGG geladen werden. Bitte versuche es erneut.", "error")
                return redirect(url_for("tools.vote.add_game"))

            new_game = results[0]
            db.session.add(new_game)
            db.session.commit()

            logger.info(f"Add Game {new_game}")
            flash(f"'{new_game.name}' wurde hinzugefügt.", "success")
            return redirect(url_for("tools.vote.add_game"))

    # bei "GET" oder ungültigen Angaben reloade Page
    return render_template("vote_add_game.html", boardgames=boardgames)


@vote.route("/add_vote_list", methods=["GET", "POST"])
@login_required
def add_vote_list():
    num_of_games = request.values.get("num_of_games", default=3, type=int)
    num_of_games = min(max(num_of_games, 1), 20)
    name = request.values.get("name", "")
    games = [
        "Wasserkraft",
        "Heat",
        "Gaia",
        "Wasserwerk",
    ]

    return render_template(
        "vote_add_vote.html", name=name, num_of_games=num_of_games, games=games
    )
