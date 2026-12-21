import json
import os
import re
import sys
from pathlib import Path

from hub.adapters import _hookfile
from hub.events import Event, Result
from hub.paths import HubPaths

NAME = "codex"
CONTEXT_BUDGET = 8000
INCLUDE_PROFILE = True
TOOLS = "Bash|apply_patch"
HOOKS = (
    ("SessionStart", None, "session-start"),
    ("PreToolUse", TOOLS, "pre-tool"),
    ("PostToolUse", TOOLS, "post-tool"),
)
_KINDS = {"session-start": "session_start", "pre-tool": "pre_tool", "post-tool": "post_tool"}
_PATCH_FILE = re.compile(r"^\*\*\* (?:Update|Add|Delete) File: (.+?)\s*$", re.M)


def SKILLS_DIR(home: Path) -> Path:
    return home / ".agents" / "skills"


def parse(event_name: str, payload: dict) -> Event | None:
    kind = _KINDS.get(event_name)
    if kind is None:
        return None
    event = Event(kind=kind, session_id=str(payload.get("session_id") or ""), cwd=str(payload.get("cwd") or ""), source=str(payload.get("source") or ""))
    if kind == "session_start":
        return event
    args = payload.get("tool_input")
    args = args if isinstance(args, dict) else {}
    name = payload.get("tool_name")
    if name == "Bash":
        command = args.get("command") or ""
        event.tool = "shell"
        event.command = " ".join(str(c) for c in command) if isinstance(command, list) else str(command)
    elif name == "apply_patch":
        patch = args.get("command") or args.get("input") or ""
        event.tool = "edit"
        event.paths = _PATCH_FILE.findall(patch) if isinstance(patch, str) else []
    if payload.get("tool_use_id"):
        event.tool_use_id = str(payload["tool_use_id"])
    return event


def render(event_name: str, result: Result) -> tuple[str, str, int]:
    if event_name == "session-start" and result.context:
        out = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": result.context}}
        return json.dumps(out, ensure_ascii=False), "", 0
    if event_name == "pre-tool" and result.deny:
        return "", result.deny, 2
    return "", "", 0


def _hooks_file(paths: HubPaths) -> Path:
    home = os.environ.get("CODEX_HOME")
    return (Path(home) if home else paths.home / ".codex") / "hooks.json"


def _short_path(path: str) -> str | None:
    if sys.platform != "win32":
        return None
    import ctypes

    buf = ctypes.create_unicode_buffer(1024)
    if not ctypes.windll.kernel32.GetShortPathNameW(path, buf, len(buf)):
        return None
    short = buf.value.replace("\\", "/")
    return short if " " not in short else None


def windows_command(command: str) -> str:
    exe = _hookfile.interpreter(command)
    stripped = command.strip()
    rest = stripped[len(exe) + 2:] if stripped.startswith('"') else stripped[len(exe):]
    if " " in exe:
        exe = _short_path(exe) or "python"
    return exe + rest


def install(paths: HubPaths, command_prefix: str) -> list[str]:
    file = _hooks_file(paths)
    groups: dict[str, list[dict]] = {}
    for event, matcher, name in HOOKS:
        group: dict = {} if matcher is None else {"matcher": matcher}
        command = f"{command_prefix} hook codex {name}"
        hook = {"type": "command", "command": command}
        if windows_command(command) != command:
            hook["commandWindows"] = windows_command(command)
        group["hooks"] = [hook]
        groups[event] = [group]
    if _hookfile.merge_hooks(file, groups):
        return [f"Codex: Hooks in {file.as_posix()} eingetragen"]
    return ["Codex: bereits eingerichtet"]


def config_file(paths: HubPaths) -> Path:
    return _hooks_file(paths)


def installed(paths: HubPaths) -> bool:
    return "SessionStart" not in _hookfile.missing(_hooks_file(paths), NAME, HOOKS)
