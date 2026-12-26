import shutil
import sqlite3
import sys
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

import bogan.config as cfg
from bogan.utils import Logger

logger = Logger().setup_logger(__file__)

# Anzahl der Tagesstände, die je Datei aufgehoben werden
KEEP_BACKUPS = 14


def daily_backup(source: Path, backup_dir: Path, today: date, keep: int = KEEP_BACKUPS) -> Path | None:
    """Sichert `source` höchstens einmal pro Tag und löscht die ältesten Sicherungen.

    Returns:
        Path | None: die neu angelegte Sicherung, None wenn es für heute schon eine gibt oder `source` fehlt
    """
    return _backup(source, backup_dir, today.isoformat(), "????-??-??", keep)


def update_backup(source: Path, backup_dir: Path, now: datetime, keep: int = KEEP_BACKUPS) -> Path | None:
    """Wie `daily_backup`, sichert aber bei jedem Aufruf (vor den Migrationen eines Deployments)."""
    return _backup(source, backup_dir, f"vor_update_{now:%Y-%m-%d_%H%M%S}", "vor_update_*", keep)


def _backup(source: Path, backup_dir: Path, stamp: str, rotation_pattern: str, keep: int) -> Path | None:
    if not source.exists():
        return None

    target = backup_dir / f"{source.stem}_{stamp}{source.suffix}"
    if target.exists():
        return None

    backup_dir.mkdir(parents=True, exist_ok=True)
    # Erst nach vollständigem Schreiben umbenennen, damit ein Abbruch nicht als Sicherung zählt
    tmp = target.with_name(target.name + ".tmp")
    tmp.unlink(missing_ok=True)
    if source.suffix == ".db":
        # Backup-API statt Dateikopie: konsistent, auch während die App schreibt
        with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(tmp)) as dst:
            src.backup(dst)
    else:
        shutil.copyfile(source, tmp)
    tmp.replace(target)

    backups = sorted(backup_dir.glob(f"{source.stem}_{rotation_pattern}{source.suffix}"))
    for old in backups[:-keep]:
        old.unlink()
    return target


def main():
    sources = [Path(cfg.EVENT_YAML)]
    if cfg.DB2USE.startswith("sqlite:///"):
        sources.append(Path(cfg.DB2USE.removeprefix("sqlite:///")))
    else:
        logger.warning("Keine SQLite-Datenbank (DB2USE ist nicht 'local'), die Datenbank wird nicht gesichert.")

    backup_dir = Path(cfg.INSTANCE_PATH) / "backups"
    before_update = "--vor-update" in sys.argv[1:]
    for source in sources:
        if before_update:
            target = update_backup(source, backup_dir, datetime.now())
        else:
            target = daily_backup(source, backup_dir, date.today())
        if target:
            logger.info(f"[Backup] angelegt: {target}")


if __name__ == "__main__":
    main()
