import json
import re
from datetime import date
from pathlib import Path

from hub import gitrun
from hub.links import is_link, link_target, make_dir_link
from hub.paths import HubPaths

NAME_RX = re.compile(r"^[a-z0-9][a-z0-9-]*$")
DEFAULT_SECTIONS = ["Kurzfassung", "Fakten", "Entscheidungen", "Offen", "Fallen und Gelerntes"]
PROFILE_MISSING = "profil.md fehlt, Projektzeile übersprungen."


class ProjectError(Exception):
    pass


def read_mapping(paths: HubPaths) -> dict[str, str]:
    try:
        data = json.loads(paths.mapping.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): str(v) for k, v in data.items()}


def _same_dir(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return False


def _ensure_link(paths: HubPaths, name: str, target: Path) -> str:
    link = paths.projects / name
    if is_link(link):
        existing = link_target(link)
        if existing is not None and _same_dir(existing, target):
            return f"Link projects/{name} besteht schon."
        raise ProjectError(f"projects/{name} zeigt auf ein anderes Ziel ({existing}). Nichts überschrieben.")
    if link.exists():
        raise ProjectError(f"projects/{name} existiert schon und ist kein Link. Nichts überschrieben.")
    paths.projects.mkdir(parents=True, exist_ok=True)
    make_dir_link(link, target)
    return f"Link projects/{name} -> {target} angelegt."


def _write_mapping(paths: HubPaths, mapping: dict[str, str]) -> None:
    paths.mapping.write_text(json.dumps(mapping, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def _new_page_text(paths: HubPaths, name: str) -> str:
    today = date.today().isoformat()
    template = paths.wiki / "_template.md"
    if template.is_file():
        lines = template.read_text(encoding="utf-8-sig").splitlines()
        if lines:
            lines[0] = f"# {name}"
        out, stand = [], False
        for line in lines:
            if line.startswith("Stand:") and not stand:
                line, stand = f"Stand: {today}", True
            out.append(line)
        return "\n".join(out) + "\n"
    body = "\n\n".join(f"## {s}\n" for s in DEFAULT_SECTIONS)
    return f"# {name}\nStand: {today}\n\n{body}"


def _ensure_page(paths: HubPaths, name: str, slug: str) -> str:
    page = paths.wiki / f"{slug}.md"
    if page.exists():
        return f"Wiki-Seite wiki/{slug}.md besteht schon."
    paths.wiki.mkdir(parents=True, exist_ok=True)
    page.write_text(_new_page_text(paths, name), encoding="utf-8")
    return f"Wiki-Seite wiki/{slug}.md angelegt."


def _ensure_profile_line(paths: HubPaths, name: str) -> str:
    profile = paths.content / "profil.md"
    if not profile.is_file():
        return PROFILE_MISSING
    text = profile.read_text(encoding="utf-8")
    if re.search(rf"^- {re.escape(name)}:", text, re.MULTILINE):
        return f"Projektzeile in profil.md besteht schon."
    line = f"- {name}: "
    lines = text.splitlines(keepends=True)
    for i, ln in enumerate(lines):
        if ln.strip() == "## Projekte":
            end = i + 1
            while end < len(lines) and not lines[end].startswith("## "):
                end += 1
            while end > i + 1 and not lines[end - 1].strip():
                end -= 1
            if end > 0 and not lines[end - 1].endswith("\n"):
                lines[end - 1] += "\n"
            lines.insert(end, line + "\n")
            profile.write_text("".join(lines), encoding="utf-8")
            return "Projektzeile in profil.md ergänzt."
    sep = "" if text.endswith("\n") or not text else "\n"
    profile.write_text(f"{text}{sep}\n## Projekte\n{line}\n", encoding="utf-8")
    return "Abschnitt Projekte mit Projektzeile in profil.md ergänzt."


def add_project(paths: HubPaths, name: str, target: Path, wiki_slug: str | None = None) -> list[str]:
    if not NAME_RX.match(name):
        raise ProjectError(f"Ungültiger Projektname {name!r}. Erlaubt sind Kleinbuchstaben, Ziffern und Bindestriche, mit Buchstabe oder Ziffer am Anfang.")
    target = Path(target).expanduser()
    if not target.is_dir():
        raise ProjectError(f"Zielordner {target} existiert nicht.")
    target = target.resolve()
    if wiki_slug is not None and not NAME_RX.match(wiki_slug):
        raise ProjectError(f"Ungültiger Wiki-Name {wiki_slug!r}.")
    own = ["projects.json", f"wiki/{wiki_slug or read_mapping(paths).get(name, name)}.md", "profil.md"]
    dirty_before = _dirty(paths, own)
    steps = [_ensure_link(paths, name, target)]
    mapping = read_mapping(paths)
    if wiki_slug is not None:
        mapping[name] = wiki_slug
    else:
        mapping.setdefault(name, name)
    slug = mapping[name]
    paths.content.mkdir(parents=True, exist_ok=True)
    _write_mapping(paths, mapping)
    steps.append(f"Eintrag {name} -> {slug} in projects.json.")
    steps.append(_ensure_page(paths, name, slug))
    steps.append(_ensure_profile_line(paths, name))
    if dirty_before is not None:
        steps += _commit_own(paths, name, own, dirty_before)
    return steps


def _dirty(paths: HubPaths, files: list[str]) -> set[str] | None:
    head = gitrun.git(["rev-parse", "--verify", "-q", "HEAD"], paths.content, timeout=30)
    if head is None or head.returncode != 0:
        return None
    out = gitrun.git(["status", "--porcelain", "-z", "--", *files], paths.content, timeout=30)
    if out is None or out.returncode != 0:
        return None
    return {p for _, p in gitrun.status_entries(out.stdout)}


def _commit_own(paths: HubPaths, name: str, own: list[str], dirty_before: set[str]) -> list[str]:
    now = _dirty(paths, own)
    if now is None:
        return []
    mine = sorted(now - dirty_before)
    kept = sorted(now & dirty_before)
    lines = []
    if mine:
        added = gitrun.git(["add", "--", *mine], paths.content, timeout=30)
        done = gitrun.git(["commit", "-q", "-m", f"Projekt {name} verknüpft", "--", *mine], paths.content, timeout=60)
        if added is not None and added.returncode == 0 and done is not None and done.returncode == 0:
            lines.append(f"Im Hub committet: {', '.join(mine)}")
        else:
            lines.append(f"Hinweis: Commit nicht möglich (Git-Identität?), nicht committet: {', '.join(mine)}")
    if kept:
        lines.append(f"Hinweis: {', '.join(kept)} hatte schon eigene Änderungen und bleibt nicht committet.")
    return lines


def list_projects(paths: HubPaths) -> list[str]:
    mapping = read_mapping(paths)
    names = set(mapping)
    if paths.projects.is_dir():
        names |= {e.name for e in paths.projects.iterdir()}
    lines = []
    for name in sorted(names):
        link = paths.projects / name
        slug = mapping.get(name, name)
        if not (is_link(link) or link.exists()):
            where = "(Link fehlt)"
        else:
            tgt = link_target(link)
            shown = tgt if tgt is not None else link
            where = f"{shown}" if shown.exists() else f"{shown} (Ziel fehlt)"
        lines.append(f"{name} -> {where} (Wiki: {slug})")
    return lines
