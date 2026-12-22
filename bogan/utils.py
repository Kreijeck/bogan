import json
import logging
import os
import shutil
from datetime import datetime, timedelta
from enum import Enum
from functools import lru_cache
from typing import Any

import yaml
from sqlalchemy import create_engine

from bogan.config import logger_cfg


def nested_get(nested_input: dict | list, keys: list, cast_type: type | None = None) -> Any:
    """Utility function to get a value from a nested dictionary with a default value and optional type casting.

    Args:
        nested_dict (dict): nested dictionary/list
        parameters (list): list of keys
        typ (type): convert to specific type

    Returns:
        any: return value of specific type
    """
    for key in keys:
        if isinstance(nested_input, list):
            try:
                nested_input = nested_input[key]
            except IndexError:
                return None

        elif isinstance(nested_input, dict):
            nested_input = nested_input.get(key, None)

        # Verlasse Schleife auf jeden Fall, sobald nested_input == None ist
        if nested_input is None:
            break

    # convert to correct type None type if cast type is known
    if not nested_input:  # is None:
        if cast_type == "dict":
            return {}
        elif cast_type == "list":
            return []
        elif cast_type == "str":
            return ""
        elif cast_type == "int":
            return -1
        else:
            return None

    # Bei positiv Ergebnis konvertiere input, wenn bekannt. Ansonsten das normale value
    return cast_type(nested_input) if cast_type else nested_input


@lru_cache(maxsize=1)
def get_db_engine():
    """Engine für Skripte außerhalb von Flask (z.B. update_db, create_admin); einmal pro Prozess erstellt."""
    import bogan.config as cfg

    # wenn lokale datenbank verwendet wird, erstelle Ordnerstruktur
    if cfg.DB2USE.startswith("sqlite:///"):
        path = os.path.dirname(cfg.DB2USE.replace("sqlite:///", ""))
        make_dir(path)

    return create_engine(cfg.DB2USE)


def load_yaml(yaml_file: str) -> Any:
    with open(yaml_file, "r", encoding="utf-8") as stream:
        return yaml.safe_load(stream)


def save_yaml(yaml_file: str, data: Any) -> None:
    """YAML-Datei speichern"""
    with open(yaml_file, "w", encoding="utf-8") as stream:
        yaml.safe_dump(data, stream, default_flow_style=False, allow_unicode=True, sort_keys=False)


def ensure_event_file(event_yaml: str, default_yaml: str) -> None:
    """Legt die bearbeitbare Event-Datei beim ersten Start als Kopie der Repo-Datei an.
    Danach wird sie nicht mehr überschrieben, damit Änderungen aus dem Admin-Bereich erhalten bleiben."""
    if not os.path.exists(event_yaml):
        os.makedirs(os.path.dirname(event_yaml), exist_ok=True)
        shutil.copyfile(default_yaml, event_yaml)


def load_update_status(status_file: str) -> dict:
    """Status des letzten DB-Updates (geschrieben von update_db.run_with_status); leer, falls noch kein Lauf."""
    try:
        with open(status_file, "r", encoding="utf-8") as stream:
            return json.load(stream)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def update_status_problem(status: dict, max_age_hours: int = 30) -> str | None:
    """Liefert eine Warnung, wenn der letzte Lauf fehlschlug oder seit `max_age_hours` kein Lauf erfolgreich war
    (erkennt auch einen nicht mehr laufenden Cronjob)."""
    if not status:
        return "Es wurde noch kein DB-Update protokolliert."
    if not status.get("success"):
        return f"Das letzte DB-Update ist fehlgeschlagen: {status.get('error', 'unbekannter Fehler')}"
    last_success = status.get("last_success")
    if not last_success or datetime.now() - datetime.fromisoformat(last_success) > timedelta(hours=max_age_hours):
        return f"Seit über {max_age_hours} Stunden kein erfolgreiches DB-Update (läuft der Cronjob?)."
    return None


class DateFormat(Enum):
    DEFAULT = "%Y-%m-%d"
    YAML = "%d.%m.%Y"
    BGG = "%Y-%m-%d"  # noqa: PIE796 - intended alias of DEFAULT


def get_date(date_str, from_source: DateFormat = DateFormat.DEFAULT):
    return datetime.strptime(date_str, str(from_source.value)).date()

# DIR functions
def make_dir(dirname):
    if not os.path.exists(dirname):
        os.mkdir(dirname)



### INIT LOGGER ###
class Logger:
    _instance = None # single Instance

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        make_dir(logger_cfg.dir)

    def get_loglevel(self, level: str) -> int:
        """Konvertiere Loglevel-String zu `logging`-Loglevel."""
        levels = {
            "debug": logging.DEBUG,
            "info": logging.INFO,
            "warning": logging.WARNING,
            "error": logging.ERROR,
            "critical": logging.CRITICAL,
        }
        try:
            return levels[level.lower()]
        except KeyError:
            raise ValueError(f"{level} ist kein gültiges Loglevel")

    def get_logfile_name(self) -> str:
            """Erstelle den Namen für die Logdatei basierend auf dem Präfix und dem Zeitformat."""
            now = datetime.now().strftime(logger_cfg.filename_datefmt)
            return f"{logger_cfg.filename_prefix}_{now}.log"

    def setup_logger(self, code_file: str) -> logging.Logger:
        """Setup eines zentralen Loggers für eine Datei."""
        logger = logging.getLogger(code_file)
        logger.setLevel(logging.DEBUG)

        # Formatter für Logs
        format = logging.Formatter(logger_cfg.format, datefmt=logger_cfg.datefmt)

        # File Logging
        if logger_cfg.log_in_file:
            log_path = os.path.join(logger_cfg.dir, self.get_logfile_name())
            file_handler = logging.FileHandler(log_path, encoding="utf-8")
            file_handler.setLevel(self.get_loglevel(logger_cfg.loglevel_file))
            file_handler.setFormatter(format)
            logger.addHandler(file_handler)

        # Stream Logging
        if logger_cfg.log_in_stream:
            stream_handler = logging.StreamHandler()
            stream_handler.setLevel(self.get_loglevel(logger_cfg.loglevel_stream))
            stream_handler.setFormatter(format)
            logger.addHandler(stream_handler)

        return logger
