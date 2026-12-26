import calendar
from datetime import date, datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

import bogan.config as cfg
from bogan.db.models import Boardgame, Game, Location, Player, User, db
from bogan.main.lib.boardgame_ranking import (
    calculate_player_ranking_with_modes,
    calculate_player_statistics,
    calculate_win_statistics,
    get_boardgame_stats,
    get_player_count_stats,
)
from bogan.main.lib.elo import (
    K_FACTOR,
    MIN_BOARDGAME_PLAYS,
    MIN_GAMES,
    START_RATING,
    compute_elo,
    elo_per_boardgame,
    load_rated_games,
)
from bogan.main.lib.event_analysis import get_event, prepare_all_rankings
from bogan.main.lib.fetch_db import (
    get_all_boardgames,
    get_boardgame_by,
    get_games_by,
)
from bogan.main.lib.game_detail import get_game_detail_data
from bogan.main.lib.player_stats import get_all_players, get_player_stats
from bogan.main.lib.role_stats import calculate_role_statistics, missing_role_players
from bogan.main.lib.year_review import (
    GERMAN_MONTHS,
    available_years,
    default_review_year,
    get_year_review,
    search_date_text,
)
from bogan.utils import Logger, load_yaml

logger = Logger().setup_logger(__file__)

main = Blueprint("main", __name__, template_folder="templates")
main.add_app_template_filter(search_date_text, "datum_suche")


@main.route("/")
def index():
    # Hole die letzten 10 Spiele für die Statistik-Sektion
    session = db.session
    latest_games = (
        session.query(Game)
        .join(Boardgame)
        .join(Location)
        .order_by(Game.datum.desc())
        .limit(10)
        .all()
    )
    
    # Konvertiere zu Dictionary für Template
    games_data = []
    for game in latest_games:
        # Hole die sortierten Spieler
        sorted_players = game.get_sorted_players()
        winner = sorted_players[0] if sorted_players else None
        lost = bool(winner) and not winner['win']
        winner_name = winner['name'] if winner else 'Unbekannt'
        if lost:
            winner_name = 'Verloren' if winner['koop'] else 'Kein Sieger'
        
        games_data.append({
            'datum': game.datum,
            'datum_fmt': game.datum.strftime('%d.%m.%Y') if game.datum else '',
            'boardgame_name': game.boardgame.name,
            'boardgame_id': game.boardgame.bgg_id,
            'img_small': game.boardgame.img_small,
            'location': game.location.name,
            'player_count': len(game.player_pos),
            'winner': winner_name,
            'lost': lost,
            'playtime': game.playtime
        })

    # Lade Events aus der YAML-Datei
    events = load_yaml(cfg.EVENT_YAML)
    events_data = []
    for event_name, event_info in events.items():
        # Parse Datumsangaben
        try:
            start_date = datetime.strptime(event_info['datum_start'], '%d.%m.%Y')
            end_date = datetime.strptime(event_info['datum_ende'], '%d.%m.%Y')
            
            events_data.append({
                'name': event_name,
                'location': event_info['location'],
                'start_date': start_date,
                'end_date': end_date,
                'start_date_fmt': start_date.strftime('%d.%m.%Y'),
                'end_date_fmt': end_date.strftime('%d.%m.%Y'),
                'is_future': start_date > datetime.now(),
                'is_current': start_date <= datetime.now() <= end_date
            })
        except (ValueError, KeyError):
            # Überspringe Events mit ungültigen Daten
            continue
    
    # Sortiere Events nach Startdatum (neueste zuerst)
    events_data.sort(key=lambda x: x['start_date'], reverse=True)
    
    # Erstelle zusätzlich eine nach Namen sortierte Liste für die Navigation
    events_nav = sorted(events_data, key=lambda x: x['name'])

    # Jahresrückblick: Jahr per ?jahr=YYYY wählbar, sonst laufendes Jahr (im Januar das Vorjahr)
    review_years = available_years(session)
    review_year = request.args.get("jahr", type=int)
    if review_year not in review_years:
        review_year = default_review_year(date.today(), review_years)
    year_review = get_year_review(session, review_year) if review_year else None

    return render_template(
        "index.html",
        latest_games=games_data,
        events=events_nav,
        year_review=year_review,
        review_years=review_years,
    )


@main.route("/profile")
@login_required
def profile():
    session = db.session
    # Lade alle verfügbaren Spieler für die Auswahl
    all_players = session.query(Player).all()
    # Filtere Spieler, die bereits mit einem User verknüpft sind
    available_players = [p for p in all_players if p.user is None]
    
    return render_template("profile.html", 
                         name=current_user.name, 
                         current_player=current_user.player,
                         available_players=available_players)


@main.route("/profile/link_player", methods=["POST"])
@login_required
def link_player():
    player_id = request.form.get("player_id")
    
    if not player_id:
        flash("Bitte wähle einen Spieler aus.", "error")
        return redirect(url_for("main.profile"))
    
    session = db.session
    try:
        player = session.query(Player).filter(Player.id == int(player_id)).first()
        
        if not player:
            flash("Spieler nicht gefunden.", "error")
            return redirect(url_for("main.profile"))
        
        # Überprüfe, ob der Spieler bereits verknüpft ist
        if player.user is not None:
            flash(f"Der Spieler '{player.name}' ist bereits mit einem anderen Account verknüpft.", "error")
            return redirect(url_for("main.profile"))
        
        # Überprüfe, ob der aktuelle User bereits einen Spieler hat
        current_user_db = session.query(User).filter(User.id == current_user.id).first()
        if current_user_db.player_id is not None:
            flash("Du bist bereits mit einem Spieler verknüpft. Entferne diese Verknüpfung zuerst.", "error")
            return redirect(url_for("main.profile"))
        
        # Verknüpfe User mit Spieler
        current_user_db.player_id = player.id
        session.commit()
        
        flash(f"Du bist jetzt mit dem Spieler '{player.name}' verknüpft!", "success")
        
    except Exception:
        logger.exception("Fehler beim Verknüpfen des Spielers")
        session.rollback()
        flash("Ein Fehler ist aufgetreten. Bitte versuche es erneut.", "error")

    return redirect(url_for("main.profile"))


@main.route("/profile/unlink_player", methods=["POST"])
@login_required
def unlink_player():
    session = db.session
    try:
        current_user_db = session.query(User).filter(User.id == current_user.id).first()
        
        if current_user_db.player_id is None:
            flash("Du bist nicht mit einem Spieler verknüpft.", "error")
            return redirect(url_for("main.profile"))
        
        player_name = current_user_db.player.name
        current_user_db.player_id = None
        session.commit()
        
        flash(f"Die Verknüpfung mit dem Spieler '{player_name}' wurde entfernt.", "success")
        
    except Exception:
        logger.exception("Fehler beim Entfernen der Spielerverknüpfung")
        session.rollback()
        flash("Ein Fehler ist aufgetreten. Bitte versuche es erneut.", "error")

    return redirect(url_for("main.profile"))


@main.route("/event/<path:event>", methods=["GET"])
def show_event(event: str):
    event_dict = get_event(event)
    if event_dict is None:
        abort(404)

    # Alle Rankings und Daten auf einmal berechnen
    event_data = prepare_all_rankings(event_dict)
    
    return render_template(
        "event.html",
        games=event_data["games"],
        max_positions=event_data["max_positions"],
        ranking_default=event_data["ranking_default"],
        ranking_playtime=event_data["ranking_playtime"],
        ranking_complexity=event_data["ranking_complexity"],
    )

@main.route("/boardgame/<path:boardgame_id>", methods=["GET"])
def show_boardgame(boardgame_id: str):
    session = db.session
    boardgame = get_boardgame_by(boardgame_id, session)
    games = get_games_by(boardgame_id, session)
    
    # Berechne alle Ranking-Modi für dieses Brettspiel
    ranking_data = calculate_player_ranking_with_modes(games, boardgame)
    
    # Berechne allgemeine Spielstatistiken
    game_stats = get_boardgame_stats(games)
    
    # Berechne Statistiken nach Spieleranzahl
    player_count_stats = get_player_count_stats(games)
    
    # Berechne Siege-Statistiken
    win_stats = calculate_win_statistics(games)
    
    # Berechne detaillierte Spieler-Statistiken
    player_stats = calculate_player_statistics(games)

    # Elo nur aus den Partien dieses Spiels (Koop-Spiele werden nicht gewertet)
    game_elo = compute_elo(games)

    # None = Spiel ohne Rollenstatistik, leere Liste = noch keine Rollen erfasst
    role_stats = None
    # game.id -> Spieler ohne Rolle (nur unvollständige Partien)
    missing_roles = {}
    if boardgame.bgg_id in cfg.ROLE_BOARDGAME_IDS:
        role_stats = calculate_role_statistics(games)
        missing_roles = {game.id: names for game in games if (names := missing_role_players(game))}
    
    return render_template("boardgame_detail.html", 
                         boardgame=boardgame, 
                         games=games, 
                         ranking_default=ranking_data["ranking_default"],
                         ranking_playtime=ranking_data["ranking_playtime"],
                         ranking_complexity=ranking_data["ranking_complexity"],
                         game_stats=game_stats,
                         player_count_stats=player_count_stats,
                         win_stats=win_stats,
                         player_stats=player_stats,
                         game_elo=game_elo,
                         role_stats=role_stats,
                         missing_roles=missing_roles)

@main.route("/games", methods=["GET"])
def show_all_games():
    """Zeigt eine Übersicht aller gespielten Partien, optional gefiltert auf einen Monat (?jahr=YYYY&monat=M)."""
    session = db.session
    # Hole alle Spiele mit den nötigen Joins
    query = (
        session.query(Game)
        .join(Boardgame)
        .join(Location)
        .order_by(Game.datum.desc())  # Neueste zuerst
    )

    month_filter = None
    year, month = request.args.get("jahr", type=int), request.args.get("monat", type=int)
    if year and month and 1 <= month <= 12 and 1 <= year <= 9999:
        last_day = calendar.monthrange(year, month)[1]
        query = query.filter(Game.datum >= date(year, month, 1), Game.datum <= date(year, month, last_day))
        month_filter = f"{GERMAN_MONTHS[month - 1]} {year}"
    games = query.all()
    
    # Konvertiere zu Dictionary für Template
    games_data = []
    for game in games:
        # Hole die sortierten Spieler
        sorted_players = game.get_sorted_players()
        
        games_data.append({
            'id': game.id,
            'datum': game.datum,
            'datum_fmt': game.datum.strftime('%d.%m.%Y') if game.datum else 'Unbekannt',
            'boardgame_name': game.boardgame.name,
            'boardgame_bgg_id': game.boardgame.bgg_id,  # Verwende bgg_id für die Route
            'players': sorted_players,  # Bereits sortiert nach Position
            'missing_roles': missing_role_players(game),
            'playtime': game.playtime,
            'playtime_fmt': f"{game.playtime} min" if game.playtime else "Unbekannt",
            'location': game.location.name
        })

    return render_template("games_overview.html", games=games_data, month_filter=month_filter)


@main.route("/elo", methods=["GET"])
def show_elo():
    """Elo-Rangliste über alle gewerteten Partien plus Top-Spieler je häufig gespieltem Brettspiel."""
    games = load_rated_games(db.session)
    ratings = compute_elo(games)
    return render_template(
        "elo.html",
        ratings=[r for r in ratings if not r.provisional],
        provisional=[r for r in ratings if r.provisional],
        boardgames=elo_per_boardgame(games),
        min_boardgame_plays=MIN_BOARDGAME_PLAYS,
        start_rating=START_RATING,
        k_factor=K_FACTOR,
        min_games=MIN_GAMES,
    )


@main.route("/boardgames", methods=["GET"])    
def show_all_boardgames():
    session = db.session
    boardgames = get_all_boardgames(session)

    return render_template("boardgames_overview.html", boardgames=boardgames)


@main.route("/players", methods=["GET"])
def show_all_players():
    session = db.session
    players = get_all_players(session)
    
    # Lade Statistiken für jeden Spieler
    players_stats = []
    for player_name in players:
        player_data = get_player_stats(player_name, session)
        players_stats.append({
            'name': player_name,
            'total_games': player_data['total_games'],
            'wins': player_data['wins'],
            'win_rate': round(player_data['win_rate'], 1) if player_data['win_rate'] else 0,
            'avg_position': round(player_data['avg_position'], 1) if player_data['avg_position'] else 0,
            'avg_player_count': round(player_data['avg_player_count'], 1) if player_data['avg_player_count'] else 0,
            'different_games': len(player_data.get('boardgame_stats', {}))
        })
    
    return render_template("players_overview.html", players_stats=players_stats)


@main.route("/player/<path:player_name>", methods=["GET"])
def show_player(player_name: str):
    session = db.session
    player_data = get_player_stats(player_name, session)
    return render_template("player_detail.html", 
                         player_name=player_name, 
                         player_data=player_data)


@main.route("/game/<int:game_id>", methods=["GET"])
def show_game(game_id: int):
    """
    Zeigt Details einer einzelnen gespielten Partie.
    
    Args:
        game_id: Die eindeutige ID der Partie in der Datenbank
    """
    session = db.session
    try:
        game_data = get_game_detail_data(game_id, session)
        return render_template("game_detail.html", game=game_data)
    except ValueError as e:
        # Wenn Spiel nicht gefunden wird, zur Übersicht weiterleiten
        return render_template("error.html", 
                             error_message=str(e), 
                             error_code=404), 404


@main.route("/game", methods=["GET"])
def show_game_legacy():
    """Legacy route - leitet zur Spieleübersicht weiter"""
    return redirect(url_for("main.show_all_games"))




