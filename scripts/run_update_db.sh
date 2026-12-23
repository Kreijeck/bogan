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

echo "==> DB-Update in $APP_DIR"
# flock verhindert parallele Laeufe (Cronjob und manueller Start), timeout ein endloses Haengen
flock --nonblock --conflict-exit-code 75 bogan/instance/update_db.lock \
    timeout 30m "$PYTHON" -m bogan.db.update_db
status=$?

case $status in
    0) echo "OK: Datenbank aktualisiert." ;;
    75) echo "FEHLER: Es laeuft bereits ein DB-Update." >&2 ;;
    124) echo "FEHLER: DB-Update nach 30 Minuten abgebrochen." >&2 ;;
    *) echo "FEHLER: DB-Update fehlgeschlagen (Exit-Code $status), siehe Log oben." >&2 ;;
esac
exit $status
