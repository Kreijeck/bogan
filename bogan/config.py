import os
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from dotenv import load_dotenv

# init dotenv
load_dotenv(override=True)


# easy env
def env(env_var: str) -> str:
    """Simplify to read environment Variable

    Args:
        env_var (str): name of environment variable

    Returns:
        str : value of environment variable
    """
    return os.getenv(env_var)


# Read version from package metadata or pyproject.toml as fallback
def get_version() -> str:
    """Read version from pyproject.toml first, fallback to package metadata"""
    try:
        # Priorisiere pyproject.toml für Entwicklung
        import re

        pyproject_path = Path(__file__).parent.parent / "pyproject.toml"
        with open(pyproject_path, "r", encoding="utf-8") as f:
            content = f.read()

        version_match = re.search(r'^version\s*=\s*["\']([^"\']+)["\']', content, re.MULTILINE)
        if version_match:
            return version_match.group(1)
        else:
            # Fallback: Try package metadata
            return metadata.version("bogan")
    except (FileNotFoundError, ValueError):
        # Final fallback: Try package metadata
        try:
            return metadata.version("bogan")
        except metadata.PackageNotFoundError:
            return "unknown"


### Generic ###
BOGAN_VERSION = get_version()
ENCODING = "utf-8"

### Flask ###
FLASK_APP = env("FLASK_APP")
FLASK_DEBUG = (env("FLASK_DEBUG") or "").strip().lower() in {"1", "true", "yes", "on"}
FLASK_RUN_PORT = env("FLASK_RUN_PORT")
FLASK_SECRET_KEY = env("FLASK_SECRET_KEY")

### Authentication ###
# Sign-up Secret - muss als Umgebungsvariable gesetzt sein (wird in create_app geprüft)
SIGNUP_SECRET = env("SIGNUP_SECRET")

### Database ###
# Alle Pfade absolut, damit gunicorn/cron unabhängig vom Arbeitsverzeichnis funktionieren
PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parent
INSTANCE_PATH = str(PACKAGE_DIR / "instance")  # Needed for Flask on root
DB_USER = env("DB_USER")
DB_PW = env("DB_PW")
DB_URL = env("DB_URL")
DB_PORT = env("DB_PORT")
DB_NAME = env("DB_NAME")
DB_MIGRATE_DIR = str(PROJECT_DIR / (env("DB_MIGRATE_DIR") or "bogan/db/migrations"))
DB_BGG_BEARER_TOKEN= env("DB_BGG_BEARER_TOKEN")
# Local Database
DB_LOKAL = f"sqlite:///{os.path.join(INSTANCE_PATH, f'{DB_NAME}.db')}"
# TODO Make this cleaner, maybe with a method
if DB_PORT:
    DB_SERVER = f"mysql+pymysql://{DB_USER}:{DB_PW}@{DB_URL}:{DB_PORT}/{DB_NAME}"
else:
    DB_SERVER = f"mysql+pymysql://{DB_USER}:{DB_PW}@{DB_URL}/{DB_NAME}"

DB2USE = DB_LOKAL if env("DB2USE") == "local" else DB_SERVER

# BGG API INFORMATION
BGG_BASE_URL = "https://boardgamegeek.com/xmlapi2"
GAME_USER = "Kreijeck"
# additional xmltodict information
TAG2LIST_BOARDGAME = ("name", "item")
TAG2LIST_PLAY = "player"

### Pathinformation ###
# Events werden im Admin-Bereich bearbeitet und liegen deshalb außerhalb von Git (instance/).
# Die Datei im Repo dient nur als Startwert und wird beim ersten Start kopiert (siehe ensure_event_file).
EVENT_YAML = str(PACKAGE_DIR / "instance" / "events.yaml")
EVENT_YAML_DEFAULT = str(PACKAGE_DIR / "events.yaml")
EXAMPLE_PLAYS_JSON = str(PROJECT_DIR / "data" / "example" / "example_plays.json")
# Ergebnis des täglichen update_db-Laufs, angezeigt im Admin-Dashboard
UPDATE_STATUS_JSON = str(PACKAGE_DIR / "instance" / "update_status.json")

### Rollenstatistik ###
# BGG-IDs der Spiele, deren Brettspiel-Seite Rollen/Fraktionen auswertet.
# Die Rolle wird in der App je Spieler erfasst und kommt über das BGG-Feld "color" an.
ROLE_BOARDGAME_IDS = {
    367379,  # Deal with the Devil
    321608,  # Hegemony
    30933,  # BANG!
    167355,  # Nemesis
    144529,  # Theseus: The Dark Orbit
    170416,  # Vast: The Crystal Caverns
    226631,  # War of the Worlds: The New Wave
    10093,  # Axis & Allies
    220308,  # Gaia Project
    233078,  # Twilight Imperium 4
    286096,  # Tapestry
    167791,  # Terraforming Mars
    162886,  # Spirit Island
    342031,  # Dune: Imperium - Rise of Ix
    397598,  # Dune: Imperium - Uprising
    396790,  # Nucleum
    121921,  # Robinson Crusoe
    291859,  # Riftforce
    434906,  # Tag Team
    440606,  # Compile: Main 2
    90137,  # Blood Bowl: Team Manager
}

### Ignored Players ###
IGNORED_PLAYERS = ["Bot",
                   "Christian",
                   "Felix",
                   "Jörn",
                   "Katka",
                   "Louis",
                   "Markus",
                   "Quinn",
                   ]

### LOGGING ###
@dataclass
class LoggerConfig:
    dir: str = str(PROJECT_DIR / "logs")
    format: str = "%(asctime)s - %(filename)s L%(lineno)d - %(levelname)s - %(message)s"
    datefmt: str = "%d.%m.%y %H:%M:%S"
    log_in_file: bool = True
    log_in_stream: bool = True
    loglevel_file: str = "info"
    loglevel_stream: str = "info"
    filename_datefmt: str = "%Y%m%d"
    filename_prefix: str = "log"


logger_cfg = LoggerConfig()
