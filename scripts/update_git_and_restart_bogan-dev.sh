#!/bin/bash
set -uo pipefail

APP_DIR="/home/bogan-kreijeck/bogan_dev"
SERVICE="bogan-dev-gunicorn.service"
URL="https://bogan-dev.kreijeck.ipv64.net/"

# uv liegt meist in ~/.local/bin, das in nicht-interaktiven Shells fehlt
export PATH="$HOME/.local/bin:$PATH"

fail() {
    echo "FEHLER: $*" >&2
    exit 1
}

cd "$APP_DIR" || fail "Verzeichnis $APP_DIR nicht gefunden."
command -v uv >/dev/null || fail "uv wurde nicht gefunden."
branch=$(git symbolic-ref --short HEAD) || fail "Kein Branch ausgecheckt (detached HEAD)."

echo "==> Hole Branch '$branch'"
git pull --ff-only origin "$branch" || fail "git pull fehlgeschlagen. Dienst wurde nicht neu gestartet."

echo "==> Aktualisiere Dependencies"
uv sync --locked --no-dev || fail "uv sync fehlgeschlagen. Dienst wurde nicht neu gestartet."

echo "==> Sichere Datenbank"
uv run --no-sync python -m bogan.db.backup_db --vor-update || fail "Sicherung fehlgeschlagen. Datenbank unveraendert, Dienst wurde nicht neu gestartet."

echo "==> Fuehre Datenbank-Migrationen aus"
uv run --no-sync flask --app bogan db upgrade || fail "Migration fehlgeschlagen. Dienst wurde nicht neu gestartet. Sicherung liegt in bogan/instance/backups/."

echo "==> Starte $SERVICE neu"
if sudo systemctl restart "$SERVICE"; then
    echo "==> Pruefe $URL"
    # "active" allein reicht nicht: Worker koennen erst nach dem Start abstuerzen
    for _ in {1..10}; do
        sleep 3
        if systemctl is-active --quiet "$SERVICE" && curl --fail --silent --max-time 10 --output /dev/null "$URL"; then
            echo "OK: $SERVICE laeuft und $URL antwortet (Stand: $(git log -1 --format='%h %s'))."
            exit 0
        fi
    done
fi

sudo systemctl status "$SERVICE" --no-pager -l
sudo journalctl -u "$SERVICE" -n 50 --no-pager
fail "$SERVICE oder $URL funktioniert nach dem Update nicht, siehe Log oben."

