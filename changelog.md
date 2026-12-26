# Version Changelog

## Current Version

- fix: verlorene Koop-Partien (kein Gewinner) werden nicht mehr als Sieg für alle gewertet; Siege werden überall über das Gewinner-Kennzeichen der Partie gezählt, bei Koop-Spielen wird „Gewonnen“/„Verloren“ statt einer Platzierung angezeigt, und sie fließen nicht in die Ø Position der Spieler ein

## 0.13.0

- feat: Rollen-Statistik auf der Brettspiel-Seite (Siegquote, Ø Platz und Ø Punkte je Rolle/Fraktion, insgesamt und je Spieler) für die Spiele in `ROLE_BOARDGAME_IDS` (`bogan/config.py`); die Rolle kommt aus dem BGG-Feld `color`
- db: neue Spalte `player_pos.role` – Migration `b4f2c8a1d9e3` (`flask db upgrade`, danach `update_db` ausführen, um vorhandene Partien zu füllen)
- feat: Partien in Rollenspielen ohne vollständige Rollen werden markiert (Partien-Übersicht, Partie-Seite, Brettspiel-Seite; Suche nach „Rollen fehlen“); die Rollen-Statistik zeigt Anzahl und Datum dieser Partien
- feat: Live-Suche nach Datum oder Spieler bei „Gespielte Partien“ auf der Brettspiel-Seite
- feat: alle Partien-Suchen (Partien, Spielhistorie, Brettspiel-Seite) finden auch deutsche Monatsnamen, z. B. „September“
- change: Reihenfolge der Brettspiel-Seite: Gespielte Partien, Elo, Ranking, Rollen-Statistik, Spieler-Statistik
- feat: die Deploy-Skripte sichern die Datenbank und führen neue Migrationen automatisch aus, bevor der Dienst neu startet
- fix: `update_db` stempelt eine neu angelegte Datenbank auf die neueste Migration, damit `flask db upgrade` dort nicht abbricht

## 0.12.0

- feat: Elo-Rangliste (`/elo`, Navigation „Elo“) mit Top 3 je Brettspiel (durchsuchbar) für alle Spiele mit mehr als 5 gewerteten Partien, Elo je Brettspiel auf der Brettspiel-Seite; Koop- und Solo-Partien werden nicht gewertet
- feat: Jahresrückblick auf der Startseite (Kennzahlen, aufklappbare Top-Listen für meistgespielte Spiele, aktivste Spieler, meiste Siege und neu entdeckte Spiele, Rekorde mit Link zu den Partien des aktivsten Monats; Jahr per `?jahr=YYYY` wählbar)
- fix: Admin-Bereich nur noch unter `/admin` (doppelte Routen/Templates in `auth` entfernt)
- fix: neue Events sind ohne Neustart verfügbar, unbekannte Events liefern 404
- security: `SIGNUP_SECRET` und `FLASK_SECRET_KEY` sind Pflicht, kein Standard-Secret mehr
- security: CSRF-Schutz für alle Formulare (Flask-WTF)
- fix: Abstimmungstool ohne globalen Zustand, kein Absturz ohne Spielauswahl
- fix: fehlende Templates/Routen (`error.html`, `/search`, `/add_game`, `/game`)
- refactor: alle Routen nutzen die request-gebundene `db.session` statt pro Request eine neue Engine
- refactor: `update_db.py` ohne Seiteneffekte beim Import, Session wird explizit übergeben
- refactor: einheitliche Ranking-Logik (`rank_player_positions`); Spielerstatistiken werten geteilte Plätze jetzt wie alle anderen Seiten
- refactor: Spieler einer Partie sind über die Relationship sortiert statt nachträglich umsortiert
- fix: `FLASK_DEBUG=0` wird korrekt als deaktiviert erkannt
- fix: BGG-Fehler werden als `BGGApiError` gemeldet statt als leeres Ergebnis; Netzwerkfehler werden wiederholt
- fix: `update_db` löscht nichts, wenn BGG 0 Partien liefert, die Datenbank aber Partien enthält
- feat: Status des täglichen DB-Updates im Admin-Dashboard; Warnung für Admins bei Fehlern oder wenn seit über 30 h kein Update erfolgreich war
- feat: Testsuite mit pytest (`uv run pytest`)
- feat: `scripts/run_update_db.sh` sichert Datenbank und `events.yaml` einmal täglich (14 Stände)
- change: Events liegen in `bogan/instance/events.yaml` (nicht mehr in Git), Startwert aus `bogan/events.yaml`
- fix: alle Pfade (Events, Logs, Migrationen) unabhängig vom Arbeitsverzeichnis
- perf: Event-Seiten laden alle Partien in einer Abfrage (max. 2 statt bis zu 516 Queries)
- db: eindeutige `game.game_bgg_id` und `(game_id, player_id)` – Migration `7d3e1a9c4b20` (`flask db upgrade`)

## 0.11.1

- bugfix: included players are handled correctly

## 0.11.0

- add Spielewochenende Baiersbronn, Mittwochsrunde 2026

## 0.10.0

- fix: verwende BGG Bearer Token für datenbankupdate
- !: neue .env Variable benötigt
- fix: kleine Anpassung an events.yaml generierung
  
## 0.9.0

- Spielerleiste bei einzelnem Spiel zu sehen
- zusätzliche Statistik bei einem Brettspiel
- es werden mind. 2 Spiele für die besten Brettspiele eines Spielers benötigt

## 0.8.0

- **Admin-Interface**: Vollständiges Verwaltungssystem mit Dashboard, Event-Management und Datenbank-Übersicht
- **Produktionssetup**: Interaktives Admin-Erstellungs-Script für sichere Deployment-Vorbereitung

## 0.7.6

- bugfixes auf "mobile devices"

## 0.7.5

- Ranking table jetzt als Tabs zu sehen
- Ranking auch in Brettspielen verfügbar
- neue Berechnung Ranking/playtime ohne Zeitangabe: default Time aus Beschreibung des Brettspiels

## 0.7.0

- Registrierung nur mit Passwort möglich
- Profilseite kann mit Spieler verknüpft werden
- farbliche Style Anpassungen, inkl. Optimierung bright-dark-mode
- Kurzübersicht über alle Spieler

## 0.6.0

- **KI Unterstützung**
- Landing Page mit Leben gefüllt
- Mehr Details bei den Brettspielen
- Statistiken für Spieler
- einzelne Partien können angezeigt werden
- Verlinkungen zwischen Partien, Brettspielen und Spielern möglich

## 0.5.0

- Packetmanager uv wird verwendet
- Login Mechanismus - name und Passwort ist genug - breaking change in db

## 0.4.1

- Brettspielseite als Übersicht [analyse specific queries](https://github.com/Kreijeck/bogan/issues/14)

## 0.4.0

- Anpassung der Events -> Formatierungsfix und Anzeigen von Rankingtabellen - [Update EventPage #19](https://github.com/Kreijeck/bogan/issues/19)
- Anpassungen an Datenbankupdate
  - Update statt löschen
  - Aussagekräftige Logs
- Einfügen von Logging

## 0.3.2

- Bilder werden in event-Tabelle angezeigt
- fix: API call Boardgame wird auf 20 Einträge limitiert und gesplittet
- location, player, player_pos und game Datenbank wird am Anfang geleert

## 0.3.0

- Events wurden initial angelegt und Zeigen Tabellen auf der Website an

## 0.2.0

- Datenbank wird eingelesen und geupdatet
