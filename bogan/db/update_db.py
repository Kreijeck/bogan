import json
from datetime import datetime

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect
from sqlalchemy.orm import Session

import bogan.config as cfg
from bogan.config import ENCODING, GAME_USER
from bogan.db.ask_bgg import ask_boardgame, ask_games_from
from bogan.db.models import Base, Boardgame, Game, Location, Player, PlayerPos
from bogan.utils import Logger, get_db_engine, load_update_status, nested_get

logger = Logger().setup_logger(__file__)


def get_boardgames(session: Session, my_games: list[dict]) -> dict[int, Boardgame]:
    """
    Aktualisiert alle Boardgames in der Datenbank anhand der gesammelten IDs aus my_games.
    Gibt ein Dictionary zurück, das die bgg_id (int) auf das entsprechende Boardgame-Objekt mapped.
    
    """
    ids = []
    boardgames_dict = {}

    # IDs sammeln
    for game in my_games:
        bgg_id = nested_get(game, ["item", "@objectid"], int)
        if bgg_id and bgg_id not in ids:
            ids.append(bgg_id)

    # Boardgames vom BGG abfragen (falls IDs vorhanden)
    boardgames = ask_boardgame(ids) if ids else []

    # Update oder Neueintrag
    for boardgame in boardgames:
        boardgame_db = session.query(Boardgame).filter_by(bgg_id=boardgame.bgg_id).first()
        if boardgame_db:
            # Felder vergleichen und ggf. updaten
            if boardgame_db.update(boardgame):
                logger.info(f"[Boardgame] aktualisiert: {boardgame_db.name}, ID: {boardgame_db.bgg_id}")
            else:
                logger.debug(f"[Boardgame] unverändert: {boardgame_db.name}, ID: {boardgame_db.bgg_id}")
        else:
            # Neues Boardgame
            boardgame_db = boardgame
            session.add(boardgame_db)
            logger.info(f"[Boardgame] neu angelegt: {boardgame_db.name}, ID: {boardgame_db.bgg_id}")

        boardgames_dict[boardgame_db.bgg_id] = boardgame_db
    
    # um alle verlinkungen zu erhalten müssen die boardgames separat commitet werden
    session.commit()

    return boardgames_dict


def get_location(session: Session, json_file: dict) -> Location:
    """
    Erstelle oder finde eine Location anhand der JSON-Daten.
    Falls keine Location in den JSON-Daten vorhanden ist, wird "Unbekannt" verwendet.
    
    """
    name = json_file.get("@location")
    
    # Fallback für fehlende oder leere Location
    if not name or name.strip() == "":
        name = "Unbekannt"
        logger.warning(f"Location ist leer oder fehlt, verwende Fallback: {name}")

    location = session.query(Location).filter_by(name=name).first()
    if not location:
        location = Location(name=name)
        session.add(location)
        logger.info(f"[Location] neu erstellt: {name}")
    else:
        logger.debug(f"[Location] unverändert oder bereits vorhanden: {name}")

    return location


def get_or_create_player(session: Session, player_json: dict) -> Player:
    """
    Erstelle oder finde einen Spieler anhand der JSON-Daten.
    
    """
    name = player_json.get("@name")
    bgg_name = player_json.get("@username") or None

    player = session.query(Player).filter_by(name=name).first()
    if not player:
        player = Player(name=name, bgg_name=bgg_name)
        session.add(player)
        logger.info(f"[Player] neu erstellt: {name}")
    else:
        logger.debug(f"[Player] unverändert oder bereits vorhanden: {name}")

    return player


def update_player_positions(session: Session, db_game: Game, players_json: list[dict]):
    """
    Aktualisiert die Spielstände (PlayerPos) zu einem bereits existierenden Game-Objekt.
    Die JSON ist Master:
      - Einträge, die nicht mehr in der JSON sind, werden gelöscht.
      - Einträge, die fehlen, werden angelegt.
      - Vorhandene Einträge werden aktualisiert (nur wenn sich was ändert -> info).
      
    """

    # 1) PlayerPos aus der DB laden, die zu diesem Spiel gehören
    existing_positions = session.query(PlayerPos).filter_by(game=db_game).all()
    # Mapping von player_id -> PlayerPos
    existing_positions_map = {pos.player_id: pos for pos in existing_positions}

    # 2) IDs der Player aus JSON sammeln (damit wissen wir, was neu oder gelöscht ist)
    json_player_ids = []
    for p_json in players_json:
        name = p_json.get("@name")
        player_obj = session.query(Player).filter_by(name=name).first()
        if not player_obj:
            player_obj = get_or_create_player(session, p_json)
        json_player_ids.append(player_obj.id)

    # 3) PlayerPos, die nicht mehr in der JSON sind, löschen
    for player_id, pos_obj in existing_positions_map.items():
        if player_id not in json_player_ids:
            logger.info(
                f"[PlayerPos] gelöscht: Player_ID={player_id} in Game_ID={db_game.id}, "
                f"BGG_ID={db_game.game_bgg_id}"
            )
            session.delete(pos_obj)

    # 4) Anlegen oder Updaten der PlayerPos aus der JSON
    for p_json in players_json:
        # passender Player
        name = p_json.get("@name")
        player_obj = session.query(Player).filter_by(name=name).first()
        if not player_obj:
            player_obj = get_or_create_player(session, p_json)

        points = nested_get(p_json, ["@score"], float) or 0.0
        win = (p_json.get("@win") == "1")
        role = p_json.get("@color") or None

        current_pp = PlayerPos(
            points=points,
            win=win,
            role=role,
            game_id=db_game.id,
            player_id=player_obj.id,
        )

        # Falls PlayerPos existiert, updaten
        existing_pp = existing_positions_map.get(player_obj.id)
        if existing_pp:
            if existing_pp.update(current_pp):
                logger.info(
                    f"[PlayerPos] aktualisiert: Player={player_obj.name}, "
                    f"Boardgame={db_game.boardgame.name}, Game_ID={db_game.game_bgg_id} "
                    f"(points={points}, win={win}, role={role})"
                )
            else:
                logger.debug(
                    f"[PlayerPos] unverändert: Player={player_obj.name}, "
                    f"Boardgame={db_game.boardgame.name}, Game_ID={db_game.game_bgg_id}"
                )
        else:
            # Neu erstellen
            pp = current_pp
            session.add(pp)
            logger.info(
                f"[PlayerPos] neu erstellt: Player={player_obj.name}, "
                f"Boardgame={db_game.boardgame.name}, Game_ID={db_game.game_bgg_id}, "
                f"(points={points}, win={win}, role={role})"
            )


def update_or_create_game(session: Session, my_game: dict, boardgame_obj: Boardgame, location_obj: Location) -> Game:
    """
    Erstellt oder aktualisiert ein Game anhand eines JSON-Eintrags.
    Loggt nur INFO, wenn sich wirklich Daten geändert haben.
    """
    game_bgg_id = nested_get(my_game, ["@id"], int)
    datum_str = my_game.get("@date")
    datum = datetime.strptime(datum_str, "%Y-%m-%d").date() if datum_str else None
    playtime = nested_get(my_game, ["@length"], int)

    # Sicherstellen, dass location_obj eine gültige ID hat
    if location_obj is None:
        logger.error(f"Location-Objekt ist None für game_bgg_id={game_bgg_id}")
        raise ValueError("Location-Objekt darf nicht None sein")
        
    # Falls location_obj noch keine ID hat, flushen wir die Session
    if location_obj.id is None:
        session.flush()
        logger.debug(f"Location-Objekt geflusht, ID: {location_obj.id}")

    current_game = Game(
        game_bgg_id=game_bgg_id,
        datum=datum,
        playtime=playtime,
        boardgame_id=boardgame_obj.id,
        location_id=location_obj.id,
    )

    db_game = session.query(Game).filter_by(game_bgg_id=game_bgg_id).first()
    if not db_game:
        # Neues Game anlegen
        db_game = current_game
        session.add(db_game)
        # Spiel in Datenbank für Logs 'flushen'
        session.flush()
        logger.info(
            f"[Game] neu erstellt: game_bgg_id={db_game.game_bgg_id}, "
            f"datum={db_game.datum}, boardgame={db_game.boardgame.name if db_game.boardgame else 'None'}, "
            f"location={db_game.location.name if db_game.location else 'None'}"
        )
    else:
        # Updates vergleichen
        changed = db_game.update(current_game)
        if changed:
            logger.info(
                f"[Game] aktualisiert: game_bgg_id={game_bgg_id}, "
                f"datum={db_game.datum}, boardgame={db_game.boardgame.name if db_game.boardgame else 'None'}, "
                f"location={db_game.location.name if db_game.location else 'None'}"
            )
        else:
            logger.debug(
                f"[Game] unverändert: game_bgg_id={game_bgg_id}, "
                f"datum={db_game.datum}, boardgame={db_game.boardgame.name if db_game.boardgame else 'None'}, "
                f"location={db_game.location.name if db_game.location else 'None'}"
            )

    # Kein commit hier
    return db_game


def create_tables(engine):
    """Legt fehlende Tabellen an (Erstinstallation), bestehende Tabellen bleiben unverändert.

    Eine neue Datenbank hat schon das aktuelle Schema und wird deshalb auf die neueste Migration gestempelt,
    sonst würde `flask db upgrade` vorhandene Spalten erneut anlegen.
    """
    is_new = not set(inspect(engine).get_table_names()) & set(Base.metadata.tables)
    Base.metadata.create_all(engine)
    if is_new:
        with engine.begin() as connection:
            MigrationContext.configure(connection).stamp(ScriptDirectory(cfg.DB_MIGRATE_DIR), "head")
        logger.info("[DB] neue Datenbank angelegt und auf die neueste Migration gestempelt")


def update_db(from_api: bool, save_file=False) -> dict:
    """
    Aktualisiert die Datenbank mithilfe der JSON-Spieleliste.
    1. Boardgames updaten/erstellen.
    2. Spiele (Games) entfernen, die nicht mehr in der JSON existieren.
    3. Spiele anlegen/updaten (Game + PlayerPos + Location).
    4. Einmal am Ende committen.
    """

    save_path = cfg.EXAMPLE_PLAYS_JSON

    # 1) Daten holen
    if from_api:
        logger.info("Empfange Spiele von der BGG-API...")
        my_games = ask_games_from(GAME_USER)
        if save_file:
            with open(save_path, "w", encoding=ENCODING) as file:
                json.dump(my_games, file, indent=4, ensure_ascii=False)
    else:
        with open(save_path, "r", encoding=ENCODING) as file:
            logger.info("Empfange Spiele aus lokaler JSON-Datei...")
            my_games = json.load(file)

    logger.info(f"Verarbeite {len(my_games)} Spiele aus der JSON-Datei")

    engine = get_db_engine()
    logger.info(f"Datenbank URL {engine.url} wird verwendet")
    create_tables(engine)

    with Session(engine) as session:
        return sync_games(session, my_games)


class EmptySourceError(RuntimeError):
    """BGG lieferte keine einzige Partie, obwohl die Datenbank Partien enthält."""


def sync_games(session: Session, my_games: list[dict]) -> dict:
    """Gleicht die Datenbank mit der JSON-Spieleliste ab und committet am Ende einmal.

    Returns:
        dict: Kennzahlen des Abgleichs (Partien gesamt, gelöscht)
    """
    json_game_ids = set()
    for my_game in my_games:
        g_id = nested_get(my_game, ["@id"], int)
        if g_id:
            json_game_ids.add(g_id)

    # Schutz vor Totalverlust (falscher Username, API-Änderung): vor dem ersten Schreibzugriff prüfen,
    # da get_boardgames bereits committet. Einzelne gelöschte Partien werden normal übernommen.
    if not json_game_ids and session.query(Game.id).first() is not None:
        raise EmptySourceError("BGG lieferte 0 Partien, die Datenbank enthält aber Partien. Abbruch ohne Änderungen.")
    deleted = 0

    # 2) Boardgames aktualisieren/erstellen
    boardgames_dict = get_boardgames(session, my_games)

    # 3) Alte Games löschen (die nicht mehr in der JSON sind)
    all_db_games = session.query(Game).all()
    for db_game in all_db_games:
        if db_game.game_bgg_id not in json_game_ids:
            logger.info(
                f"[Game] wird gelöscht, da nicht mehr in der JSON: "
                f"game_bgg_id={db_game.game_bgg_id}, datum={db_game.datum}, "
                f"boardgame={db_game.boardgame.name if db_game.boardgame else 'None'}"
            )
            session.delete(db_game)
            deleted += 1

    # 4) Alle Spiele aus der JSON -> anlegen oder updaten
    # Zuerst alle Locations sammeln und committen
    locations_to_commit = set()
    for my_game in my_games:
        location_obj = get_location(session, my_game)
        locations_to_commit.add(location_obj)
    
    # Locations committen, damit sie gültige IDs haben
    session.flush()
    logger.debug(f"Locations geflusht: {len(locations_to_commit)} Locations")
    
    # Dann die Games verarbeiten
    for i, my_game in enumerate(my_games):
        logger.debug(f"Verarbeite Spiel {i+1}/{len(my_games)}: {my_game.get('@id', 'No ID')}")
        
        # Boardgame-Objekt holen
        bgg_id = nested_get(my_game, ["item", "@objectid"], int)
        boardgame_obj = boardgames_dict.get(bgg_id)
        
        if not boardgame_obj:
            logger.warning(f"Kein Boardgame gefunden für bgg_id={bgg_id} in Spiel {my_game.get('@id', 'No ID')}")
            continue

        # Location aus JSON holen (bereits committet)
        location_obj = get_location(session, my_game)
        
        logger.debug(f"Location für Spiel {my_game.get('@id', 'No ID')}: {location_obj.name if location_obj else 'None'}")

        # Game anlegen / updaten
        try:
            db_game = update_or_create_game(session, my_game, boardgame_obj, location_obj)
        except Exception as e:
            logger.error(f"Fehler beim Erstellen/Updaten von Spiel {my_game.get('@id', 'No ID')}: {e}")
            logger.debug(f"Spiel-Daten: {my_game}")
            raise

        # PlayerPos aktualisieren
        players_json = nested_get(my_game, ["players", "player"]) or []
        if isinstance(players_json, dict):
            players_json = [players_json]

        update_player_positions(session, db_game, players_json)

    # 5) Alles committen
    session.commit()
    logger.info("[DB-Update] abgeschlossen.")
    return {"games_from_bgg": len(json_game_ids), "deleted": deleted}


def run_with_status(status_file: str, **update_kwargs) -> bool:
    """Führt update_db aus und schreibt das Ergebnis in `status_file` (wird im Admin-Dashboard angezeigt).

    Returns:
        bool: True bei Erfolg. Fehler werden geloggt und gespeichert, nicht weitergeworfen.
    """
    started = datetime.now()
    status = {"started": started.isoformat(timespec="seconds")}
    try:
        status.update(update_db(**update_kwargs))
        status["success"] = True
    except Exception as e:
        logger.exception("[DB-Update] fehlgeschlagen")
        status.update(success=False, error=f"{type(e).__name__}: {e}")
    status["finished"] = datetime.now().isoformat(timespec="seconds")
    status["duration_s"] = round((datetime.now() - started).total_seconds(), 1)

    previous = load_update_status(status_file)
    # Zeitpunkt des letzten erfolgreichen Laufs merken, auch wenn der aktuelle fehlschlägt
    status["last_success"] = status["finished"] if status["success"] else previous.get("last_success")
    from pathlib import Path

    Path(status_file).parent.mkdir(parents=True, exist_ok=True)
    with open(status_file, "w", encoding=ENCODING) as file:
        json.dump(status, file, indent=2, ensure_ascii=False)
    return status["success"]


if __name__ == "__main__":
    import sys

    ok = run_with_status(cfg.UPDATE_STATUS_JSON, from_api=True, save_file=False)
    # Exit-Code != 0, damit cron/systemd den Fehler ebenfalls erkennen
    sys.exit(0 if ok else 1)
