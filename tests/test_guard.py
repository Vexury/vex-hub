import os

import pytest

from hub.events import Event
from hub.guard import check


@pytest.mark.parametrize("path,blocked", [
    (".env", True), (".env.example", False), (".env.local", True), ("a/id_ed25519", True),
    ("a/id_ed25519.pub", False), ("debug.keystore", False), ("release.keystore", True),
    ("x/secrets.json", True), ("notes.md", False), (".ssh/id_x", True), (".ssh/config", False),
    ("a\\.aws\\credentials", True),
])
def test_guard_paths(path, blocked):
    assert (check(Event("pre_tool", "s", ".", tool="read", paths=[path])) is not None) == blocked


def test_guard_edit_tool_and_message():
    msg = check(Event("pre_tool", "s", ".", tool="edit", paths=["ok.md", ".env"]))
    assert msg == "Zugriff auf geschützte Datei blockiert (.env). Abschalten steht in docs/agenten.md des Motor-Repos, Abschnitt \"Die Sperre abschalten\"."


def test_guard_other_tools_pass():
    assert check(Event("pre_tool", "s", ".", tool="", paths=[".env"], command="cat .env")) is None


def test_guard_shell_only_existing_files(tmp_path):
    ev = Event("pre_tool", "s", str(tmp_path), tool="shell", command="cat .env")
    assert check(ev) is None
    (tmp_path / ".env").write_text("X=1", encoding="utf-8")
    assert ".env" in check(ev)
    ev.command = "cat notes.md | grep 'a=b'"
    assert check(ev) is None


def test_guard_shell_glob_and_quotes(tmp_path):
    (tmp_path / "secrets.json").write_text("{}", encoding="utf-8")
    ev = Event("pre_tool", "s", str(tmp_path), tool="shell", command='type "secrets.json"')
    assert check(ev) is not None


def test_guard_shell_resolves_against_event_cwd(tmp_path, monkeypatch):
    work = tmp_path / "work"
    other = tmp_path / "other"
    work.mkdir()
    other.mkdir()
    (work / ".env").write_text("X=1", encoding="utf-8")
    monkeypatch.chdir(other)
    assert check(Event("pre_tool", "s", str(work), tool="shell", command="cat .env")) is not None
    monkeypatch.chdir(work)
    assert check(Event("pre_tool", "s", str(other), tool="shell", command="cat .env")) is None


def test_guard_path_resolved_against_event_cwd(tmp_path, monkeypatch):
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.chdir(other)
    blocked = Event("pre_tool", "s", str(tmp_path / ".ssh"), tool="read", paths=["id_x"])
    assert check(blocked) is not None
    allowed = Event("pre_tool", "s", str(tmp_path / "work"), tool="read", paths=["id_x"])
    assert check(allowed) is None
    monkeypatch.chdir(tmp_path / ".ssh" if (tmp_path / ".ssh").exists() else tmp_path)
    assert check(allowed) is None


@pytest.mark.skipif(os.name != "nt", reason="Git-Bash-Pfade nur unter Windows")
def test_guard_maps_git_bash_drive_paths(tmp_path):
    (tmp_path / ".env").write_text("X=1", encoding="utf-8")
    p = tmp_path.as_posix()
    bash = f"/{p[0].lower()}{p[2:]}/.env"
    assert check(Event("pre_tool", "s", "C:/", tool="shell", command=f"cat {bash}")) is not None


def test_guard_expands_powershell_and_cmd_variables(tmp_path, monkeypatch):
    (tmp_path / ".ssh").mkdir()
    (tmp_path / ".ssh" / "id_x").write_text("k", encoding="utf-8")
    monkeypatch.setenv("HUB_TEST_HOME", str(tmp_path))
    monkeypatch.setenv("HUB_TEST_DATEI", ".env")
    (tmp_path / ".env").write_text("X=1", encoding="utf-8")
    for command in ("gc $env:HUB_TEST_HOME/.ssh/id_x", "type %HUB_TEST_HOME%/.ssh/id_x", f"cat {tmp_path.as_posix()}/$HUB_TEST_DATEI"):
        assert check(Event("pre_tool", "s", ".", tool="shell", command=command)) is not None, command


@pytest.mark.skipif(os.name != "nt", reason="Backslash-Pfade nur unter Windows")
def test_guard_expands_env_with_backslashes(tmp_path, monkeypatch):
    (tmp_path / ".ssh").mkdir()
    (tmp_path / ".ssh" / "id_x").write_text("k", encoding="utf-8")
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    assert check(Event("pre_tool", "s", ".", tool="shell", command="gc $env:USERPROFILE\\.ssh\\id_x")) is not None
