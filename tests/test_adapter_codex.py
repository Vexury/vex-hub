import json

import pytest

from hub import events, track
from hub.adapters import ADAPTERS, codex
from hub.events import Result
from hub.setup import SetupError

PREFIX = '"/py/python" "/e/hub.py"'
BASE = {"session_id": "s1", "cwd": "/w"}


def hooks_file(hub_env):
    return hub_env.home / ".codex" / "hooks.json"


def test_registered_and_constants():
    assert ADAPTERS["codex"] is codex
    assert codex.INCLUDE_PROFILE is True


def test_skills_dir(hub_env):
    assert codex.SKILLS_DIR(hub_env.home) == hub_env.home / ".agents" / "skills"


def test_parse_apply_patch_multiple_files():
    patch = "*** Begin Patch\n*** Update File: src/a.py\n@@\n-x\n+y\n*** Add File: docs/b.md\n+hi\n*** Delete File: old.txt\n*** End Patch"
    ev = codex.parse("post-tool", {**BASE, "tool_name": "apply_patch", "tool_input": {"command": patch}, "tool_use_id": "u1"})
    assert (ev.kind, ev.tool, ev.paths, ev.tool_use_id) == ("post_tool", "edit", ["src/a.py", "docs/b.md", "old.txt"], "u1")
    ev = codex.parse("pre-tool", {**BASE, "tool_name": "apply_patch", "tool_input": {"input": "*** Update File: z.txt\r\n"}})
    assert ev.paths == ["z.txt"]


def test_parse_bash_list_command():
    ev = codex.parse("pre-tool", {**BASE, "tool_name": "Bash", "tool_input": {"command": ["git", "status"]}})
    assert (ev.tool, ev.command) == ("shell", "git status")
    ev = codex.parse("pre-tool", {**BASE, "tool_name": "Bash", "tool_input": {"command": "ls -la"}})
    assert ev.command == "ls -la"


def test_parse_session_start_and_other_tools():
    ev = codex.parse("session-start", {**BASE, "source": "resume"})
    assert (ev.kind, ev.session_id, ev.cwd, ev.source) == ("session_start", "s1", "/w", "resume")
    ev = codex.parse("pre-tool", {**BASE, "tool_name": "mcp__x__y", "tool_input": {}})
    assert ev is not None and ev.tool == ""
    assert codex.parse("bogus", BASE) is None


def test_render_deny_uses_stderr_exit_2():
    assert codex.render("pre-tool", Result(deny="gesperrt")) == ("", "gesperrt", 2)
    out, err, code = codex.render("session-start", Result(context="hallo"))
    assert (err, code) == ("", 0)
    assert json.loads(out) == {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "hallo"}}
    assert codex.render("post-tool", Result(context="x")) == ("", "", 0)
    assert codex.render("session-start", Result()) == ("", "", 0)
    assert codex.render("pre-tool", Result()) == ("", "", 0)


def test_install_merges_existing_hooks_json(hub_env):
    foreign = {"type": "command", "command": "python C:/x/other.py"}
    old = {"type": "command", "command": '"/old/python" "/old/hub.py" hook codex pre-tool'}
    hooks_file(hub_env).parent.mkdir(parents=True)
    hooks_file(hub_env).write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [foreign, old]}, {"matcher": "X", "hooks": [old]}]}}), encoding="utf-8")
    codex.install(hub_env, PREFIX)
    first = hooks_file(hub_env).read_text(encoding="utf-8")
    hooks = json.loads(first)["hooks"]
    assert hooks["PreToolUse"][0] == {"matcher": "Bash", "hooks": [foreign]}
    assert len(hooks["PreToolUse"]) == 2
    assert hooks["PreToolUse"][1] == {"matcher": "Bash|apply_patch", "hooks": [{"type": "command", "command": f"{PREFIX} hook codex pre-tool", "commandWindows": '/py/python "/e/hub.py" hook codex pre-tool'}]}
    assert hooks["PostToolUse"][0]["matcher"] == "Bash|apply_patch"
    assert hooks["SessionStart"] == [{"hooks": [{"type": "command", "command": f"{PREFIX} hook codex session-start", "commandWindows": '/py/python "/e/hub.py" hook codex session-start'}]}]
    assert codex.installed(hub_env)
    codex.install(hub_env, PREFIX)
    assert hooks_file(hub_env).read_text(encoding="utf-8") == first


def test_install_rejects_invalid_json(hub_env):
    hooks_file(hub_env).parent.mkdir(parents=True)
    hooks_file(hub_env).write_text("{kaputt", encoding="utf-8")
    with pytest.raises(SetupError):
        codex.install(hub_env, PREFIX)
    assert hooks_file(hub_env).read_text(encoding="utf-8") == "{kaputt"
    assert not codex.installed(hub_env)


def test_session_start_includes_profile(hub_env):
    (hub_env.content / "profil.md").write_text("Ich bin Testperson.\n", encoding="utf-8")
    payload = json.dumps({"session_id": "s", "cwd": str(hub_env.home), "source": "resume"})
    out, err, code = events.run_hook("codex", "session-start", payload, hub_env)
    assert code == 0
    assert "Ich bin Testperson." in json.loads(out)["hookSpecificOutput"]["additionalContext"]


def test_relative_patch_path_tracked_against_event_cwd(hub_env, tmp_path, monkeypatch):
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.chdir(other)
    patch = "*** Begin Patch\n*** Update File: wiki/a.md\n@@\n+x\n*** End Patch"
    payload = json.dumps({"session_id": "sx", "cwd": str(hub_env.content), "tool_name": "apply_patch", "tool_input": {"command": patch}})
    assert events.run_hook("codex", "post-tool", payload, hub_env) == ("", "", 0)
    assert "wiki/a.md" in track.session_files(hub_env.content, "sx")


def test_windows_command_never_starts_with_quote(monkeypatch):
    prefix = '"C:/Program Files/Python314/python.exe" "C:/x y/hub.py"'
    monkeypatch.setattr(codex, "_short_path", lambda p: "C:/PROGRA~1/PYTHON~1/python.exe")
    assert codex.windows_command(f"{prefix} hook codex pre-tool") == 'C:/PROGRA~1/PYTHON~1/python.exe "C:/x y/hub.py" hook codex pre-tool'
    monkeypatch.setattr(codex, "_short_path", lambda p: None)
    assert codex.windows_command(f"{prefix} hook codex pre-tool") == 'python "C:/x y/hub.py" hook codex pre-tool'
    assert codex.windows_command('C:/Py/python.exe "C:/x y/hub.py" hook codex pre-tool') == 'C:/Py/python.exe "C:/x y/hub.py" hook codex pre-tool'


def test_install_respects_codex_home(hub_env, tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "ch"))
    codex.install(hub_env, PREFIX)
    assert (tmp_path / "ch" / "hooks.json").exists()
    assert not hooks_file(hub_env).exists()
    assert codex.installed(hub_env)
