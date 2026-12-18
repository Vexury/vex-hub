import json
from pathlib import Path

from hub.setup import SetupError


def ours(command: object) -> bool:
    return isinstance(command, str) and ("hub.py hook " in command or 'hub.py" hook ' in command)


def load(file: Path) -> dict:
    if not file.exists():
        return {}
    try:
        data = json.loads(file.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise SetupError(f"{file.as_posix()} ist kein gültiges JSON ({exc}). Bitte reparieren, ich ändere die Datei nicht.") from exc
    if not isinstance(data, dict):
        raise SetupError(f"{file.as_posix()} enthält kein JSON-Objekt. Bitte reparieren, ich ändere die Datei nicht.")
    return data


def merge_hooks(file: Path, groups: dict[str, list[dict]]) -> bool:
    data = load(file)
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise SetupError(f"{file.as_posix()}: \"hooks\" ist kein Objekt. Bitte reparieren, ich ändere die Datei nicht.")
    for event, existing in list(hooks.items()):
        if not isinstance(existing, list):
            continue
        kept = []
        for group in existing:
            if isinstance(group, dict) and isinstance(group.get("hooks"), list):
                inner = [h for h in group["hooks"] if not (isinstance(h, dict) and ours(h.get("command")))]
                if len(inner) != len(group["hooks"]):
                    if not inner:
                        continue
                    group = {**group, "hooks": inner}
            kept.append(group)
        hooks[event] = kept
    for event, new_groups in groups.items():
        if not isinstance(hooks.get(event), list):
            hooks[event] = []
        hooks[event].extend(new_groups)
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    old = file.read_text(encoding="utf-8-sig") if file.exists() else None
    if old == text:
        return False
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    return True


def has_commands(file: Path, needles: list[str]) -> bool:
    try:
        hooks = load(file).get("hooks")
        if not isinstance(hooks, dict):
            return False
        commands = []
        for groups in hooks.values():
            if not isinstance(groups, list):
                continue
            for group in groups:
                inner = group.get("hooks") if isinstance(group, dict) else None
                if not isinstance(inner, list):
                    continue
                commands.extend(h["command"] for h in inner if isinstance(h, dict) and isinstance(h.get("command"), str))
        return all(any(n in c and ours(c) for c in commands) for n in needles)
    except (SetupError, OSError):
        return False


def our_commands(file: Path) -> dict[str, list[str]]:
    try:
        hooks = load(file).get("hooks")
    except (SetupError, OSError):
        return {}
    if not isinstance(hooks, dict):
        return {}
    out: dict[str, list[str]] = {}
    for event, groups in hooks.items():
        if not isinstance(groups, list):
            continue
        for group in groups:
            inner = group.get("hooks") if isinstance(group, dict) else None
            if isinstance(inner, list):
                out.setdefault(event, []).extend(h["command"] for h in inner if isinstance(h, dict) and ours(h.get("command")))
    return out


def missing(file: Path, agent: str, hooks) -> list[str]:
    commands = our_commands(file)
    return [event for event, _, name in hooks if not any(f"hook {agent} {name}" in c for c in commands.get(event, []))]


def prefix_of(command: str) -> str:
    for marker in ('hub.py" hook ', "hub.py hook "):
        if marker in command:
            return command[:command.index(marker) + len(marker) - len(" hook ")].strip()
    return command.strip()


def interpreter(command: str) -> str:
    command = command.strip()
    if command.startswith("& "):
        command = command[2:].lstrip()
    if command.startswith('"'):
        end = command.find('"', 1)
        return command[1:end] if end > 0 else command[1:]
    return command.split(" ", 1)[0]
