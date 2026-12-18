import json
from pathlib import Path

from hub.events import Event, Result
from hub.paths import HubPaths
from hub.setup import SetupError

NAME = "claude"
INCLUDE_PROFILE = False
BEGIN = "<!-- hub:begin -->"
END = "<!-- hub:end -->"
EDIT_TOOLS = "Edit|Write|MultiEdit|NotebookEdit"
HOOKS = (
    ("SessionStart", None, "session-start"),
    ("PreToolUse", f"Read|{EDIT_TOOLS}|Bash|PowerShell", "pre-tool"),
    ("PostToolUse", f"{EDIT_TOOLS}|Bash|PowerShell", "post-tool"),
)
_KINDS = {"session-start": "session_start", "pre-tool": "pre_tool", "post-tool": "post_tool"}
_TOOLS = {"Read": "read", "Edit": "edit", "Write": "edit", "MultiEdit": "edit", "NotebookEdit": "edit", "Bash": "shell", "PowerShell": "shell"}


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
        path = args.get("file_path") or args.get("notebook_path")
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


def _ours(command: object) -> bool:
    return isinstance(command, str) and ("hub.py hook " in command or 'hub.py" hook ' in command)


def _load(file: Path) -> dict:
    if not file.exists():
        return {}
    try:
        data = json.loads(file.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise SetupError(f"{file.as_posix()} ist kein gültiges JSON ({exc}). Bitte reparieren, ich ändere die Datei nicht.") from exc
    if not isinstance(data, dict):
        raise SetupError(f"{file.as_posix()} enthält kein JSON-Objekt. Bitte reparieren, ich ändere die Datei nicht.")
    return data


def install(paths: HubPaths, command_prefix: str) -> list[str]:
    file = _settings_file(paths)
    data = _load(file)
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise SetupError(f"{file.as_posix()}: \"hooks\" ist kein Objekt. Bitte reparieren, ich ändere die Datei nicht.")
    for event, groups in list(hooks.items()):
        if not isinstance(groups, list):
            continue
        kept = []
        for group in groups:
            if isinstance(group, dict) and isinstance(group.get("hooks"), list):
                inner = [h for h in group["hooks"] if not (isinstance(h, dict) and _ours(h.get("command")))]
                if not inner:
                    continue
                group = {**group, "hooks": inner}
            kept.append(group)
        hooks[event] = kept
    for event, matcher, name in HOOKS:
        group: dict = {} if matcher is None else {"matcher": matcher}
        group["hooks"] = [{"type": "command", "command": f"{command_prefix} hook claude {name}"}]
        hooks.setdefault(event, [])
        if not isinstance(hooks[event], list):
            hooks[event] = []
        hooks[event].append(group)
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    lines = []
    old = file.read_text(encoding="utf-8-sig") if file.exists() else None
    if old != text:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        lines.append(f"Claude Code: Hooks in {file.as_posix()} eingetragen")
    md = file.parent / "CLAUDE.md"
    block = f"{BEGIN}\n@{paths.content.as_posix()}/profil.md\n{END}"
    current = md.read_text(encoding="utf-8") if md.exists() else ""
    start = current.find(BEGIN)
    end = current.find(END, start) if start >= 0 else -1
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


def installed(paths: HubPaths) -> bool:
    try:
        data = _load(_settings_file(paths))
    except SetupError:
        return False
    commands = [
        h.get("command", "")
        for groups in (data.get("hooks") or {}).values() if isinstance(groups, list)
        for g in groups if isinstance(g, dict)
        for h in g.get("hooks", []) if isinstance(h, dict)
    ]
    return all(any(isinstance(c, str) and f"hook claude {name}" in c and _ours(c) for c in commands) for _, _, name in HOOKS)
