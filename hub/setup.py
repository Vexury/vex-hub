import os
import shutil
import subprocess
import sys
from pathlib import Path

from hub import gitrun, links, skills
from hub.paths import HubPaths, save_config


class SetupError(Exception):
    pass


def _quote(part: str) -> str:
    return f'"{part}"' if any(c.isspace() for c in part) else part


def command_prefix(paths: HubPaths) -> str:
    return " ".join(_quote(p) for p in (Path(sys.executable).as_posix(), (paths.engine / "hub.py").as_posix()))


def _adapters():
    from hub.adapters import ADAPTERS

    return ADAPTERS


AGENT_DIRS = {"claude": ".claude", "codex": ".codex"}
RULE_FILES = ("AGENTS.md", "CLAUDE.md", "wiki/_template.md")


def _template(paths: HubPaths) -> Path:
    return paths.engine / "template"


def _require_git() -> None:
    if shutil.which("git") is None:
        raise SetupError("git wurde nicht gefunden. Bitte Git installieren (https://git-scm.com) und init erneut ausführen.")


def _detect_agents(paths: HubPaths) -> list[str]:
    return [name for name in _adapters() if (paths.home / AGENT_DIRS[name]).is_dir()]


def _resolve_agents(paths: HubPaths, agents: list[str] | None) -> list[str]:
    if not agents:
        found = _detect_agents(paths)
        if not found:
            raise SetupError("Kein Agent gefunden (~/.claude oder ~/.codex fehlt). Mit --agents claude,codex angeben.")
        return found
    unknown = [a for a in agents if a not in _adapters()]
    if unknown:
        raise SetupError(f"Unbekannter Agent: {', '.join(unknown)}. Möglich sind: {', '.join(_adapters())}.")
    return list(dict.fromkeys(agents))


def _copy_template(paths: HubPaths) -> list[str]:
    root = _template(paths)
    if not root.is_dir():
        raise SetupError(f"Vorlage fehlt: {root.as_posix()}")
    copied = []
    for src in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = src.relative_to(root)
        dst = paths.content / rel
        if dst.exists():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied.append(rel.as_posix())
    return copied


def _initial_commit(content: Path, files: list[str]) -> list[str]:
    if not files:
        return []
    added = gitrun.git(["add", "--", *files], content, timeout=60)
    if added is not None and added.returncode == 0:
        done = gitrun.git(["commit", "-q", "-m", "Hub angelegt"], content, timeout=60)
        if done is not None and done.returncode == 0:
            return ["Erster Commit \"Hub angelegt\" mit den Vorlagendateien"]
    repo = content.as_posix()
    return [
        "Hinweis: Erster Commit nicht möglich, vermutlich fehlt die Git-Identität. Nachholen mit:",
        '  git config --global user.name "Dein Name"',
        '  git config --global user.email "du@example.com"',
        f'  git -C "{repo}" add {" ".join(files)}',
        f'  git -C "{repo}" commit -m "Hub angelegt"',
    ]


def _git_init(content: Path) -> list[str]:
    if (content / ".git").exists():
        return []
    try:
        result = subprocess.run(["git", "-C", str(content), "init", "-q"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SetupError(f"git init fehlgeschlagen: {exc}") from exc
    if result.returncode != 0:
        raise SetupError(f"git init fehlgeschlagen: {result.stderr.strip()}")
    gitrun.git(["symbolic-ref", "HEAD", "refs/heads/main"], content, timeout=30)
    return ["Git-Repo angelegt (Branch main)"]


def _install_agent(paths: HubPaths, name: str, prefix: str) -> list[str]:
    adapter = _adapters()[name]
    return [*adapter.install(paths, prefix), *skills.link_all(paths, adapter.SKILLS_DIR(paths.home))]


def init(paths: HubPaths, agents: list[str] | None = None) -> list[str]:
    chosen = _resolve_agents(paths, agents)
    _require_git()
    paths.content.mkdir(parents=True, exist_ok=True)
    lines = [f"Inhalts-Ordner: {paths.content.as_posix()}"]
    copied = _copy_template(paths)
    lines += [f"{rel} angelegt" for rel in copied]
    created = _git_init(paths.content)
    lines += created
    if created:
        lines += _initial_commit(paths.content, copied)
    save_config(paths)
    prefix = command_prefix(paths)
    for name in chosen:
        lines += _install_agent(paths, name, prefix)
    lines += [
        "Nächste Schritte:",
        f"- Projekt verknüpfen: {prefix} project add <name> <pfad>",
        f'- Für den Hub ein Remote setzen: git -C "{paths.content.as_posix()}" remote add origin <url>',
        f'- Danach einmal pushen: git -C "{paths.content.as_posix()}" push -u origin main',
        "- Den Agenten in einem Projektordner starten",
    ]
    return lines


def _broken_links(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    broken = []
    for entry in sorted(root.iterdir()):
        if links.is_link(entry):
            target = links.link_target(entry)
            if target is None or not target.exists():
                broken.append(entry)
    return broken


def _hook_checks(paths: HubPaths, name: str) -> list[str]:
    from hub.adapters import _hookfile

    adapter = _adapters()[name]
    file = adapter.config_file(paths)
    lines = []
    for event in _hookfile.missing(file, name, adapter.HOOKS):
        if event == "PreToolUse":
            lines.append(f"Hinweis: {name}: Sperre ist ausgeschaltet (PreToolUse-Hook fehlt). hub update trägt ihn wieder ein.")
        else:
            lines.append(f"Hinweis: {name}: {event}-Hook fehlt, die Dateiliste der Session bleibt unvollständig. hub update trägt ihn wieder ein.")
    current = command_prefix(paths)
    seen = set()
    for commands in _hookfile.our_commands(file).values():
        for command in commands:
            if f"hook {name} " not in command:
                continue
            prefix = _hookfile.prefix_of(command)
            if prefix in seen:
                continue
            seen.add(prefix)
            python = _hookfile.interpreter(command)
            if not (Path(python).exists() or shutil.which(python)):
                lines.append(f"Fehler: {name}: Python für die Hooks fehlt ({python}). hub init erneut ausführen.")
            elif prefix != current:
                lines.append(f"Hinweis: {name}: Hooks rufen {prefix} auf, aktuell wäre es {current}. hub init erneut ausführen.")
    return lines


def doctor(paths: HubPaths) -> tuple[list[str], int]:
    lines: list[str] = []
    if sys.version_info >= (3, 10):
        lines.append(f"OK: Python {sys.version_info.major}.{sys.version_info.minor}")
    else:
        lines.append("Fehler: Python 3.10 oder neuer wird gebraucht.")
    if shutil.which("git"):
        lines.append("OK: git gefunden")
    else:
        lines.append("Fehler: git nicht im PATH.")
    if (paths.content / ".git").exists():
        lines.append(f"OK: Inhalts-Repo {paths.content.as_posix()}")
    else:
        lines.append(f"Fehler: Inhalts-Repo fehlt unter {paths.content.as_posix()}. Mit hub init anlegen.")
    present = _detect_agents(paths)
    if not present:
        lines.append("Fehler: Kein Agent gefunden (~/.claude oder ~/.codex fehlt).")
    for name in present:
        if _adapters()[name].installed(paths):
            lines.append(f"OK: {name} eingerichtet")
            lines += _hook_checks(paths, name)
        else:
            lines.append(f"Fehler: {name} nicht eingerichtet. Mit hub init --agents {name} nachholen.")
        for link in _broken_links(_adapters()[name].SKILLS_DIR(paths.home)):
            lines.append(f"Fehler: Skill-Link {link.name} zeigt ins Leere. hub link-skills ausführen.")
    for link in _broken_links(paths.projects):
        lines.append(f"Fehler: Projekt-Link {link.name} zeigt ins Leere (Zielordner fehlt).")
    for rel in RULE_FILES:
        src, dst = _template(paths) / rel, paths.content / rel
        if src.is_file() and dst.is_file() and src.read_bytes() != dst.read_bytes():
            lines.append(f"Hinweis: {rel} weicht von der Vorlage ab (gehört dir, wird nie überschrieben).")
    return lines, 1 if any(ln.startswith("Fehler:") for ln in lines) else 0


def _pull_engine(paths: HubPaths) -> str:
    try:
        result = subprocess.run(["git", "-C", str(paths.engine), "pull", "--ff-only"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SetupError(f"Fehler: git pull fehlgeschlagen: {exc}") from exc
    if result.returncode != 0:
        raise SetupError(f"Fehler: git pull fehlgeschlagen: {(result.stderr or result.stdout).strip()}")
    return (result.stdout.strip().splitlines() or ["aktualisiert"])[-1]


def reinstall(paths: HubPaths) -> list[str]:
    lines = []
    prefix = command_prefix(paths)
    for name, adapter in _adapters().items():
        if adapter.installed(paths):
            lines += _install_agent(paths, name, prefix)
    return lines


def _reinstall_fresh(paths: HubPaths) -> list[str]:
    env = {**os.environ, "HOME": str(paths.home), "USERPROFILE": str(paths.home), "HUB_CONTENT": str(paths.content)}
    cmd = [sys.executable, str(paths.engine / "hub.py"), "update", "--nur-einrichten"]
    hint = "hub init erneut ausführen."
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                                stdin=subprocess.DEVNULL, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SetupError(f"Fehler: Einrichtung nach dem Update fehlgeschlagen ({exc}). {hint}") from exc
    if result.returncode != 0:
        raise SetupError(f"Fehler: Einrichtung nach dem Update fehlgeschlagen: {(result.stderr or result.stdout).strip()} {hint}")
    return result.stdout.splitlines()


def update(paths: HubPaths) -> list[str]:
    _require_git()
    if not (paths.engine / ".git").exists():
        raise SetupError("Fehler: Der Motor ist kein Git-Klon, hub update kann ihn nicht aktualisieren.")
    lines = [f"Motor: {_pull_engine(paths)}"]
    return lines + _reinstall_fresh(paths)
