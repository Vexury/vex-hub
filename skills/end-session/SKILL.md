---
name: end-session
description: Abschluss-Check einer Session, damit sie gefahrlos geschlossen werden kann: Wiki-Stand, Commit und Push des Hubs, offene Änderungen in Projekt-Repos, lose Enden. Aufrufen bei "end-session", "kann ich schließen?", "ist alles gepusht?", "ist das Wichtigste im Hub?".
---

# end-session

Ziel: Am Ende steht eine klare Aussage, ob die Session sofort geschlossen werden kann. Ist alles sauber, ohne Rückfrage durchlaufen; nur fragen, wenn wirklich etwas zu entscheiden ist.

Alle Pfade gelten relativ zum Inhalts-Repo (dem Hub). Die Session-ID steht in der Zeile `Hub-Session: <id>`, die der Session-Start ausgibt. Der Session-Start nennt in der Zeile `Hub: <pfad>` den Ordner des Hubs; Git-Befehle dort mit `git -C <pfad>` ausführen. Die Zeile `Hub-Befehl:` enthält den Aufruf des Motors, unten als `<Hub-Befehl>` geschrieben (wo der Alias `hub` existiert, reicht `hub`; in PowerShell ein `&` davorsetzen, wenn er mit einem Anführungszeichen beginnt).

## Vorgehen
1. **Wissen:** Die Session nach Dingen durchgehen, die in einem Monat noch gelten (Entscheidungen, Fakten, Fristen, offene Punkte) und noch nicht im Wiki stehen.
   - Gibt es welche, den Ablauf aus `sync-wiki` ausführen (Vorschlag, Okay, schreiben).
   - Gibt es keine, nur "Wiki: nichts Neues" melden und nicht nachfragen.
2. **Hub-Commit:**
   - Die Dateien dieser Session stehen in `.git/session-files/<id>.txt`, ein Pfad pro Zeile, relativ zum Hub. Mit `git status --short` abgleichen und nur Pfade nehmen, die tatsächlich geändert sind. Dazu zählen alle Datei-Änderungen der Session.
   - Fehlt nur die Datei und hat diese Session nach ihrem eigenen Verlauf nichts im Hub geändert, gibt es nichts zu committen: weiter mit Schritt 3, geänderte Dateien in `git status` sind fremd.
   - Fehlt die Zeile `Hub-Session:`, oder fehlt die Datei, obwohl die Session im Hub geschrieben hat, nicht raten: `git status --short` zeigen und fragen, welche Dateien zur Session gehören.
   - Danach `<Hub-Befehl> cockpit --full` ausführen. Meldet es Grenzverstöße, tote Links oder Marker-Fehler auf den geänderten Seiten, vor dem Commit klären.
   - Nur diese Dateien mit `git add <Datei> <Datei>` einzeln stagen und mit sprechender Nachricht committen. Nie alles auf einmal stagen: oft laufen mehrere Sessions parallel im selben Hub. Commit-Konventionen aus der `AGENTS.md` des Hubs beachten.
   - Übrige Änderungen in `git status` gehören anderen Sessions oder dem Nutzer: nur melden, nicht anfassen.
3. **Push:** Gibt es einen Remote (`git remote`) und sagt die `AGENTS.md` nichts anderes, ist der Hub dem Remote voraus (`git rev-list --count @{u}..HEAD`), dann pushen und danach prüfen, dass der Zähler 0 ist. Hat der Branch noch keinen Upstream, `git push -u <remote> <branch>`. Schlägt der Push fehl, `git pull --rebase --autostash` versuchen und erneut pushen; bei Konflikten `git rebase --abort` ausführen, stoppen und melden. Ohne Remote entfällt der Schritt, das ist kein Fehler.
4. **Projekt-Repos:** Für jedes Repo außerhalb des Hubs, in dem die Session gearbeitet hat, `git status --short` und nicht gepushte Commits prüfen. Dort nichts committen oder pushen, die Projekte haben eigene Regeln. Befunde als "offene Änderungen" mit Repo und Dateianzahl melden. Repos, die die Session nicht berührt hat, nicht prüfen.
5. **Lose Enden:** Noch laufende Hintergrundprozesse oder vorbereitete Nachrichten, die auf den Nutzer warten? Nur aufführen, was es wirklich gibt.
6. **Urteil:** Als letzte Zeile genau eins von beiden:
   - `Kannst schließen.` mit einem Halbsatz, was committet und gepusht wurde (zum Beispiel "1 Commit im Hub gepusht").
   - `Noch nicht schließen:` gefolgt von einer kurzen Liste der offenen Punkte, darunter etwaige "offene Änderungen" in Projekt-Repos.
   Fremde Änderungen im Hub verhindern `Kannst schließen.` nicht, sie werden davor nur genannt.

Keine Zusammenfassung der Session, kein Ausblick. Der Agent kann die Session nicht selbst beenden; nach `Kannst schließen.` beendet der Nutzer sie selbst.
