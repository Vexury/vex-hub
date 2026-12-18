import os
import stat
from pathlib import Path


class LinkError(OSError):
    pass


def is_link(p: Path) -> bool:
    p = Path(p)
    if p.is_symlink():
        return True
    if os.name == "nt":
        try:
            attrs = getattr(os.lstat(p), "st_file_attributes", 0)
        except OSError:
            return False
        return bool(attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    return False


def link_target(p: Path) -> Path | None:
    p = Path(p)
    if not is_link(p):
        return None
    try:
        raw = os.readlink(p)
    except OSError:
        return None
    for prefix in ("\\??\\", "\\\\?\\"):
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
    return Path(raw)


def make_dir_link(link: Path, target: Path) -> None:
    link, target = Path(link), Path(target)
    if os.name == "nt":
        try:
            import _winapi

            _winapi.CreateJunction(str(target), str(link))
            return
        except (OSError, ImportError, AttributeError):
            pass
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError as exc:
        raise LinkError(
            f"Link {link} konnte nicht angelegt werden ({exc}). "
            "Unter Windows hilft der Entwicklermodus (Einstellungen, System, Für Entwickler) oder ein Ziel auf demselben lokalen Laufwerk."
        ) from exc
