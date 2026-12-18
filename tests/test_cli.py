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


def test_stub_command_reports_unavailable(capsys):
    assert cli.main(["doctor"]) == 1
    assert "Noch nicht verfügbar." in capsys.readouterr().err


def test_hub_py_runs_as_script():
    r = subprocess.run([sys.executable, "hub.py", "--help"], cwd=ROOT, capture_output=True)
    assert r.returncode == 0
    assert b"init" in r.stdout
