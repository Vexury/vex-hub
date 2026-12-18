# Hub-Regeln
Dieses Repo ist mein Wissens-Hub. Sessions hier pflegen das Wiki und arbeiten projektübergreifend.

## Kontext zu Sessionbeginn
- Ein Hook liefert Fristen, offene Punkte und die Wiki-Seite des Projekts. Das erkennst du an der Zeile "Hub-Session:".
- Darunter stehen `Hub:` (Ordner dieses Hubs) und `Hub-Befehl:` (Aufruf des Motors, zum Beispiel für `<Hub-Befehl> cockpit --full`).
- Fehlt zu Sessionbeginn der Hub-Kontext (keine Zeile "Hub-Session:"), zuerst `python <motor>/hub.py context --cwd <arbeitsordner>` ausführen (`<motor>` ist der Ordner des Motors, Standard `$HOME/hub-motor`; wo der Alias `hub` existiert, geht `hub context --cwd <arbeitsordner>`).
- Sobald ein Projekt Thema ist, zuerst `wiki/<name>.md` lesen, dann antworten. Nicht raten.
- Widerspricht der Code dem Wiki, sag es mir. Dann ist das Wiki veraltet.

## Aufbau
- `profil.md`: wer ich bin, Arbeitsweise, ein Satz pro Projekt. Wird in jeder Session geladen, deshalb unter 80 Zeilen halten.
- `wiki/*.md`: eine Seite pro Projekt oder Lebensbereich. Vorlage in `wiki/_template.md`.
- `projects/`: Links auf die echten Projektordner dieser Maschine. Nicht committet.
- `projects.json`: ordnet Projektnamen ihren Wiki-Seiten zu. Neue Projekte mit `hub project add <name> <pfad>`.
- `skills/`: eigene Skills, jeweils ein Ordner mit `SKILL.md`.

## Wiki pflegen
- Struktur der Vorlage beibehalten und `Stand:` oben aktualisieren.
- Fakten vor Prosa. Entscheidungen mit Datum und Grund.
- Zustand statt Verlauf: Faktenzeilen ersetzen statt verlängern. Überholtes löschen, der Verlauf steht in Git.
- Keine Session-Protokolle. Nur was in einem Monat noch stimmt.
- `Offen` enthält nur, was ich oder du in absehbarer Zeit selbst erledigen kannst. Warten auf andere ist ein Fakt.
- Querverweise als `[[seitenname]]`, Dateiname ohne `.md`.
- Marker für die Automatik: `frist:YYYY-MM-DD`, `termin:YYYY-MM-DD`, `monatlich zum N.`, `id:<name>` und `wartet:<name>`.
- Erledigt für den laufenden Monat: `erledigt:YYYY-MM` ans Zeilenende, nie `[x]`.
- Keine lokalen Pfade im Wiki, damit es auf jeder Maschine stimmt.
- Dauerhafte Erkenntnisse trägst du mit dem Skill `sync-wiki` ein. Erst vorschlagen, dann schreiben.

## Git
- Am Ende nur die Dateien committen, die diese Session geändert hat (`git add <dateien>`, nie `git add -A`). Oft laufen mehrere Sessions parallel.
- Beenden mit dem Skill `end-session`: Wiki-Stand prüfen, committen, pushen, lose Enden melden.

## Nie ins Wiki oder in Commits
Passwörter, API-Keys, Tokens, private Schlüssel und Zugangsdaten. Auch nicht in Auszügen.
