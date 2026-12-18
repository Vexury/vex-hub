import os
import signal
import subprocess
from pathlib import Path

QUIET_ENV = {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}


def _kill_tree(proc: subprocess.Popen) -> None:
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.kill()
    except OSError:
        pass


def _decode(data: bytes | None) -> str:
    return (data or b"").decode("utf-8", "surrogateescape")


def run(cmd: list[str], cwd: Path | str | None, timeout: float, env: dict | None = None) -> subprocess.CompletedProcess | None:
    kw = {} if os.name == "nt" else {"start_new_session": True}
    try:
        proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env={**os.environ, **QUIET_ENV, **(env or {})}, **kw)
    except (OSError, ValueError):
        return None
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        try:
            proc.communicate(timeout=2)
        except (subprocess.TimeoutExpired, OSError, ValueError):
            pass
        return None
    return subprocess.CompletedProcess(cmd, proc.returncode, _decode(out), _decode(err))


def git(args: list[str], cwd: Path | str, timeout: float, env: dict | None = None) -> subprocess.CompletedProcess | None:
    return run(["git", "-C", str(cwd), *args], cwd=None, timeout=timeout, env=env)


def status_entries(out: str) -> list[tuple[str, str]]:
    entries, fields, i = [], out.split("\0"), 0
    while i < len(fields):
        entry = fields[i]
        i += 1
        if len(entry) < 4:
            continue
        entries.append((entry[:2], entry[3:]))
        if "R" in entry[:2] or "C" in entry[:2]:
            i += 1
    return entries
