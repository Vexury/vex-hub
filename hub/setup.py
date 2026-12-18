import sys
from pathlib import Path

from hub.paths import HubPaths


class SetupError(Exception):
    pass


def _quote(part: str) -> str:
    return f'"{part}"' if any(c.isspace() for c in part) else part


def command_prefix(paths: HubPaths) -> str:
    return " ".join(_quote(p) for p in (Path(sys.executable).as_posix(), (paths.engine / "hub.py").as_posix()))
