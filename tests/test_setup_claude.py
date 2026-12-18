import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from hub import setup
from hub.adapters import claude


def _git_bash():
    bash = shutil.which("bash")
    if not bash:
        return None
    low = bash.replace("\\", "/").lower()
    if sys.platform == "win32" and ("/system32/" in low or "/windowsapps/" in low):
        return None
    return bash

PREFIX = '"/py/python" "/e/hub.py"'


def settings(hub_env):
    return hub_env.home / ".claude" / "settings.json"


def test_command_prefix_quotes_only_whitespace(hub_env):
    prefix = setup.command_prefix(hub_env)
    assert "\\" not in prefix
    assert prefix.endswith("hub.py")
    assert Path(sys.executable).as_posix() in prefix


def test_install_merges_existing_settings(hub_env):
    foreign = {"type": "command", "command": "python C:/x/track-edits.py"}
    old = {"type": "command", "command": '"/old/python" "/old/hub.py" hook claude pre-tool'}
    settings(hub_env).parent.mkdir(parents=True)
    settings(hub_env).write_text(json.dumps({"theme": "dark", "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [foreign, old]}, {"matcher": "X", "hooks": [old]}]}}), encoding="utf-8")
    claude.install(hub_env, PREFIX)
    first = settings(hub_env).read_text(encoding="utf-8")
    data = json.loads(first)
    assert data["theme"] == "dark"
    pre = data["hooks"]["PreToolUse"]
    assert pre[0] == {"matcher": "Bash", "hooks": [foreign]}
    assert len(pre) == 2
    assert pre[1]["hooks"] == [{"type": "command", "command": f"{PREFIX} hook claude pre-tool"}]
    assert "matcher" not in data["hooks"]["SessionStart"][0]
    assert data["hooks"]["PostToolUse"][0]["matcher"] == "Edit|Write|MultiEdit|NotebookEdit|Bash|PowerShell"
    assert first.endswith("\n")
    assert claude.installed(hub_env)
    claude.install(hub_env, PREFIX)
    assert settings(hub_env).read_text(encoding="utf-8") == first


def test_install_creates_files_and_rejects_invalid_json(hub_env):
    lines = claude.install(hub_env, PREFIX)
    assert lines and claude.installed(hub_env)
    settings(hub_env).write_text("{kaputt", encoding="utf-8")
    with pytest.raises(setup.SetupError):
        claude.install(hub_env, PREFIX)
    assert settings(hub_env).read_text(encoding="utf-8") == "{kaputt"
    assert not claude.installed(hub_env)


def test_claude_md_block_replaced_not_duplicated(hub_env):
    md = hub_env.home / ".claude" / "CLAUDE.md"
    md.parent.mkdir(parents=True)
    md.write_text("# Eigenes\n", encoding="utf-8")
    claude.install(hub_env, PREFIX)
    block = f"<!-- hub:begin -->\n@{hub_env.content.as_posix()}/profil.md\n<!-- hub:end -->"
    assert md.read_text(encoding="utf-8") == f"# Eigenes\n\n{block}\n" or md.read_text(encoding="utf-8").startswith("# Eigenes\n\n<!-- hub:begin -->")
    md.write_text(md.read_text(encoding="utf-8").replace("profil.md", "alt.md") + "Danach\n", encoding="utf-8")
    claude.install(hub_env, PREFIX)
    text = md.read_text(encoding="utf-8")
    assert text.count("hub:begin") == 1 and "alt.md" not in text and "Danach" in text and block in text


def _engine_copy(tmp_path):
    engine = tmp_path / "Jörg Müller" / "motor"
    engine.mkdir(parents=True)
    root = Path(__file__).resolve().parents[1]
    shutil.copy(root / "hub.py", engine / "hub.py")
    shutil.copytree(root / "hub", engine / "hub", ignore=shutil.ignore_patterns("__pycache__"))
    return engine


def _prefix_for(engine):
    from hub.paths import HubPaths

    return setup.command_prefix(HubPaths(engine=engine, content=engine, home=engine))


def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def test_hook_command_quotes_paths_with_spaces(tmp_path):
    cmd = _prefix_for(_engine_copy(tmp_path)) + " --help"
    assert '"' in cmd
    assert _run(cmd, shell=True).returncode == 0
    if _git_bash():
        assert _run([_git_bash(), "-c", cmd]).returncode == 0


def test_hook_command_without_spaces_runs_in_powershell(tmp_path):
    engine = tmp_path / "motor"
    engine.mkdir()
    root = Path(__file__).resolve().parents[1]
    shutil.copy(root / "hub.py", engine / "hub.py")
    shutil.copytree(root / "hub", engine / "hub", ignore=shutil.ignore_patterns("__pycache__"))
    cmd = _prefix_for(engine) + " --help"
    if " " not in Path(sys.executable).as_posix():
        assert _run(cmd, shell=True).returncode == 0
        if _git_bash():
            assert _run([_git_bash(), "-c", cmd]).returncode == 0
        if sys.platform == "win32" and shutil.which("powershell"):
            assert _run(["powershell", "-NoProfile", "-Command", cmd]).returncode == 0


def test_claude_md_import_escapes_spaces(tmp_path):
    from hub.paths import HubPaths

    home = tmp_path / "home"
    paths = HubPaths(engine=tmp_path, content=tmp_path / "Jörg Müller" / "mein hub", home=home)
    claude.install(paths, PREFIX)
    text = (home / ".claude" / "CLAUDE.md").read_text(encoding="utf-8")
    expected = (tmp_path / "Jörg Müller" / "mein hub").as_posix().replace(" ", "\\ ")
    assert f"@{expected}/profil.md\n" in text
    assert "Jörg\\ Müller/mein\\ hub/profil.md" in text


def test_claude_md_begin_without_end_keeps_user_content(hub_env):
    md = hub_env.home / ".claude" / "CLAUDE.md"
    md.parent.mkdir(parents=True)
    original = "# Eigenes\n<!-- hub:begin -->\nWichtig, bleibt.\n"
    md.write_text(original, encoding="utf-8")
    for _ in range(2):
        with pytest.raises(setup.SetupError, match="hub:end"):
            claude.install(hub_env, PREFIX)
        assert md.read_text(encoding="utf-8") == original
        assert not settings(hub_env).exists()
