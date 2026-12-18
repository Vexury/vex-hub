# Agenten-Fakten (Entwurf)

Stand: 2026-12-18. Entwurf aus den offiziellen Quellen. Vor Task 7 und 8 erneut gegen die Doku prüfen, die Agenten ändern sich schnell.

## Claude Code

Quellen: https://code.claude.com/docs/en/hooks, https://code.claude.com/docs/en/skills

- Hook-Konfiguration: `~/.claude/settings.json` (alle Projekte), `.claude/settings.json` (Projekt), `.claude/settings.local.json` (Projekt, nicht eingecheckt).
- Struktur: `{"hooks": {"<Ereignis>": [{"matcher": "...", "hooks": [{"type": "command", "command": "..."}]}]}}`.
- Stdin (JSON) bei allen Ereignissen: `session_id`, `transcript_path`, `cwd`, `permission_mode`, `hook_event_name`. PreToolUse und PostToolUse zusätzlich `tool_name`, `tool_input`, `tool_use_id`. SessionStart zusätzlich `source` (`startup`, `resume`, `clear`, `compact`, `fork`) und `model`.
- Werkzeugnamen: `Bash`, `Edit`, `Write`, `NotebookEdit`, `PowerShell`, MCP als `mcp__<server>__<tool>`. Matcher sind Regex wie `Edit|Write`.
- Blockieren: PreToolUse mit Exit 2 blockiert den Aufruf, stderr geht an Claude. Unter Windows ohne Git Bash zählt jeder andere Exit-Code außer 0 und 2 als Fehler.
- Kontext: Bei SessionStart wird Klartext auf stdout bei Exit 0 als Kontext übernommen. Alternativ JSON `{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "..."}}` (Form für SessionStart aus dem PostToolUse-Beispiel abgeleitet, nicht wörtlich belegt). Grenze 10.000 Zeichen.
- Shell unter Windows: Feld `shell` am Hook. `"bash"` ist Standard und startet Git Bash (`sh` auf macOS und Linux). Ist Git Bash nicht installiert, wird PowerShell genommen. Mit `args` (Exec-Form) wird ohne Shell gestartet, dann muss `command` eine echte ausführbare Datei sein, keine `.cmd` oder `.bat`.
- Skills: persönlich `~/.claude/skills/<name>/SKILL.md`, Projekt `.claude/skills/<name>/SKILL.md`. Frontmatter: `name`, `description` (empfohlen) und optionale Felder. Symlinks auf Skill-Ordner werden gefolgt. Junctions sind in der Doku nicht erwähnt.
- Globale Anweisungen: `~/.claude/CLAUDE.md`.

## Codex CLI

Quellen: https://developers.openai.com/codex/hooks (leitet auf https://learn.chatgpt.com/docs/hooks um), https://learn.chatgpt.com/docs/build-skills, Quellcode https://github.com/openai/codex (`codex-rs/hooks/src/engine/command_runner.rs`).

- Hooks laufen unter nativem Windows: ja. Belege: die Doku nennt einen Windows-Systempfad (`%ProgramData%\OpenAI\Codex\hooks.json`) und das Feld `commandWindows`, der Quellcode hat einen eigenen `cfg(windows)`-Zweig für den Start der Hook-Befehle.
- Ort: Benutzer `$CODEX_HOME/hooks.json` (Standard `~/.codex/hooks.json`), Projekt `.codex/hooks.json` (nur vertraute Projekte), System `/etc/codex/hooks.json` bzw. `%ProgramData%\OpenAI\Codex\hooks.json`. Inline unter `[hooks]` in `config.toml` ebenfalls möglich.
- Feature-Flag: nicht nötig, Hooks sind standardmäßig an. Abschalten mit `[features] hooks = false`. `codex_hooks` ist ein veralteter Alias.
- Struktur wie bei Claude: Ereignis, Matcher-Gruppe, `hooks` mit `{"type": "command", "command": "..."}`. Optional `commandWindows` als Windows-Überschreibung.
- Stdin (JSON): `session_id`, `transcript_path`, `cwd`, `hook_event_name`, `model`. SessionStart: `source`. PreToolUse und PostToolUse: `turn_id`, `tool_name`, `tool_use_id`, `tool_input`, PostToolUse zusätzlich `tool_response`.
- apply_patch: Der Patch-Text steht in `tool_input.command` (Doku https://learn.chatgpt.com/docs/hooks: "Bash and apply_patch use `tool_input.command`"). `schema.rs` typisiert `tool_input` nur als freies JSON, der Quellcode belegt den Feldnamen nicht. Der Motor liest zusätzlich `tool_input.input` als Rückfall. Relative Pfade im Patch löst der Motor gegen `cwd` aus dem Payload auf.
- Matcher: SessionStart `startup|resume|clear|compact|fork`. Werkzeuge `Bash` und `apply_patch`; `Edit` und `Write` gelten als Aliase für `apply_patch`; MCP als `mcp__<server>__<tool>`.
- Blockieren: PreToolUse mit Exit 2 und Begründung auf stderr, oder `hookSpecificOutput.permissionDecision = "deny"`.
- Kontext: SessionStart-Klartext auf stdout oder `hookSpecificOutput.additionalContext` wird als Entwickler-Kontext angehängt. Standardgrenze etwa 2.500 Token (`additionalContextLimit`).
- Shell unter Windows: ohne eigene Einstellung `cmd.exe /C` (Programm aus `COMSPEC`), unter Unix `$SHELL -lc` bzw. `/bin/sh`. Die Befehlszeile wird roh in Anführungszeichen übergeben. Der Quellcode kennt außerdem eine konfigurierbare Shell (`CommandShell`) mit PowerShell-Sonderbehandlung; wo sie gesetzt wird, ist nicht geprüft.
- Skills: Benutzer `$HOME/.agents/skills`. `~/.codex/skills` steht in der aktuellen Doku nicht mehr (nach früherer Quellcode-Recherche veraltet). Symlinks auf Skill-Ordner werden gefolgt. `SKILL.md` braucht `name` und `description`.
- Globale Anweisungen: `~/.codex/AGENTS.md` (aus früherer Quellcode-Recherche, in dieser Runde nicht erneut belegt).

## Folgen für den Motor

- Hook-Befehle nach dem kleinsten gemeinsamen Nenner schreiben: Unter Windows startet Codex mit `cmd.exe`, Claude mit Git Bash oder PowerShell. Pfade mit Schrägstrichen und in doppelten Anführungszeichen, keine Bash- oder PowerShell-Syntax, nur `python "<pfad>/hub.py" hook <ereignis>`.
- Kein Ersatzweg über `hub context` für Codex unter Windows nötig.

## Offene Punkte

- [ ] `~/.codex/AGENTS.md` als Ort der globalen Codex-Anweisungen gegen die Doku belegen.
- [ ] Schreibt Codex Hook-Befehle mit Leerzeichen im Pfad korrekt an `cmd.exe` durch (die Befehlszeile wird in Anführungszeichen umschlossen)? In Task 8 mit echtem Lauf prüfen.
- [ ] Gilt bei Claude Code unter Windows ohne Git Bash dieselbe Befehlszeile (PowerShell)? Python-Aufruf mit Anführungszeichen dort testen.
- [ ] Exakte SessionStart-JSON-Form von Claude Code gegen den vollständigen Doku-Abschnitt prüfen (hier abgeleitet).
- [ ] Wird eine Junction für Skill-Ordner von Claude Code und Codex gefolgt, oder braucht es Symlinks?
- [ ] Hook-Befehl mit Leerzeichen im Pfad (zum Beispiel `C:/Users/Jörg Müller`) unter Windows PowerShell: ein führender Text in Anführungszeichen wird dort als Ausdruck gewertet, der Befehl scheitert. Der Motor setzt Anführungszeichen nur bei Leerzeichen, getestet sind cmd und Git Bash; PowerShell nur für Pfade ohne Leerzeichen. Ersatz bei Bedarf: Aufruf mit `&` voranstellen.
