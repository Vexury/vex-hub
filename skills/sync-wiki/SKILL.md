---
name: sync-wiki
description: Überträgt dauerhafte Erkenntnisse der aktuellen Session in die passende Wiki-Seite des Hubs. Aufrufen am Session-Ende oder wenn eine Entscheidung gefallen ist ("sync wiki", "trag das ins Wiki ein", "sync-wiki").
---

# sync-wiki

Ziel: Das Wiki bleibt die Wahrheit über die Projekte, ohne dass es von Hand gepflegt werden muss. Alle Pfade gelten relativ zum Inhalts-Repo (dem Hub). Der Session-Start nennt in der Zeile `Hub: <pfad>` den Ordner des Hubs; Git-Befehle dort mit `git -C <pfad>` ausführen. Die Zeile `Hub-Befehl:` enthält den Aufruf des Motors, unten als `<Hub-Befehl>` geschrieben (wo der Alias `hub` existiert, reicht `hub`; in PowerShell ein `&` davorsetzen, wenn er mit einem Anführungszeichen beginnt).

## Vorgehen
1. Projekt aus dem Gespräch bestimmen. Bei Unklarheit fragen, nicht raten. Gibt es keine Seite, `wiki/_template.md` als Vorlage nehmen und einen kurzen Slug wählen.
2. Die aktuelle Seite vollständig lesen.
3. Aus der Session sammeln, was in einem Monat noch gilt (siehe "Was ins Wiki gehört" und "Offene Punkte").
4. Vorschlag zeigen: Diff alt/neu je Abschnitt, dazu je Seite die Bilanz `offen: vorher -> nachher, +neu / -erledigt`. Erst nach dem Okay des Nutzers schreiben.
5. Vor dem Schreiben prüfen, ob eine andere Session dieselbe Seite bearbeitet: Zeigt `git status --short` die Seite als geändert, steht sie aber nicht in der Liste dieser Session (`.git/session-files/<id>.txt`, ID aus der Zeile `Hub-Session:`), stammt die Änderung von jemand anderem. Dann den Nutzer fragen, statt darüber hinwegzuschreiben. Die Prüfung direkt vor dem Schreiben wiederholen.
6. Schreiben nach "Schreibregeln", "Marker" und "Links".
7. Mit `<Hub-Befehl> cockpit --full` prüfen, dass keine Grenze gerissen wird und keine toten Links oder Marker-Fehler gemeldet werden.
8. Kam eine Korrektur an der Arbeitsweise, die überall gelten soll, separat fragen, ob sie in die Regeldatei des Hubs (`AGENTS.md`) gehört. Nie ungefragt dort schreiben.

Commit und Push macht `end-session`, nicht dieser Skill.

## Was ins Wiki gehört
- Neue Fakten: Stack, Accounts, Personen, Zahlen, Fristen.
- Entscheidungen mit Datum und Grund.
- Erledigte und neue offene Punkte.
- Fallen, die Zeit gekostet haben und nicht aus dem Code ableitbar sind.
- Nicht: Session-Verlauf, was ausprobiert wurde, lokale Pfade, alles, was `git log` oder der Code zeigt.
- Nur fürs Arbeiten am Code (Spielregeln, UI-Details, Code-Fallen): ins Projekt-Repo, etwa unter `docs/`. Das Wiki behält Stand, Konten, Verträge, Geld, Recht, Termine und Produktentscheidungen.

## Offene Punkte
- Zuerst die bestehenden `- [ ]` der Seite durchgehen und erledigte, überholte oder doppelte zum Streichen vorschlagen.
- Neues `- [ ]` nur, was der Nutzer oder der Agent realistisch in absehbarer Zeit (Wochen, nicht Monate) selbst erledigen kann, mit konkretem nächsten Schritt.
- Alles andere wird ein Fakt ohne Checkbox:
  - Aufgaben anderer: Zeile "Wartet auf ..." unter Fakten
  - langfristige Vorhaben und Bedingungen: unter Fakten oder Fallen
  - Ideen und Optionen: ins Backlog des Projekts oder als Fakt mit Verweis
- Nur einmal erwähnt heißt nicht offen.
- Vorher prüfen, ob der Punkt auf einer anderen Seite schon steht.
- Höchstens zwei neue Punkte pro Sync, mehr nur mit Begründung je Punkt.

## Schreibregeln
- Struktur der Seite beibehalten, `Stand:` auf heute setzen, Widersprüche zu bestehenden Zeilen auflösen statt beide stehen zu lassen.
- Zustand statt Verlauf: Eine Faktenzeile beschreibt den aktuellen Stand und wird beim Update ersetzt, nicht verlängert. Keine Ketten wie "am X ..., seit Y ..., dann Z ...".
- Überholte Entscheidungen löschen oder auf einen Satz mit dem heute geltenden Stand kürzen. Der Verlauf steht in Git.
- Stolpersteine unter "Fallen und Gelerntes", nicht in die Faktenzeile.
- Verdichten kürzt Prosa, nie Daten: Zahlen, Beträge, Aktenzeichen, Datumsangaben und Quellen bleiben, solange sie gelten.
- Nach jedem Verdichten, Kürzen oder Löschen die entfernten Zeilen (`git diff`) durchgehen: Steht ein Datum, Betrag, eine Nummer oder ein Link nur dort, bleibt er erhalten oder der Vorschlag nennt den Grund, warum er überholt ist.
- Grenzen (das Cockpit meldet sie): Eine Zeile über 1.200 Zeichen oder ein Abschnitt über 30 Einträge heißt verdichten oder aufteilen, bevor etwas dazukommt. Eine Seite über 30 KB wird geteilt statt weiter ergänzt: zusammengehörige Zeilen wörtlich auf eine Unterseite verschieben, im Original darauf verweisen, beim Teilen nie zusammenfassen.

## Marker
- Fristen immer mit Marker am Zeilenende: `frist:YYYY-MM-DD` (bis dahin muss etwas passieren) oder `termin:YYYY-MM-DD` (fester Termin). Nur Marker und `monatlich zum N.` zählen im Cockpit, ein Datum ohne Marker ist nur Text.
- Wiederkehrende Aufgaben: offener Punkt mit `monatlich zum N.` im Text. Das Cockpit zeigt den nächsten N. als Frist, der Punkt bleibt offen.
- Für den laufenden Monat erledigt: `erledigt:YYYY-MM` ans Zeilenende setzen oder ersetzen, nie `[x]`. Das Cockpit springt dann zum Folgemonat.
- Einmalige Punkte abhaken (`- [x]`), dann zählt ihr Marker nicht mehr.
- Abhängigkeiten, auch seitenübergreifend: Der Blocker bekommt `id:<name>` (klein, mit Bindestrichen), der abhängige Punkt `wartet:<name>`.
- Wartet ein Punkt auf etwas außerhalb des Hubs (Antwort einer Person, ein Dokument), steht `wartet:<name>` ohne passende `id:`. Das gilt als extern.
- Einen Blocker mit Abhängigen erst abhaken statt löschen, dann meldet das Cockpit die abhängigen Punkte als "jetzt dran". Danach die `wartet:`-Marker entfernen und den Blocker löschen.

## Links
- Verweise auf andere Seiten als `[[slug]]` (Dateiname ohne .md). Das Cockpit meldet tote Links.
- Beispiel-Pfade mit Platzhalter in spitzen Klammern schreiben (`wiki/<name>.md`), nie mit einem erfundenen Namen.
