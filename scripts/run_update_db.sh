#!/bin/bash
# Aktualisiert die Datenbank des Klons, in dem dieses Skript liegt (bogan oder bogan_dev)
set -uo pipefail

fail() {
    echo "FEHLER: $*" >&2
    exit 1
}

APP_DIR=$(dirname "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")")
PYTHON="$APP_DIR/.venv/bin/python"

cd "$APP_DIR" || fail "Verzeichnis $APP_DIR nicht gefunden."
[[ -x "$PYTHON" ]] || fail "$PYTHON fehlt. Skript aus dem Repo starten und ggf. 'uv sync' ausfuehren."
mkdir -p bogan/instance || fail "bogan/instance kann nicht angelegt werden."

# flock verhindert parallele Laeufe (Cronjob und manueller Start)
exec 9>bogan/instance/update_db.lock
flock --nonblock 9 || fail "Es laeuft bereits ein DB-Update."

# Sichert nur beim ersten Lauf des Tages, also vor dessen Update
"$PYTHON" -m bogan.db.backup_db || fail "Sicherung fehlgeschlagen, Datenbank wurde nicht aktualisiert."

echo "==> DB-Update in $APP_DIR"
# timeout verhindert ein endloses Haengen
timeout 30m "$PYTHON" -m bogan.db.update_db
status=$?

case $status in
    0) echo "OK: Datenbank aktualisiert." ;;
    124) echo "FEHLER: DB-Update nach 30 Minuten abgebrochen." >&2 ;;
    *) echo "FEHLER: DB-Update fehlgeschlagen (Exit-Code $status), siehe Log oben." >&2 ;;
esac
exit $status
