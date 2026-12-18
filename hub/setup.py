import shutil
import subprocess
import sys
from pathlib import Path

from hub import links, skills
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
    lines = []
    for src in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = src.relative_to(root)
        dst = paths.content / rel
        if dst.exists():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        lines.append(f"{rel.as_posix()} angelegt")
    return lines


def _git_init(content: Path) -> list[str]:
    if (content / ".git").exists():
        return []
    try:
        result = subprocess.run(["git", "-C", str(content), "init", "-q"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SetupError(f"git init fehlgeschlagen: {exc}") from exc
    if result.returncode != 0:
        raise SetupError(f"git init fehlgeschlagen: {result.stderr.strip()}")
    return ["Git-Repo angelegt"]


def _install_agent(paths: HubPaths, name: str, prefix: str) -> list[str]:
    adapter = _adapters()[name]
    return [*adapter.install(paths, prefix), *skills.link_all(paths, adapter.SKILLS_DIR(paths.home))]


def init(paths: HubPaths, agents: list[str] | None = None) -> list[str]:
    chosen = _resolve_agents(paths, agents)
    _require_git()
    paths.content.mkdir(parents=True, exist_ok=True)
    lines = [f"Inhalts-Ordner: {paths.content.as_posix()}"]
    lines += _copy_template(paths)
    lines += _git_init(paths.content)
    save_config(paths)
    prefix = command_prefix(paths)
    for name in chosen:
        lines += _install_agent(paths, name, prefix)
    lines += [
        "Nächste Schritte:",
        "- Projekt verknüpfen: hub project add <name> <pfad>",
        "- Für den Hub ein Remote setzen: git -C <inhalts-ordner> remote add origin <url>",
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


def update(paths: HubPaths) -> list[str]:
    _require_git()
    if not (paths.engine / ".git").exists():
        raise SetupError("Fehler: Der Motor ist kein Git-Klon, hub update kann ihn nicht aktualisieren.")
    try:
        result = subprocess.run(["git", "-C", str(paths.engine), "pull", "--ff-only"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SetupError(f"Fehler: git pull fehlgeschlagen: {exc}") from exc
    if result.returncode != 0:
        raise SetupError(f"Fehler: git pull fehlgeschlagen: {(result.stderr or result.stdout).strip()}")
    lines = [f"Motor: {(result.stdout.strip().splitlines() or ['aktualisiert'])[-1]}"]
    prefix = command_prefix(paths)
    for name, adapter in _adapters().items():
        if adapter.installed(paths):
            lines += _install_agent(paths, name, prefix)
    return lines
