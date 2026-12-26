import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta

from bogan.db.backup_db import daily_backup, update_backup


def test_daily_backup_once_per_day_with_rotation(tmp_path):
    source = tmp_path / "bogan_app.db"
    with closing(sqlite3.connect(source)) as con, con:
        con.execute("CREATE TABLE t (x)")
        con.execute("INSERT INTO t VALUES (1)")
    backup_dir = tmp_path / "backups"
    start = date(2026, 1, 1)

    first = daily_backup(source, backup_dir, start, keep=2)
    with closing(sqlite3.connect(first)) as con:
        assert con.execute("SELECT x FROM t").fetchall() == [(1,)]
    assert daily_backup(source, backup_dir, start, keep=2) is None

    for offset in (1, 2):
        daily_backup(source, backup_dir, start + timedelta(days=offset), keep=2)
    assert sorted(p.name for p in backup_dir.iterdir()) == ["bogan_app_2026-01-02.db", "bogan_app_2026-01-03.db"]


def test_update_backup_runs_every_time_and_keeps_daily_backups(tmp_path):
    source = tmp_path / "events.yaml"
    source.write_text("a: 1", encoding="utf-8")
    backup_dir = tmp_path / "backups"
    daily_backup(source, backup_dir, date(2026, 1, 1), keep=2)

    for second in (1, 2, 3):
        update_backup(source, backup_dir, datetime(2026, 1, 1, 12, 0, second), keep=2)

    assert sorted(p.name for p in backup_dir.iterdir()) == [
        "events_2026-01-01.yaml",
        "events_vor_update_2026-01-01_120002.yaml",
        "events_vor_update_2026-01-01_120003.yaml",
    ]


def test_daily_backup_skips_missing_source(tmp_path):
    assert daily_backup(tmp_path / "fehlt.db", tmp_path / "backups", date(2026, 1, 1)) is None
    # sqlite3.connect würde sonst eine leere Datenbank anlegen
    assert not (tmp_path / "fehlt.db").exists()
