import os
import shutil
from datetime import datetime
from pathlib import Path

from hub import links
from hub.paths import HubPaths


def _norm(p: Path) -> str:
    return os.path.normcase(os.path.normpath(str(p)))


def _sources(paths: HubPaths) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for root in (paths.engine / "skills", paths.skills):
        if not root.is_dir():
            continue
        for child in sorted(root.iterdir()):
            if child.is_dir() and (child / "SKILL.md").is_file():
                found[child.name] = child
    return found


def _same_tree(a: Path, b: Path) -> bool:
    def listing(root: Path) -> dict[str, bytes]:
        return {str(f.relative_to(root)): f.read_bytes() for f in root.rglob("*") if f.is_file()}

    try:
        return listing(a) == listing(b)
    except OSError:
        return False


def _remove_link(p: Path) -> None:
    try:
        os.rmdir(p)
    except OSError:
        os.unlink(p)


def link_all(paths: HubPaths, skills_dir: Path) -> list[str]:
    skills_dir = Path(skills_dir)
    sources = _sources(paths)
    roots = {_norm(paths.engine / "skills"), _norm(paths.skills)}
    changes: list[str] = []
    if sources:
        skills_dir.mkdir(parents=True, exist_ok=True)
    for name, src in sources.items():
        dst = skills_dir / name
        if links.is_link(dst):
            target = links.link_target(dst)
            if target is not None and _norm(target) == _norm(src):
                continue
            _remove_link(dst)
        elif dst.exists():
            if _same_tree(src, dst):
                shutil.rmtree(dst)
            else:
                stamp = datetime.now().strftime("%Y%m%d-%H%M")
                backup = paths.state / "skills-backup" / f"{name}-{stamp}"
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(dst), str(backup))
                changes.append(f"Skill {name}: lokale Kopie wich ab, gesichert unter {backup.as_posix()} (prüfen, ggf. in den Hub übernehmen)")
        links.make_dir_link(dst, src)
        changes.append(f"Skill {name}: verlinkt")
    if skills_dir.is_dir():
        for dst in sorted(skills_dir.iterdir()):
            if dst.name in sources or not links.is_link(dst):
                continue
            target = links.link_target(dst)
            if target is not None and _norm(target.parent) in roots:
                _remove_link(dst)
                changes.append(f"Skill {dst.name}: nicht mehr vorhanden, Link gelöscht")
    return changes
