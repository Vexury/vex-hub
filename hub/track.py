import json
import os
import time
from pathlib import Path

from hub import gitrun
from hub.events import Event

MAX_AGE = 7 * 86400


def _dir(content: Path) -> Path:
    d = content / ".git" / "session-files"
    d.mkdir(exist_ok=True)
    return d


def _safe(s) -> str:
    return "".join(c for c in str(s) if c.isalnum() or c in "-_") or "unbekannt"


def _snapshot(content: Path) -> dict | None:
    result = gitrun.git(["status", "--porcelain", "-z", "--untracked-files=all"], content, timeout=10)
    if result is None or result.returncode != 0:
        return None
    snap = {}
    for xy, path in gitrun.status_entries(result.stdout):
        try:
            st = (content / path).stat()
            snap[path] = [xy, st.st_mtime_ns, st.st_size]
        except (OSError, ValueError):
            snap[path] = [xy, None, None]
    return snap


def _rel(content: Path, file_path: str, cwd: str) -> str | None:
    if not file_path:
        return None
    try:
        p = Path(file_path)
        p = p if p.is_absolute() else Path(cwd) / p
        return Path(os.path.realpath(p)).relative_to(os.path.realpath(content)).as_posix()
    except (ValueError, OSError):
        return None


def _encodable(p: str) -> bool:
    try:
        p.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def _record(content: Path, sid: str, paths: list) -> None:
    paths = [p for p in paths if p and not p.startswith(".git/") and _encodable(p)]
    if not paths:
        return
    f = _dir(content) / f"{_safe(sid)}.txt"
    known = set(f.read_text(encoding="utf-8").splitlines()) if f.exists() else set()
    new = []
    for p in paths:
        if p not in known and p not in new:
            new.append(p)
    if new:
        with f.open("a", encoding="utf-8", newline="\n") as fh:
            fh.writelines(p + "\n" for p in new)


def _prune(content: Path) -> None:
    now = time.time()
    for f in _dir(content).iterdir():
        try:
            if now - f.stat().st_mtime > MAX_AGE:
                f.unlink(missing_ok=True)
        except OSError:
            continue


def pre(content: Path, event: Event) -> None:
    if event.tool != "shell" or not (content / ".git").is_dir():
        return
    _prune(content)
    f = _dir(content) / f"{_safe(event.session_id)}.{_safe(event.tool_use_id)}.pre"
    snap = _snapshot(content)
    if snap is not None:
        f.write_text(json.dumps(snap), encoding="utf-8")


def post(content: Path, event: Event) -> None:
    if not (content / ".git").is_dir():
        return
    if event.tool == "edit":
        _record(content, event.session_id, [_rel(content, p, event.cwd) for p in event.paths])
    elif event.tool == "shell":
        f = _dir(content) / f"{_safe(event.session_id)}.{_safe(event.tool_use_id)}.pre"
        if not f.exists():
            return
        before = json.loads(f.read_text(encoding="utf-8"))
        f.unlink(missing_ok=True)
        after = _snapshot(content)
        if after is None:
            return
        _record(content, event.session_id, [p for p, v in after.items() if before.get(p) != v])


def session_files(content: Path, session_id: str) -> list[str]:
    f = content / ".git" / "session-files" / f"{_safe(session_id)}.txt"
    return f.read_text(encoding="utf-8").splitlines() if f.exists() else []
