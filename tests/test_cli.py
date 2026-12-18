import subprocess
import sys
from pathlib import Path

import pytest

from hub import cli

ROOT = Path(__file__).resolve().parents[1]


def test_help_lists_commands(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["--help"])
    assert e.value.code == 0
    out = capsys.readouterr().out
    for name in ("init", "doctor", "update", "cockpit", "project", "hook", "link-skills"):
        assert name in out


def test_hub_py_runs_as_script():
    r = subprocess.run([sys.executable, "hub.py", "--help"], cwd=ROOT, capture_output=True)
    assert r.returncode == 0
    assert b"init" in r.stdout


@pytest.mark.parametrize("argv", [["hook", "claude", "falsch"], ["hook"], ["hook", "codex", "pre-tool", "zuviel"]])
def test_hook_argparse_errors_exit_0_silently(argv, capsys):
    assert cli.main(argv) == 0
    out = capsys.readouterr()
    assert out.out == "" and out.err == ""


def test_guarded_reports_oserror(capsys):
    def run():
        raise PermissionError("verweigert")

    assert cli._guarded(run) == 1
    err = capsys.readouterr().err
    assert err.startswith("Fehler:") and "verweigert" in err
