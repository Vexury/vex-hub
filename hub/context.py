import json
import os
from pathlib import Path

from hub.paths import HubPaths

MAX_BYTES = 30_000
KEEP_SECTIONS = {"Kurzfassung", "Offen"}


def _norm(p) -> str:
    p = os.path.normcase(os.path.normpath(os.path.realpath(str(p))))
    return p.rstrip("\\/")


def project_for(cwd: str, projects_dir: Path) -> str | None:
    if not projects_dir.is_dir():
        return None
    cwd = _norm(cwd)
    best = None
    for entry in projects_dir.iterdir():
        try:
            target = _norm(entry)
        except OSError:
            continue
        if cwd == target or cwd.startswith(target + os.sep):
            if best is None or len(target) > len(best[1]):
                best = (entry.name, target)
    return best[0] if best else None


def wiki_page_for(project: str, mapping_file: Path, wiki_dir: Path) -> Path | None:
    try:
        mapping = json.loads(mapping_file.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        mapping = {}
    if not isinstance(mapping, dict):
        mapping = {}
    slug = mapping.get(project, project)
    page = wiki_dir / f"{slug}.md"
    return page if page.is_file() else None


def _summary_and_open(text: str) -> list[str]:
    keep, out = True, []
    for line in text.splitlines():
        if line.startswith("## "):
            keep = line[3:].strip() in KEEP_SECTIONS
        if keep:
            out.append(line)
    return out


def page_text(page: Path, max_bytes: int = MAX_BYTES, short: bool = False) -> str:
    text = page.read_text(encoding="utf-8-sig").rstrip()
    if short:
        return "\n".join(_summary_and_open(text)).rstrip()
    size = len(text.encode("utf-8"))
    if size <= max_bytes:
        return text
    out = _summary_and_open(text)
    out.append(f"\n(Seite hat {size // 1000} KB und ist hier auf Kurzfassung und Offen gekürzt. Rest bei Bedarf aus wiki/{page.name} lesen.)")
    return "\n".join(out)


def project_page(paths: HubPaths, cwd: str) -> Path | None:
    project = project_for(cwd, paths.projects)
    return wiki_page_for(project, paths.mapping, paths.wiki) if project else None


def project_context(paths: HubPaths, cwd: str, short: bool = False) -> str:
    project = project_for(cwd, paths.projects)
    if not project:
        return ""
    page = wiki_page_for(project, paths.mapping, paths.wiki)
    if not page:
        return f"Projekt {project} erkannt, aber keine Wiki-Seite dafür (projects.json prüfen)."
    header = f"Wiki-Seite zum Projekt {project} (wiki/{page.name}, beim Session-Start geladen). Änderungen über den Skill sync-wiki."
    return f"{header}\n\n{page_text(page, short=short)}"
