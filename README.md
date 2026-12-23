# vex-hub

Ein persönlicher Wissens-Hub für Coding-Agenten. Dein Wissen (Fakten, Entscheidungen, offene Punkte, Arbeitsregeln) liegt als Markdown in einem Git-Repo, dem Inhalts-Repo. Der Motor in diesem Repo verbindet es mit Claude Code und Codex CLI: Beim Start einer Session bekommt der Agent Fristen, offene Punkte und die Wiki-Seite des Projekts, in dem er läuft. Neue Erkenntnisse schreibt er nach deinem Okay zurück ins Wiki.

Motor und Inhalt sind getrennt. Der Motor ist öffentlich und enthält keine persönlichen Daten. Dein Inhalts-Repo bleibt privat und gehört dir.

Autor: [Vexury](https://vexury.dev). Lizenz: MIT.

## Voraussetzungen

- Git
- Python 3.10 oder neuer, nur Standardbibliothek, keine Pakete
- Claude Code oder Codex CLI (beide gleichzeitig geht auch)

Windows ist der zuerst getestete Pfad, macOS und Linux laufen über die CI.

## Einrichtung

PowerShell (läuft in Windows PowerShell 5.1 und 7; unter Bash `$HOME` genauso verwendbar):

```
# 1. Motor holen
git clone https://github.com/Vexury/vex-hub.git "$HOME/vex-hub"
# 2. Inhalts-Repo anlegen, Agenten anbinden
python "$HOME/vex-hub/hub.py" init
# 3. Projekt verknüpfen
python "$HOME/vex-hub/hub.py" project add meine-app "$HOME/code/meine-app"
# 4. Remote fürs Inhalts-Repo setzen
git -C "$HOME/hub" remote add origin <url-deines-privaten-repos>
# 5. Ersten Stand hochladen
git -C "$HOME/hub" push -u origin main
```

`init` legt das Inhalts-Repo mit dem Branch `main` an. Hast du es selbst angelegt und heißt der Branch anders (`git -C "$HOME/hub" branch --show-current`), diesen Namen einsetzen.

Nur Codex: Codex führt Hooks erst aus, wenn du ihnen vertraut hast. Nach `init` Codex einmal starten, `/hooks` aufrufen und die drei Hooks von `hub.py` bestätigen. Ohne diesen Schritt bleibt Codex ohne Hub-Kontext und ohne Sperre, und es gibt keine Fehlermeldung. Ändert sich ein Hook-Befehl (neuer Python-Pfad, Motor verschoben), fragt `/hooks` erneut.

Schritt 6: den Agenten in `$HOME/code/meine-app` starten. Beim Session-Start erscheinen die Zeilen `Hub-Session:`, `Hub:` (Ordner des Inhalts-Repos) und `Hub-Befehl:` (Aufruf des Motors) samt Kontext.

Was `init` macht:

- legt das Inhalts-Repo an (Standard `~/hub`, anderer Ort mit `--content <ordner>`), kopiert die Vorlage hinein und setzt ein Git-Repo auf. Vorhandene Dateien werden nie überschrieben.
- macht in einem frisch angelegten Repo den ersten Commit `Hub angelegt` mit genau den kopierten Vorlagendateien. Fehlt die Git-Identität (`user.name`, `user.email`), bricht `init` nicht ab, sondern zeigt die Befehle zum Nachholen.
- trägt die Hooks (Session-Start, vor und nach Tool-Aufrufen, bei Claude Code zusätzlich nach fehlgeschlagenen Tool-Aufrufen) in die Konfiguration der Agenten ein. Fremde Einträge bleiben unangetastet, ein zweiter Lauf dupliziert nichts. Mit `--agents claude,codex` wählst du die Agenten, sonst nimmt `init` die vorhandenen (`~/.claude`, `~/.codex`).
- verlinkt die Skills `sync-wiki` und `end-session` in die Skill-Ordner der Agenten.

`hub project add` legt einen Link in `projects/`, einen Eintrag in `projects.json` und eine Wiki-Seite an und committet diese Dateien im Hub. Hatte eine davon schon eigene, nicht committete Änderungen, bleibt sie außen vor und `project add` sagt das. In den Projektordner schreibt der Motor nie.

Für den Alltag lohnt sich ein Alias.

PowerShell (in `$PROFILE`):

```
function hub { python "$HOME/vex-hub/hub.py" @args }
```

Bash oder Zsh:

```
alias hub='python3 ~/vex-hub/hub.py'
```

`hub doctor` prüft die Einrichtung (Python, Git, Inhalts-Repo, Hooks samt dem Python, das sie aufrufen, kaputte Links). Fehlt der Hook vor Tool-Aufrufen, meldet es `Hinweis: Sperre ist ausgeschaltet`.

## Ordneraufbau

Motor (dieses Repo):

```
vex-hub/
├── hub.py          Einstiegspunkt
├── hub/            der Code
├── skills/         sync-wiki, end-session
├── template/       Vorlage für ein neues Inhalts-Repo
└── docs/agenten.md Unterschiede zwischen den Agenten
```

Inhalts-Repo (deins):

```
hub/
├── AGENTS.md      Regeln für Sessions im Hub (CLAUDE.md verweist darauf)
├── profil.md      wer du bist, Arbeitsweise, ein Satz pro Projekt
├── projects.json  Projektname zu Wiki-Seite
├── projects/      Links auf die Projektordner dieser Maschine, nicht committet
├── skills/        eigene Skills
└── wiki/          eine Seite pro Projekt oder Thema, Vorlage in _template.md
```

## Was gehört wohin

| Was | Wohin |
|---|---|
| Wer du bist, Stil, Konventionen, ein Satz pro Projekt | `profil.md` (unter 80 Zeilen, wird in jeder Session geladen) |
| Fakten, Entscheidungen, offene Punkte zu einem Projekt | `wiki/<name>.md` |
| Wie der Agent im Hub arbeiten soll | `AGENTS.md` |
| Wiederholbare Abläufe | eigener Skill unter `skills/<name>/SKILL.md` |
| Code-Details eines Projekts | im Projekt-Repo selbst |
| Passwörter, Keys, Tokens | nirgends im Hub |
| Session-Verläufe | nirgends, Git hat die Historie |

Wiki-Seiten folgen der Vorlage: Kurzfassung, Fakten, Entscheidungen mit Datum und Grund, Offen, Fallen und Gelerntes. Fakten werden ersetzt statt verlängert. Marker steuern das Cockpit: `frist:YYYY-MM-DD`, `termin:YYYY-MM-DD`, `monatlich zum N.`, `id:<name>` und `wartet:<name>`.

## Befehle

| Befehl | Zweck |
|---|---|
| `hub init` | Inhalts-Repo anlegen, Agenten anbinden |
| `hub doctor` | Einrichtung prüfen |
| `hub update` | Motor aktualisieren |
| `hub cockpit [--full]` | Fristen, offene Punkte, Wartungshinweise |
| `hub context --cwd <ordner>` | Session-Start-Kontext ausgeben |
| `hub project add <name> <pfad>` | Projekt verknüpfen |
| `hub project list` | Projekte auflisten |
| `hub link-skills` | Skills neu verlinken |

## Eine Session

1. Agent im Projektordner starten. Der Hook pullt das Inhalts-Repo (nur wenn es einen Remote hat), zeigt die Wiki-Seite des Projekts und das Cockpit. Der Kontext bleibt unter der Grenze des Agenten (Claude Code 9.500, Codex 8.000 Zeichen): Wird es mehr, schrumpft die Projektseite auf Kurzfassung und Offen, danach das Cockpit, zuletzt das Profil, und eine Zeile `(gekürzt, ...)` nennt den Pfad der ganzen Seite.
2. Arbeiten. Ein Guard sperrt `.env`, private Schlüssel und Credential-Dateien. Ein weiterer Hook merkt sich, welche Dateien im Hub geändert wurden.
3. `sync-wiki`: Der Agent schlägt vor, was dauerhaft ins Wiki gehört, und trägt es nach deinem Okay ein.
4. `end-session`: committet nur die Dateien dieser Session, pusht, meldet lose Enden. Es gibt keinen Auto-Push.

## Updates

`hub update` holt den Motor per `git pull --ff-only` und richtet die Agenten danach in einem neuen Prozess neu ein, also schon mit dem neuen Code. Dabei kommen auch Hooks zurück, die in der Konfiguration fehlen. Der Motor aktualisiert sich nie von selbst, auch nicht beim Session-Start: Er läuft als Hook mit Zugriff auf deine Dateien, und neuer Code soll erst nach deiner Prüfung dazukommen. Der Session-Start fragt höchstens einmal am Tag per `git fetch` nach und meldet, dass ein Update bereitliegt. Das Inhalts-Repo wird dagegen bei jedem Start gepullt.

Die Hooks rufen Python mit festem Pfad auf. Nach einem Python-Upgrade in einen neuen Ordner zeigen sie ins Leere oder auf das alte Python: `hub init` erneut ausführen. `hub doctor` meldet beides.

## Agenten

Claude Code ist der Referenzpfad. Codex CLI besteht denselben Einrichtungstest, hat aber eine Lücke: Es gibt dort kein eigenes Lese-Werkzeug, Dateien werden über die Shell gelesen. Die Sperre prüft deshalb bei Shell-Befehlen jedes Wort, das wie eine geschützte Datei aussieht und tatsächlich existiert, auch nach dem Einsetzen von Variablen (`$HOME`, `$env:NAME`, `%NAME%`) und unter Windows mit Git-Bash-Pfaden wie `/c/...`. Das ist Token-Prüfung und umgehbar (zum Beispiel über Skripte oder Variablen). Der Guard ist eine Sicherung gegen Versehen, kein Schutz gegen böse Absicht.

Agenten ohne Start-Hook bekommen den Kontext von Hand: `python <motor>/hub.py context --cwd <arbeitsordner>` gibt dasselbe aus (`<motor>` ist der Motor-Ordner, Standard `$HOME/vex-hub`; wo der Alias `hub` existiert, reicht `hub context --cwd <arbeitsordner>`). Die mitgelieferte `AGENTS.md` weist den Agenten mit dem vollen Aufruf an, das zu tun, wenn die Zeile `Hub-Session:` fehlt. Der Alias fehlt in der Shell des Agenten meist; die Zeile `Hub-Befehl:` im Kontext nennt deshalb den vollen Aufruf, den die Skills verwenden.

Unter Codex ist im Sandbox-Modus `workspace-write` der Ordner `.git` schreibgeschützt. Commits im Hub (aus end-session) laufen deshalb erst nach deiner Freigabe in Codex.

Die Tabelle aller Unterschiede, die Quellen und eine Anleitung zum Anschließen weiterer Agenten stehen in [docs/agenten.md](docs/agenten.md).

## Grenzen

- Nur Claude Code und Codex CLI sind angebunden.
- Der Guard erkennt Dateinamen und Muster, keine Inhalte.
- `hub project add` setzt einen Link auf den Projektordner. Unter Windows ist das eine Junction, auf anderen Systemen ein Symlink.
- Mehrere parallele Sessions im selben Hub sind möglich. Der Motor verhindert Überschneidungen nicht, die Skills fragen bei fremden Änderungen nach.
