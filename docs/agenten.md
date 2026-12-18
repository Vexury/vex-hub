# Agenten: Anbindung, Unterschiede, Lücken

Stand: 2026-12-18. Die Fakten stammen aus den offiziellen Quellen unten. Die Agenten ändern sich schnell, bei Abweichungen gilt deren Doku.

## Überblick

| Fähigkeit | Claude Code | Codex CLI |
|---|---|---|
| Kontext beim Start | Hook `SessionStart`, JSON mit `additionalContext` | Hook `SessionStart`, JSON mit `additionalContext`. Lücke: Grenze von etwa 2.500 Token, bei großen Cockpits wird gekürzt |
| Sperre vor Tool-Aufrufen | Hook `PreToolUse` für `Read`, `Edit`, `Write`, `NotebookEdit`, `Bash`, `PowerShell` (zusätzlich `MultiEdit`, in der Doku nicht belegt, siehe offene Punkte), Antwort als JSON `deny` mit Exit 0 | Hook `PreToolUse` für `Bash` und `apply_patch`, Sperre per Exit 2 mit Begründung auf stderr. Lücke: kein Lese-Werkzeug, Lesen läuft über die Shell, die Sperre greift dort über Token-Prüfung |
| Dateiliste nach Änderungen | Hook `PostToolUse` für die Edit-Werkzeuge, `Bash` und `PowerShell` | Hook `PostToolUse` für `Bash` und `apply_patch`. Lücke: `*** Move to:` in Patches wird nicht erfasst, der Pfad aus `apply_patch` stammt nur aus der Doku |
| Profil | `profil.md` per `@`-Import in `~/.claude/CLAUDE.md` (Block zwischen `<!-- hub:begin -->` und `<!-- hub:end -->`) | `profil.md` wird beim Session-Start in den Kontext gehängt |
| Skills | Links in `~/.claude/skills/<name>` | Links in `~/.agents/skills/<name>` |
| Konfiguration | `~/.claude/settings.json` | `~/.codex/hooks.json` |

Gemeinsam: Alle Hooks rufen `python "<motor>/hub.py" hook <agent> <ereignis>` auf (Ereignisse `session-start`, `pre-tool`, `post-tool`). Pfade haben Schrägstriche und stehen nur bei Leerzeichen in Anführungszeichen. Jede Ausnahme im Hook endet ohne Ausgabe mit Exit 0, einzige Ausnahme ist die gewollte Sperre.

Der Einrichtungstest `tests/test_e2e_setup.py` führt für beide Agenten `init`, `project add`, einen Session-Start und eine gesperrte `.env` über die eingetragenen Befehle aus.

## Agenten ohne Start-Hook

`python <motor>/hub.py context --cwd <arbeitsordner>` gibt den Start-Kontext (Cockpit, Projektseite, Profil) auf stdout aus (mit Alias `hub context --cwd <arbeitsordner>`). Die `AGENTS.md` aus der Vorlage weist den Agenten an, das auszuführen, wenn die Zeile `Hub-Session:` fehlt.

## Einen weiteren Agenten anschließen

1. Neues Modul `hub/adapters/<name>.py` mit diesem Protokoll:
   - `NAME`: Kennung, wird in `hub hook <name> <ereignis>` verwendet.
   - `INCLUDE_PROFILE`: `True`, wenn der Agent `profil.md` nicht selbst lädt, dann hängt der Session-Start es an.
   - `SKILLS_DIR(home)`: Ordner, aus dem der Agent Skills liest.
   - `parse(ereignis, payload)`: wandelt die JSON-Eingabe des Hooks in ein `hub.events.Event` (Art, Session-ID, Arbeitsordner, Werkzeugart `read`, `edit` oder `shell`, Pfade oder Befehl) oder gibt `None` zurück.
   - `render(ereignis, result)`: gibt `(stdout, stderr, exitcode)` im Format des Agenten zurück, für Kontext und für die Sperre.
   - `install(paths, command_prefix)`: trägt die drei Hooks ein, mit `hub.adapters._hookfile.merge_hooks`, das Fremdes stehen lässt und nichts doppelt einträgt. Rückgabe sind Meldungszeilen.
   - `installed(paths)`: prüft, ob alle drei Hooks eingetragen sind.
2. In `hub/adapters/__init__.py` zu `ADAPTERS` hinzufügen und in `hub/setup.py` den Agent-Ordner in `AGENT_DIRS` ergänzen.
3. Tests nach dem Muster von `tests/test_adapter_codex.py` und einen Eintrag in `tests/test_e2e_setup.py`.

## Die Sperre abschalten

Es gibt keinen Schalter. Die Sperre ist der `PreToolUse`-Hook, und `hub/guard.py` enthält die gesperrten Muster. Zum Abschalten:

- für einen Agenten: den Eintrag unter `PreToolUse` mit `hub.py hook <agent> pre-tool` aus `~/.claude/settings.json` bzw. `~/.codex/hooks.json` löschen. Danach entfällt auch die Dateiliste der Shell-Befehle, weil sie am selben Hook hängt.
- Achtung: `hub init` und `hub update` tragen den Eintrag wieder ein. Wer ihn dauerhaft nicht will, muss ihn nach jedem Lauf entfernen.
- für einzelne Dateien: Muster in `PATTERNS` in `hub/guard.py` ändern. Die Datei gehört zum Motor, `hub update` kann die Änderung bei Konflikten blockieren.

Vorlagen wie `.env.example`, `.env.sample` und `.env.template` sind ohnehin freigegeben.

## Quellen und Fakten

### Claude Code

Quellen: https://code.claude.com/docs/en/hooks, https://code.claude.com/docs/en/skills, https://code.claude.com/docs/en/tools-reference, https://code.claude.com/docs/en/memory

- Hook-Konfiguration: `~/.claude/settings.json` (alle Projekte), `.claude/settings.json` (Projekt), `.claude/settings.local.json` (Projekt, nicht eingecheckt).
- Struktur: `{"hooks": {"<Ereignis>": [{"matcher": "...", "hooks": [{"type": "command", "command": "..."}]}]}}`.
- Stdin (JSON) bei allen Ereignissen: `session_id`, `transcript_path`, `cwd`, `permission_mode`, `hook_event_name`. PreToolUse und PostToolUse zusätzlich `tool_name`, `tool_input`, `tool_use_id`. SessionStart zusätzlich `source` (`startup`, `resume`, `clear`, `compact`, `fork`) und `model`.
- Werkzeugnamen: `Bash`, `Edit`, `Write`, `NotebookEdit`, `PowerShell`, MCP als `mcp__<server>__<tool>`. Matcher sind Regex wie `Edit|Write`.
- Blockieren: PreToolUse mit Exit 2 blockiert den Aufruf, stderr geht an Claude. Der Motor nutzt stattdessen JSON mit `hookSpecificOutput.permissionDecision: "deny"` und Exit 0 (Beispiel in der Hooks-Doku). Unter Windows ohne Git Bash gilt: Exit 2 blockiert, Exit 0 lässt durch, jeder andere Code zählt als Fehler. Der Motor liefert nur 0 und 2.
- Kontext: Bei SessionStart wird Klartext auf stdout bei Exit 0 als Kontext übernommen, alternativ JSON `{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "..."}}`. Die JSON-Form ist aus dem PostToolUse-Beispiel abgeleitet, nicht wörtlich belegt, der Einrichtungstest prüft nur die Ausgabe des Motors. Grenze 10.000 Zeichen.
- Shell unter Windows: Feld `shell` am Hook. `"bash"` ist Standard und startet Git Bash (`sh` auf macOS und Linux). Ist Git Bash nicht installiert, wird PowerShell genommen. Mit `args` (Exec-Form) wird ohne Shell gestartet, dann muss `command` eine echte ausführbare Datei sein, keine `.cmd` oder `.bat`.
- Skills: persönlich `~/.claude/skills/<name>/SKILL.md`, Projekt `.claude/skills/<name>/SKILL.md`. Frontmatter: `name`, `description` und optionale Felder. Symlinks auf Skill-Ordner werden gefolgt. Junctions sind in der Doku nicht erwähnt, der Motor legt sie unter Windows trotzdem an, weil sie ohne Entwicklermodus funktionieren (nicht gegen Claude Code Doku belegt, siehe offene Punkte).
- Globale Anweisungen: `~/.claude/CLAUDE.md`.
- Werkzeugnamen als exakte Strings für Hook-Matcher: Doku https://code.claude.com/docs/en/tools-reference (Tabelle mit `Read`, `Edit`, `Write`, `NotebookEdit`, `Bash`, `PowerShell`). `MultiEdit` steht in keiner der gelesenen Seiten; der Motor führt es als Vorsicht im Matcher mit, ohne dass die Doku es bestätigt.
- Sperre per JSON: Beispiel in https://code.claude.com/docs/en/hooks mit `hookSpecificOutput` aus `hookEventName: "PreToolUse"`, `permissionDecision: "deny"` und `permissionDecisionReason`.
- Import: https://code.claude.com/docs/en/memory, "CLAUDE.md files can import additional files using `@path/to/import` syntax", Beispiel `@~/.claude/my-project-instructions.md`, unter Windows mit Schrägstrichen (`@C:/Users/me/docs/...`). Der Motor schreibt den Import in die benutzerweite `~/.claude/CLAUDE.md` mit absolutem Pfad.

### Codex CLI

Quellen: https://developers.openai.com/codex/hooks (leitet auf https://learn.chatgpt.com/docs/hooks um), https://learn.chatgpt.com/docs/build-skills, Quellcode https://github.com/openai/codex (`codex-rs/hooks/src/engine/command_runner.rs`).

- Hooks laufen unter nativem Windows: ja. Belege: die Doku nennt einen Windows-Systempfad (`%ProgramData%\OpenAI\Codex\hooks.json`) und das Feld `commandWindows`, der Quellcode hat einen eigenen `cfg(windows)`-Zweig für den Start der Hook-Befehle.
- Ort: Benutzer `$CODEX_HOME/hooks.json` (Standard `~/.codex/hooks.json`), Projekt `.codex/hooks.json` (nur vertraute Projekte), System `/etc/codex/hooks.json` bzw. `%ProgramData%\OpenAI\Codex\hooks.json`. Inline unter `[hooks]` in `config.toml` ebenfalls möglich.
- Feature-Flag: nicht nötig, Hooks sind standardmäßig an. Abschalten mit `[features] hooks = false`. `codex_hooks` ist ein veralteter Alias.
- Struktur wie bei Claude: Ereignis, Matcher-Gruppe, `hooks` mit `{"type": "command", "command": "..."}`. Optional `commandWindows` als Windows-Überschreibung.
- Stdin (JSON): `session_id`, `transcript_path`, `cwd`, `hook_event_name`, `model`. SessionStart: `source`. PreToolUse und PostToolUse: `turn_id`, `tool_name`, `tool_use_id`, `tool_input`, PostToolUse zusätzlich `tool_response`.
- apply_patch: Der Patch-Text steht in `tool_input.command` (Doku https://learn.chatgpt.com/docs/hooks: "Bash and apply_patch use `tool_input.command`"). Das Feld stammt nur aus der Doku, `schema.rs` typisiert `tool_input` als freies JSON, der Quellcode belegt den Namen nicht. Der Motor liest zusätzlich `tool_input.input` als Rückfall. Relative Pfade im Patch löst der Motor gegen `cwd` aus dem Payload auf. Erfasst werden die Zeilen `*** Add File:`, `*** Update File:` und `*** Delete File:`, das Ziel einer `*** Move to:`-Zeile wird nicht erfasst.
- Matcher: SessionStart `startup|resume|clear|compact|fork`. Werkzeuge `Bash` und `apply_patch`; `Edit` und `Write` gelten als Aliase für `apply_patch`; MCP als `mcp__<server>__<tool>`.
- Blockieren: PreToolUse mit Exit 2 und Begründung auf stderr, oder `hookSpecificOutput.permissionDecision = "deny"`. Der Motor nutzt Exit 2.
- Kontext: SessionStart-Klartext auf stdout oder `hookSpecificOutput.additionalContext` wird als Entwickler-Kontext angehängt. Standardgrenze etwa 2.500 Token (`additionalContextLimit`).
- Shell unter Windows: ohne eigene Einstellung `cmd.exe /C` (Programm aus `COMSPEC`), unter Unix `$SHELL -lc` bzw. `/bin/sh`. Die Befehlszeile wird roh in Anführungszeichen übergeben. Der Quellcode kennt außerdem eine konfigurierbare Shell (`CommandShell`) mit PowerShell-Sonderbehandlung; wo sie gesetzt wird, ist nicht geprüft.
- Skills: Benutzer `$HOME/.agents/skills`. `~/.codex/skills` steht in der aktuellen Doku nicht mehr. Symlinks auf Skill-Ordner werden gefolgt. `SKILL.md` braucht `name` und `description`.
- Globale Anweisungen: `~/.codex/AGENTS.md` (aus früherer Quellcode-Recherche, nicht erneut belegt).

### Folgen für den Motor

- Hook-Befehle nach dem kleinsten gemeinsamen Nenner: Unter Windows startet Codex mit `cmd.exe`, Claude mit Git Bash oder PowerShell. Darum Schrägstriche in Pfaden, doppelte Anführungszeichen nur bei Leerzeichen, keine Bash- oder PowerShell-Syntax, nur `python "<pfad>/hub.py" hook <agent> <ereignis>`.
- Codex unter Windows braucht keinen Ersatzweg über `hub context`.

## Offene Punkte

- [ ] PowerShell als Hook-Shell bei Claude Code ohne Git Bash: Ein Befehl, der mit einem Text in Anführungszeichen beginnt (Pfad mit Leerzeichen, zum Beispiel `C:/Users/Jörg Müller`), wird dort als Ausdruck gewertet und scheitert. Getestet sind cmd und Git Bash. Ersatz bei Bedarf: dem Befehl in der Konfiguration ein `&` voranstellen.
- [ ] Schreibt Codex Befehle mit Leerzeichen im Pfad korrekt an `cmd.exe` durch (die Befehlszeile wird in Anführungszeichen umschlossen)? Mit echtem Codex-Lauf prüfen, der Einrichtungstest startet die Befehle nur über `shell=True`.
- [ ] Claude Code: Gibt es ein Werkzeug `MultiEdit`? Die Doku nennt es nicht. Bleibt es ohne Beleg, aus dem Matcher in `hub/adapters/claude.py` entfernen.
- [ ] Exakte SessionStart-JSON-Form von Claude Code gegen den vollständigen Doku-Abschnitt prüfen.
- [ ] Werden Junctions für Skill-Ordner von Claude Code und Codex gefolgt, oder braucht es Symlinks?
- [ ] `~/.codex/AGENTS.md` als Ort der globalen Codex-Anweisungen gegen die Doku belegen.
- [ ] Feld `tool_input.command` bei `apply_patch` in einem echten Codex-Lauf bestätigen.
