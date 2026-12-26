# 🎲 BOGAN - Board Game Analytics

Eine Flask-basierte Webanwendung zur Verwaltung und Analyse von Brettspielen und Spielrunden.

## ✨ Features

- 📊 **Spieler-Statistiken** - Verfolge Siege, Niederlagen und Spielverhalten
- 🎮 **Spiel-Management** - Verwalte Brettspiele mit BGG-Integration
- 📅 **Event-Verwaltung** - Organisiere Spieleabende
- 📱 **Mobile-optimiert** - Responsive Design für alle Geräte
- 🔐 **Admin-Interface** - Verwaltungssystem auf Webinterface

## 🚀 Installation

### Voraussetzungen

- Python 3.10+
- UV (Python Package Manager)

### Setup

```bash
# Repository klonen
git clone <repository-url>
cd bogan

# Dependencies installieren
uv sync

# virtual environment aktivieren
Windows: 
```bash
.venv\Scripts\activate
```

Linux

```bash
source .venv/bin/activate
```

### Datenbank erstellen

```bash
uv run ".\bogan\db\update_db.py"
```

Eine neu angelegte Datenbank wird dabei automatisch auf die neueste Migration gestempelt.

Für den täglichen Abgleich mit BGG per Cronjob, z. B. jeden Morgen um 4 Uhr:

```bash
0 4 * * * /pfad/zu/bogan/scripts/run_update_db.sh
```

Das Skript kann auch manuell gestartet werden. Es aktualisiert die Datenbank des Klons, in dem es liegt, und verhindert parallele Läufe im selben Klon.

#### Sicherungen

Vor dem ersten Update des Tages sichert das Skript die SQLite-Datenbank und `events.yaml` nach `bogan/instance/backups/`. Aufgehoben werden je die letzten 14 Tagesstände. Schlägt die Sicherung fehl, wird nicht aktualisiert. Bei `DB2USE=server` wird die Datenbank nicht gesichert. Die Sicherungen liegen auf demselben Rechner, gegen einen Plattenausfall hilft nur eine zusätzliche Kopie auf einem anderen Gerät.

Wiederherstellen (Beispiel Produktivsystem, im Projektordner):

```bash
sudo systemctl stop bogan-gunicorn.service
cp bogan/instance/backups/bogan_app_JJJJ-MM-TT.db bogan/instance/bogan_app.db
sudo systemctl start bogan-gunicorn.service
```

Partien, die auf BGG gelöscht wurden, werden auch in der Datenbank gelöscht. Schlägt der Abruf bei BGG fehl, wird nichts geändert. Liefert BGG 0 Partien, obwohl die Datenbank Partien enthält, bricht das Update ebenfalls ohne Änderungen ab.

Jeder Lauf schreibt sein Ergebnis nach `bogan/instance/update_status.json`. Das Admin-Dashboard zeigt den letzten Lauf an. Admins sehen auf jeder Seite eine Warnung, wenn das letzte Update fehlgeschlagen ist oder seit über 30 Stunden kein Update erfolgreich war (z. B. weil der Cronjob nicht läuft). Bei einem Fehler endet das Skript mit Exit-Code 1.

### Rollen-Statistik

Für Spiele mit Rollen oder Fraktionen zeigt die Brettspiel-Seite, wie gut jede Rolle insgesamt und je Spieler abschneidet. Die Rolle wird in der App je Spieler erfasst und kommt über das BGG-Feld `color` in die Datenbank; mehrere Rollen werden mit `／` getrennt und einzeln gewertet. Welche Spiele ausgewertet werden, steht in `ROLE_BOARDGAME_IDS` in `bogan/config.py` (BGG-IDs).

### Tests ausführen

```bash
uv run pytest
```

### Datenbank-Migrationen

Die Deploy-Skripte `scripts/update_git_and_restart_bogan.sh` und `-dev.sh` erledigen das automatisch: Nach `git pull` und `uv sync` sichern sie Datenbank und `events.yaml` (`bogan_app_vor_update_JJJJ-MM-TT_HHMMSS.db`, die letzten 14 Stände) und führen neue Migrationen aus. Schlägt Sicherung oder Migration fehl, wird der Dienst nicht neu gestartet.

Ohne Skript, nach einem Update mit neuen Migrationen (`bogan/db/migrations/versions`):

```bash
uv run flask db upgrade
```

### Anwendung starten

```bash
uv run flask run
```

## 🔧 Konfiguration

### Umgebungsvariablen

```bash
# .env Datei aus .env_template erstellen
FLASK_DEBUG=False
SECRET_KEY=your-secret-key
# aktuell wird eine lokale DB verwendet, dann sind nur diese Felder nötig
DB2USE='local'
DB_URL=sqlite:///instance/bogan_app.db
# servereitige DB bitte restl. Felder ausfüllen
```

### Admin-Benutzer erstellen

Für den Zugriff auf das Admin-Interface über ssh:

```bash
# Interaktives Script ausführen
uv run python create_admin.py

# Folge den Anweisungen:
# 1. Benutzername eingeben
# 2. Email eingeben (optional)
# 3. Passwort eingeben und bestätigen
```

Das Script bietet folgende Optionen:

- ✅ Neuen Admin-Benutzer erstellen
- ✅ Existierende Admin-Benutzer anzeigen
- ✅ Sichere Passworteingabe
- ✅ Benutzervalidierung

### Admin-Benutzer verwalten

```bash
# Alle Admin-Benutzer anzeigen
uv run python create_admin.py
# Dann Option 2 wählen
```

### Troubleshooting

#### Problem: "Flask app not found"

```bash
# Stelle sicher, dass du im richtigen Verzeichnis bist
cd /pfad/zu/deiner/bogan-app
```

#### Problem: "Database not found"

```bash
# Erstelle die Datenbank zuerst
uv run python -c "from bogan.db.models import db; db.create_all()"
```

## 📁 Projektstruktur

```tree
bogan/
├── bogan/                  # Hauptanwendung
│   ├── admin/             # Admin-Interface
│   ├── auth/              # Authentifizierung
│   ├── db/                # Datenbankmodelle
│   ├── main/              # Hauptrouten
│   ├── static/            # CSS, JS, Bilder
│   └── tools/             # Hilfswerkzeuge
├── instance/              # Datenbankdateien
├── logs/                  # Log-Dateien
├── tests/                 # Tests
├── create_admin.py        # Admin-Benutzer erstellen
└── wsgi.py               # WSGI Entry Point
```

## 🎯 Verwendung

### Web-Interface

1. **Hauptseite**: `http://localhost:3181/`
2. **Login**: `http://localhost:3181/auth/login`
3. **Admin-Panel**: `http://localhost:3181/admin/`

### Admin-Features

Das Admin-Interface bietet:

- 📊 **Dashboard** - Systemstatistiken und Übersicht
- 👥 **Benutzer-Verwaltung** - Benutzerrollen verwalten
- 📅 **Event-Management** - Events erstellen, bearbeiten, löschen

Events werden in `bogan/instance/events.yaml` gespeichert (nicht in Git). Beim ersten Start wird die Datei aus `bogan/events.yaml` angelegt; danach gilt nur noch die Datei in `instance/`. Neue Events also über das Admin-Interface anlegen, nicht mehr per Commit.
- 💾 **Datenbank-Übersicht** - Tabelleninhalt anzeigen

### Benutzer-Features

- 🔐 **Registrierung/Login** - Sichere Benutzeranmeldung
- 👤 **Profil-Management** - Persönliche Daten verwalten
- 🎲 **Spiele-Browser** - Brettspiele durchsuchen
- 📈 **Statistiken** - Persönliche Spielstatistiken

## 🛠️ Entwicklung

### Tests ausführen

- aktuell noch nicht implementiert

## 📦 Deployment

### Produktionssetup

1. **Umgebung vorbereiten**:

   ```bash
   # Produktions-Dependencies
   uv sync --locked --no-dev

   # Umgebungsvariablen setzen
   export FLASK_ENV=production
   export FLASK_SECRET_KEY=your-production-secret
   export SIGNUP_SECRET=your-signup-secret
   ```

2. **Admin-Benutzer erstellen**:

   ```bash
   uv run python create_admin.py
   ```

3. **Webserver starten**:

   ```bash
   # Mit Gunicorn
   uv run gunicorn -w 4 -b 0.0.0.0:<port> wsgi:app

   # Oder direkt mit Flask (nur für Entwicklung)
   uv run flask run --host=0.0.0.0 --port=8000
   ```

### Updates auf dem Server

Die Skripte pullen den aktuell ausgecheckten Branch, aktualisieren die Dependencies, starten den Dienst neu und prüfen, ob die Seite antwortet:

```bash
# Produktivsystem
/home/bogan-kreijeck/bogan/scripts/update_git_and_restart_bogan.sh

# Dev-System
/home/bogan-kreijeck/bogan_dev/scripts/update_git_and_restart_bogan-dev.sh
```

## 📄 Lizenz

Siehe [LICENSE](LICENSE) Datei für Details.

## 🆘 Support

Bei Problemen oder Fragen:

- 📝 Erstelle ein Issue im Repository
- 📧 Kontaktiere den Entwickler
