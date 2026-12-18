import subprocess
from datetime import datetime, timedelta
from pathlib import Path

FETCH_INTERVAL = timedelta(hours=24)


def _git(repo: Path, *args: str, timeout: int):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=timeout)


def pull_content(content: Path, timeout: int = 20) -> None:
    try:
        if not _git(content, "remote", timeout=timeout).stdout.strip():
            return
        if _git(content, "pull", "-q", "--rebase", "--autostash", timeout=timeout).returncode != 0:
            _git(content, "rebase", "--abort", timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        try:
            _git(content, "rebase", "--abort", timeout=timeout)
        except (OSError, subprocess.SubprocessError):
            pass


def _fetch_due(stamp: Path, now: datetime) -> bool:
    try:
        last = datetime.fromisoformat(stamp.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return True
    return now - last >= FETCH_INTERVAL or now < last


def engine_update_notice(engine: Path, state: Path, now: datetime) -> str:
    try:
        if not (engine / ".git").exists():
            return ""
        if _git(engine, "rev-parse", "--abbrev-ref", "@{u}", timeout=10).returncode != 0:
            return ""
        stamp = state / "last-fetch"
        if _fetch_due(stamp, now):
            try:
                _git(engine, "fetch", "-q", timeout=10)
            finally:
                state.mkdir(parents=True, exist_ok=True)
                stamp.write_text(now.isoformat(), encoding="utf-8")
        counted = _git(engine, "rev-list", "--count", "HEAD..@{u}", timeout=10)
        if counted.returncode != 0:
            return ""
        n = int(counted.stdout.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""
    if n <= 0:
        return ""
    return f'Motor-Update verfügbar ({n} Commits). Prüfen und mit "hub update" holen.'
