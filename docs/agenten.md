# Agenten: Anbindung, Unterschiede, Lücken

Stand: 2026-12-18. Die Fakten stammen aus den offiziellen Quellen unten. Die Agenten ändern sich schnell, bei Abweichungen gilt deren Doku.

## Überblick

| Fähigkeit | Claude Code | Codex CLI |
|---|---|---|
| Kontext beim Start | Hook `SessionStart`, JSON mit `additionalContext` (belegt, siehe Quellen). Budget des Motors 9.500 Zeichen bei einer Grenze von 10.000 | Hook `SessionStart`, JSON mit `additionalContext`. Lücke: Grenze von etwa 2.500 Token, der Motor hält 8.000 Zeichen ein und kürzt vorher |
| Sperre vor Tool-Aufrufen | Hook `PreToolUse` für `Read`, `Grep`, `Glob` (Feld `path`), `Edit`, `Write`, `NotebookEdit`, `Bash`, `PowerShell` (zusätzlich `MultiEdit`, in der Doku nicht belegt, siehe offene Punkte), Antwort als JSON `deny` mit Exit 0 | Hook `PreToolUse` für `Bash` und `apply_patch`, Sperre per Exit 2 mit Begründung auf stderr. Lücke: kein Lese-Werkzeug, Lesen läuft über die Shell, die Sperre greift dort über Token-Prüfung |
| Dateiliste nach Änderungen | Hooks `PostToolUse` und `PostToolUseFailure` für die Edit-Werkzeuge, `Bash` und `PowerShell` | Hook `PostToolUse` für `Bash` und `apply_patch` (ein eigenes Fehler-Ereignis gibt es nicht, `PostToolUse` läuft bei `Bash` auch nach Exit ungleich 0). Lücke: `*** Move to:` in Patches wird nicht erfasst, der Pfad aus `apply_patch` stammt nur aus der Doku |
| Profil | `profil.md` per `@`-Import in `~/.claude/CLAUDE.md` (Block zwischen `<!-- hub:begin -->` und `<!-- hub:end -->`, Leerzeichen im Pfad mit `\` davor) | `profil.md` wird beim Session-Start in den Kontext gehängt |
| Skills | Links in `~/.claude/skills/<name>` | Links in `~/.agents/skills/<name>` |
| Konfiguration | `~/.claude/settings.json` | `~/.codex/hooks.json` |

Gemeinsam: Alle Hooks rufen `python "<motor>/hub.py" hook <agent> <ereignis>` auf (Ereignisse `session-start`, `pre-tool`, `post-tool`). Der Start-Kontext beginnt mit `Hub-Session: <id>`, `Hub: <inhalts-ordner>` und `Hub-Befehl: <aufruf des motors>`; die Skills nehmen Ordner und Aufruf aus diesen Zeilen. Pfade haben Schrägstriche und stehen nur bei Leerzeichen in Anführungszeichen. Jede Ausnahme im Hook endet ohne Ausgabe mit Exit 0, einzige Ausnahme ist die gewollte Sperre.

Der Einrichtungstest `tests/test_e2e_setup.py` führt für beide Agenten `init`, `project add`, einen Session-Start und eine gesperrte `.env` über die eingetragenen Befehle aus.

## Agenten ohne Start-Hook

`python <motor>/hub.py context --cwd <arbeitsordner>` gibt den Start-Kontext (Zeilen `Hub:` und `Hub-Befehl:`, Projektseite, Profil, Cockpit) ohne Budget auf stdout aus (mit Alias `hub context --cwd <arbeitsordner>`). Die `AGENTS.md` aus der Vorlage weist den Agenten an, das auszuführen, wenn die Zeile `Hub-Session:` fehlt.

## Einen weiteren Agenten anschließen

1. Neues Modul `hub/adapters/<name>.py` mit diesem Protokoll:
   - `NAME`: Kennung, wird in `hub hook <name> <ereignis>` verwendet.
   - `INCLUDE_PROFILE`: `True`, wenn der Agent `profil.md` nicht selbst lädt, dann hängt der Session-Start es an.
   - `CONTEXT_BUDGET`: Höchstzahl Zeichen für den Start-Kontext, unter der Grenze des Agenten.
   - `HOOKS`: Tupel aus Ereignis, Matcher und Motor-Ereignis (`session-start`, `pre-tool`, `post-tool`).
   - `SKILLS_DIR(home)`: Ordner, aus dem der Agent Skills liest.
   - `parse(ereignis, payload)`: wandelt die JSON-Eingabe des Hooks in ein `hub.events.Event` (Art, Session-ID, Arbeitsordner, Werkzeugart `read`, `edit` oder `shell`, Pfade oder Befehl) oder gibt `None` zurück.
   - `render(ereignis, result)`: gibt `(stdout, stderr, exitcode)` im Format des Agenten zurück, für Kontext und für die Sperre.
   - `install(paths, command_prefix)`: trägt alle `HOOKS` ein, mit `hub.adapters._hookfile.merge_hooks`, das Fremdes stehen lässt und nichts doppelt einträgt. Rückgabe sind Meldungszeilen.
   - `config_file(paths)`: die Datei mit den Hooks, `hub doctor` prüft darin jedes Ereignis und das Python der Befehle.
   - `installed(paths)`: prüft, ob der `SessionStart`-Hook eingetragen ist. Fehlende andere Hooks meldet `hub doctor` als Hinweis, `hub update` trägt sie wieder ein.
2. In `hub/adapters/__init__.py` zu `ADAPTERS` hinzufügen und in `hub/setup.py` den Agent-Ordner in `AGENT_DIRS` ergänzen.
3. Tests nach dem Muster von `tests/test_adapter_codex.py` und einen Eintrag in `tests/test_e2e_setup.py`.

## Die Sperre abschalten

Es gibt keinen Schalter. Die Sperre ist der `PreToolUse`-Hook, und `hub/guard.py` enthält die gesperrten Muster. Zum Abschalten:

- für einen Agenten: den Eintrag unter `PreToolUse` mit `hub.py hook <agent> pre-tool` aus `~/.claude/settings.json` bzw. `~/.codex/hooks.json` löschen. Danach entfällt auch die Dateiliste der Shell-Befehle, weil sie am selben Hook hängt. Der Agent gilt weiter als eingerichtet (maßgeblich ist der `SessionStart`-Hook), `hub doctor` meldet `Hinweis: <agent>: Sperre ist ausgeschaltet`, `hub link-skills` und `hub update` arbeiten weiter.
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
- Kontext: Bei SessionStart wird Klartext auf stdout bei Exit 0 als Kontext übernommen, alternativ JSON `{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "..."}}`. Die JSON-Form ist belegt im Abschnitt "SessionStart decision control" der Hooks-Doku (Beispiel mit `hookEventName: "SessionStart"` und `additionalContext`). Grenze: `additionalContext` und Klartext sind auf 10.000 Zeichen begrenzt, der Motor hält 9.500 ein.
- Fehlgeschlagene Werkzeuge: Ereignis `PostToolUseFailure` ("After a tool call fails"), Matcher auf den Werkzeugnamen, Eingabe mit denselben `tool_name` und `tool_input` wie `PostToolUse`, dazu `error`. Der Motor behandelt es wie `post-tool`, damit Dateien eines gescheiterten Shell-Befehls in der Dateiliste landen.
- `Grep` und `Glob`: Eingabefelder `pattern` und `path` (Doku https://code.claude.com/docs/en/tools-reference, Abschnitte zu den Eingabeprüfungen). Die Sperre prüft nur `path`, Muster sind keine Pfade.
- Shell unter Windows: Feld `shell` am Hook. `"bash"` ist Standard und startet Git Bash (`sh` auf macOS und Linux). Ist Git Bash nicht installiert, wird PowerShell genommen. Mit `args` (Exec-Form) wird ohne Shell gestartet, dann muss `command` eine echte ausführbare Datei sein, keine `.cmd` oder `.bat`.
- Skills: persönlich `~/.claude/skills/<name>/SKILL.md`, Projekt `.claude/skills/<name>/SKILL.md`. Frontmatter: `name`, `description` und optionale Felder. Symlinks auf Skill-Ordner werden gefolgt. Junctions sind in der Doku nicht erwähnt, der Motor legt sie unter Windows trotzdem an, weil sie ohne Entwicklermodus funktionieren (nicht gegen Claude Code Doku belegt, siehe offene Punkte).
- Globale Anweisungen: `~/.claude/CLAUDE.md`.
- Werkzeugnamen als exakte Strings für Hook-Matcher: Doku https://code.claude.com/docs/en/tools-reference (Tabelle mit `Read`, `Edit`, `Write`, `NotebookEdit`, `Bash`, `PowerShell`). `MultiEdit` steht in keiner der gelesenen Seiten; der Motor führt es als Vorsicht im Matcher mit, ohne dass die Doku es bestätigt.
- Sperre per JSON: Beispiel in https://code.claude.com/docs/en/hooks mit `hookSpecificOutput` aus `hookEventName: "PreToolUse"`, `permissionDecision: "deny"` und `permissionDecisionReason`.
- Import: https://code.claude.com/docs/en/memory, "CLAUDE.md files can import additional files using `@path/to/import` syntax", Beispiel `@~/.claude/my-project-instructions.md`, unter Windows mit Schrägstrichen (`@C:/Users/me/docs/...`). Leerzeichen im Pfad: Abschnitt "Import additional files", "put a backslash before each space"; ohne Backslash endet der Pfad am ersten Leerzeichen, Anführungszeichen verhindern den Import ganz. Der Motor schreibt den Import in die benutzerweite `~/.claude/CLAUDE.md` mit absolutem Pfad, jedes Leerzeichen als `\ ` (zum Beispiel `@C:/Users/Jörg\ Müller/hub/profil.md`). Steht dort `<!-- hub:begin -->` ohne `<!-- hub:end -->`, bricht die Einrichtung mit Hinweis ab und ändert die Datei nicht.

### Codex CLI

Quellen: https://developers.openai.com/codex/hooks (leitet auf https://learn.chatgpt.com/docs/hooks um), https://learn.chatgpt.com/docs/build-skills, Quellcode https://github.com/openai/codex (`codex-rs/hooks/src/engine/command_runner.rs`).

- Hooks laufen unter nativem Windows: ja. Belege: die Doku nennt einen Windows-Systempfad (`%ProgramData%\OpenAI\Codex\hooks.json`) und das Feld `commandWindows`, der Quellcode hat einen eigenen `cfg(windows)`-Zweig für den Start der Hook-Befehle.
- Ort: Benutzer `$CODEX_HOME/hooks.json` (Standard `~/.codex/hooks.json`), Projekt `.codex/hooks.json` (nur vertraute Projekte), System `/etc/codex/hooks.json` bzw. `%ProgramData%\OpenAI\Codex\hooks.json`. Inline unter `[hooks]` in `config.toml` ebenfalls möglich.
- Feature-Flag: nicht nötig, Hooks sind standardmäßig an. Abschalten mit `[features] hooks = false`. `codex_hooks` ist ein veralteter Alias.
- Struktur wie bei Claude: Ereignis, Matcher-Gruppe, `hooks` mit `{"type": "command", "command": "..."}`. Optional `commandWindows` als Windows-Überschreibung.
- Stdin (JSON): `session_id`, `transcript_path`, `cwd`, `hook_event_name`, `model`. SessionStart: `source`. PreToolUse und PostToolUse: `turn_id`, `tool_name`, `tool_use_id`, `tool_input`, PostToolUse zusätzlich `tool_response`.
- apply_patch: Der Patch-Text steht in `tool_input.command` (Doku https://learn.chatgpt.com/docs/hooks: "Bash and apply_patch use `tool_input.command`"). Das Feld stammt nur aus der Doku, `schema.rs` typisiert `tool_input` als freies JSON, der Quellcode belegt den Namen nicht. Der Motor liest zusätzlich `tool_input.input` als Rückfall. Relative Pfade im Patch löst der Motor gegen `cwd` aus dem Payload auf. Erfasst werden die Zeilen `*** Add File:`, `*** Update File:` und `*** Delete File:`, das Ziel einer `*** Move to:`-Zeile wird nicht erfasst.
- Ereignisse laut Doku: `PreToolUse`, `PermissionRequest`, `PostToolUse`, `PreCompact`, `PostCompact`, `UserPromptSubmit`, `SubagentStop`, `Stop`, `PreModelRequest`, `PostModelRequest`, `Interrupt`, `SessionStart`, `SubagentStart`, `SessionEnd`. Kein eigenes Fehler-Ereignis; `PostToolUse` läuft bei `Bash` laut Doku auch nach einem Exit ungleich 0.
- Matcher: SessionStart `startup|resume|clear|compact|fork`. Werkzeuge `Bash` und `apply_patch`; `Edit` und `Write` gelten als Aliase für `apply_patch`; MCP als `mcp__<server>__<tool>`.
- Blockieren: PreToolUse mit Exit 2 und Begründung auf stderr, oder `hookSpecificOutput.permissionDecision = "deny"`. Der Motor nutzt Exit 2.
- Kontext: SessionStart-Klartext auf stdout oder `hookSpecificOutput.additionalContext` wird als Entwickler-Kontext angehängt. Standardgrenze etwa 2.500 Token (`additionalContextLimit`).
- Shell unter Windows: ohne eigene Einstellung `cmd.exe /c`, unter Unix `$SHELL -lc` bzw. `/bin/sh`. Getestet mit Codex 0.179 unter Windows: Codex nimmt das erste Wort des Befehls (bis zum ersten Leerzeichen, Anführungszeichen zählen nicht) als Programm, sucht es über `PATH` und `PATHEXT`, setzt es selbst in Anführungszeichen und hängt den Rest unverändert an. Ein Befehl, der mit `"` beginnt, scheitert deshalb immer, ohne Meldung außer `hook: SessionStart Failed`. Beginnt das erste Wort mit `cmd`, zerlegt Codex den Rest nach Shell-Regeln neu.
- Skills: Benutzer `$HOME/.agents/skills`. `~/.codex/skills` steht in der aktuellen Doku nicht mehr. Symlinks auf Skill-Ordner werden gefolgt. `SKILL.md` braucht `name` und `description`.
- Vertrauen: Codex führt Hooks erst aus, wenn der Nutzer ihnen einmal vertraut hat (`/hooks` in der Codex-Oberfläche). Das Vertrauen hängt am Hash des Hooks; ein geänderter Befehl (neuer Python-Pfad, neuer Motor-Ordner) muss erneut bestätigt werden. Nicht vertraute Hooks werden ohne Hinweis übersprungen. `codex exec --dangerously-bypass-hook-trust` überspringt die Prüfung für einen Aufruf (nur für Tests).
- Sandbox: Im Modus `workspace-write` ist `.git` auch in freigegebenen Ordnern schreibgeschützt. Commits im Hub (end-session, `project add`) brauchen deshalb eine Freigabe in Codex. Hooks selbst laufen außerhalb der Sandbox.
- Skills: Junctions auf Skill-Ordner werden gefolgt (getestet mit Codex 0.179 unter Windows).
- Globale Anweisungen: `~/.codex/AGENTS.md` (aus früherer Quellcode-Recherche, nicht erneut belegt).

### Folgen für den Motor

- Hook-Befehle nach dem kleinsten gemeinsamen Nenner: Unter Windows startet Codex mit `cmd.exe`, Claude mit Git Bash oder PowerShell. Darum Schrägstriche in Pfaden, doppelte Anführungszeichen nur bei Leerzeichen, keine Bash- oder PowerShell-Syntax, nur `python "<pfad>/hub.py" hook <agent> <ereignis>`.
- Codex unter Windows braucht keinen Ersatzweg über `hub context`, aber ein eigenes Feld `commandWindows`: Der Motor setzt dort den Python-Pfad ohne Anführungszeichen ein, bei Leerzeichen im Pfad die kurze 8.3-Form (`C:/PROGRA~1/...`), und wenn es die nicht gibt, `python` aus dem `PATH`.
- Der Motor schreibt die Codex-Hooks nach `$CODEX_HOME/hooks.json`, ohne `CODEX_HOME` nach `~/.codex/hooks.json`.
- Shell-Sperre unter Windows: Wörter mit `$env:NAME`, `%NAME%` oder `$NAME` werden vor der Prüfung eingesetzt, Git-Bash-Pfade wie `/c/Users/...` als `C:/Users/...` gelesen.

## Offene Punkte

- [ ] PowerShell als Hook-Shell bei Claude Code ohne Git Bash: Ein Befehl, der mit einem Text in Anführungszeichen beginnt (Pfad mit Leerzeichen, zum Beispiel `C:/Users/Jörg Müller`), wird dort als Ausdruck gewertet und scheitert. Getestet sind cmd und Git Bash. Ersatz bei Bedarf: dem Befehl in der Konfiguration ein `&` voranstellen.
- [ ] Claude Code: Gibt es ein Werkzeug `MultiEdit`? Die Doku nennt es nicht. Bleibt es ohne Beleg, aus dem Matcher in `hub/adapters/claude.py` entfernen.
- [ ] Folgt Claude Code Junctions für Skill-Ordner, oder braucht es Symlinks? (Codex folgt ihnen.)
- [ ] `~/.codex/AGENTS.md` als Ort der globalen Codex-Anweisungen gegen die Doku belegen.
- [ ] Feld `tool_input.command` bei `apply_patch` in einem echten Codex-Lauf bestätigen.
