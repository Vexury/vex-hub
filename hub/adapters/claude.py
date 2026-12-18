import json
from pathlib import Path

from hub.adapters import _hookfile
from hub.events import Event, Result
from hub.paths import HubPaths
from hub.setup import SetupError

NAME = "claude"
CONTEXT_BUDGET = 9500
INCLUDE_PROFILE = False
BEGIN = "<!-- hub:begin -->"
END = "<!-- hub:end -->"
EDIT_TOOLS = "Edit|Write|MultiEdit|NotebookEdit"
HOOKS = (
    ("SessionStart", None, "session-start"),
    ("PreToolUse", f"Read|Grep|Glob|{EDIT_TOOLS}|Bash|PowerShell", "pre-tool"),
    ("PostToolUse", f"{EDIT_TOOLS}|Bash|PowerShell", "post-tool"),
    ("PostToolUseFailure", f"{EDIT_TOOLS}|Bash|PowerShell", "post-tool"),
)
_KINDS = {"session-start": "session_start", "pre-tool": "pre_tool", "post-tool": "post_tool"}
_TOOLS = {"Read": "read", "Grep": "read", "Glob": "read", "Edit": "edit", "Write": "edit", "MultiEdit": "edit", "NotebookEdit": "edit", "Bash": "shell", "PowerShell": "shell"}


def SKILLS_DIR(home: Path) -> Path:
    return home / ".claude" / "skills"


def parse(event_name: str, payload: dict) -> Event | None:
    kind = _KINDS.get(event_name)
    if kind is None:
        return None
    event = Event(kind=kind, session_id=str(payload.get("session_id") or ""), cwd=str(payload.get("cwd") or ""), source=str(payload.get("source") or ""))
    if kind == "session_start":
        return event
    tool = _TOOLS.get(payload.get("tool_name"))
    if tool is None:
        return None
    args = payload.get("tool_input") or {}
    event.tool = tool
    if tool == "shell":
        event.command = str(args.get("command") or "")
    else:
        path = args.get("file_path") or args.get("notebook_path") or args.get("path")
        event.paths = [str(path)] if path else []
    if payload.get("tool_use_id"):
        event.tool_use_id = str(payload["tool_use_id"])
    return event


def render(event_name: str, result: Result) -> tuple[str, str, int]:
    if event_name == "session-start" and result.context:
        out = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": result.context}}
        return json.dumps(out, ensure_ascii=False), "", 0
    if event_name == "pre-tool" and result.deny:
        out = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": result.deny}}
        return json.dumps(out, ensure_ascii=False), "", 0
    return "", "", 0


def _settings_file(paths: HubPaths) -> Path:
    return paths.home / ".claude" / "settings.json"


def install(paths: HubPaths, command_prefix: str) -> list[str]:
    file = _settings_file(paths)
    groups: dict[str, list[dict]] = {}
    for event, matcher, name in HOOKS:
        group: dict = {} if matcher is None else {"matcher": matcher}
        group["hooks"] = [{"type": "command", "command": f"{command_prefix} hook claude {name}"}]
        groups[event] = [group]
    lines = []
    if _hookfile.merge_hooks(file, groups):
        lines.append(f"Claude Code: Hooks in {file.as_posix()} eingetragen")
    md = file.parent / "CLAUDE.md"
    target = paths.content.as_posix().replace(" ", "\\ ")
    block = f"{BEGIN}\n@{target}/profil.md\n{END}"
    current = md.read_text(encoding="utf-8") if md.exists() else ""
    start = current.find(BEGIN)
    end = current.find(END, start) if start >= 0 else -1
    if start >= 0 and end < 0:
        raise SetupError(f"{md.as_posix()} enthält {BEGIN} ohne {END}. Bitte die Zeile löschen oder {END} ergänzen, ich ändere die Datei nicht.")
    if start >= 0 and end >= 0:
        new = current[:start] + block + current[end + len(END):]
    elif current:
        new = current.rstrip("\n") + "\n\n" + block + "\n"
    else:
        new = block + "\n"
    if new != current:
        md.write_text(new, encoding="utf-8")
        lines.append(f"Claude Code: Profil-Import in {md.as_posix()} eingetragen")
    return lines or ["Claude Code: bereits eingerichtet"]


def config_file(paths: HubPaths) -> Path:
    return _settings_file(paths)


def installed(paths: HubPaths) -> bool:
    return "SessionStart" not in _hookfile.missing(_settings_file(paths), NAME, HOOKS)
