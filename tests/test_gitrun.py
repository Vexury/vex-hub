import subprocess
import sys
import time

from hub import gitrun


def test_git_runs_without_prompts_and_stdin(monkeypatch, tmp_path):
    seen = {}

    class FakePopen:
        def __init__(self, cmd, **kw):
            seen["cmd"], seen["kw"] = cmd, kw
            self.returncode = 0
            self.pid = 1

        def communicate(self, timeout=None):
            return "aus".encode("utf-8"), b""

    monkeypatch.setattr(gitrun.subprocess, "Popen", FakePopen)
    monkeypatch.setenv("HUB_TEST_MARKE", "da")
    result = gitrun.git(["status"], tmp_path, timeout=5)
    assert result.stdout == "aus" and result.returncode == 0
    assert seen["cmd"] == ["git", "-C", str(tmp_path), "status"]
    kw = seen["kw"]
    assert kw["stdin"] is subprocess.DEVNULL
    assert kw["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert kw["env"]["GCM_INTERACTIVE"] == "never"
    assert kw["env"]["HUB_TEST_MARKE"] == "da"


def test_timeout_kills_process_tree_and_returns_quickly(tmp_path):
    child = "import subprocess,sys,time; subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)']); time.sleep(30)"
    start = time.monotonic()
    result = gitrun.run([sys.executable, "-c", child], cwd=tmp_path, timeout=1)
    assert result is None
    assert time.monotonic() - start < 10


def test_missing_program_returns_none(tmp_path):
    assert gitrun.run(["kein-programm-hub-xyz"], cwd=tmp_path, timeout=5) is None


def test_output_is_utf8(tmp_path):
    result = gitrun.run([sys.executable, "-c", "import sys; sys.stdout.buffer.write('küche'.encode('utf-8'))"], cwd=tmp_path, timeout=10)
    assert result.stdout == "küche"


def test_status_entries_skip_rename_origin():
    out = "R  neu.md\0alt.md\0 M wiki/küche.md\0?? wiki/Ápfel.md\0"
    assert gitrun.status_entries(out) == [("R ", "neu.md"), (" M", "wiki/küche.md"), ("??", "wiki/Ápfel.md")]


def test_status_entries_skip_origin_for_worktree_rename():
    assert gitrun.status_entries(" R neu.md\0alt.md\0?? x.md\0") == [(" R", "neu.md"), ("??", "x.md")]
