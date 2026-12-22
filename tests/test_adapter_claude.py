import json

from hub.adapters import claude
from hub.events import Result


def test_parse_claude_payloads():
    base = {"session_id": "s1", "cwd": "/w"}
    ev = claude.parse("session-start", {**base, "source": "resume"})
    assert (ev.kind, ev.session_id, ev.cwd, ev.source) == ("session_start", "s1", "/w", "resume")
    ev = claude.parse("pre-tool", {**base, "tool_name": "Read", "tool_input": {"file_path": "/w/a.txt"}})
    assert (ev.kind, ev.tool, ev.paths) == ("pre_tool", "read", ["/w/a.txt"])
    for name in ("Edit", "Write", "NotebookEdit"):
        ev = claude.parse("post-tool", {**base, "tool_name": name, "tool_input": {"file_path": "/w/b.txt"}})
        assert (ev.kind, ev.tool, ev.paths) == ("post_tool", "edit", ["/w/b.txt"])
    ev = claude.parse("pre-tool", {**base, "tool_name": "NotebookEdit", "tool_input": {"notebook_path": "/w/n.ipynb"}})
    assert (ev.tool, ev.paths) == ("edit", ["/w/n.ipynb"])
    for name in ("Bash", "PowerShell"):
        ev = claude.parse("pre-tool", {**base, "tool_name": name, "tool_input": {"command": "ls"}})
        assert (ev.tool, ev.command) == ("shell", "ls")
    for name in ("Grep", "Glob"):
        ev = claude.parse("pre-tool", {**base, "tool_name": name, "tool_input": {"pattern": ".env", "path": "/w/.ssh/id_x"}})
        assert (ev.tool, ev.paths) == ("read", ["/w/.ssh/id_x"])
        ev = claude.parse("pre-tool", {**base, "tool_name": name, "tool_input": {"pattern": "*.env"}})
        assert (ev.tool, ev.paths) == ("read", [])
    assert claude.parse("pre-tool", {**base, "tool_name": "WebFetch", "tool_input": {}}) is None
    ev = claude.parse("post-tool", {**base, "tool_name": "Bash", "tool_input": {"command": "ls"}, "hook_event_name": "PostToolUseFailure"})
    assert (ev.kind, ev.tool) == ("post_tool", "shell")


def test_hooks_cover_grep_glob_and_failures():
    events = {event: (matcher, name) for event, matcher, name in claude.HOOKS}
    assert "Grep" in events["PreToolUse"][0].split("|") and "Glob" in events["PreToolUse"][0].split("|")
    assert "Grep" not in events["PostToolUse"][0].split("|")
    assert events["PostToolUseFailure"] == events["PostToolUse"]


def test_render_deny_is_json_exit_0():
    out, err, code = claude.render("pre-tool", Result(deny="gesperrt"))
    assert code == 0 and err == ""
    assert json.loads(out) == {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "gesperrt"}}
    out, _, code = claude.render("session-start", Result(context="hallo"))
    assert json.loads(out) == {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "hallo"}}
    assert claude.render("post-tool", Result(context="x")) == ("", "", 0)
    assert claude.render("session-start", Result()) == ("", "", 0)
    assert claude.render("pre-tool", Result()) == ("", "", 0)


def test_cli_hook_denies_env_and_link_skills(hub_env, monkeypatch, capsys):
    import io
    import sys

    from hub import cli

    claude.install(hub_env, '"/py/python" "/e/hub.py"')
    monkeypatch.setattr(cli, "load_paths", lambda: hub_env)
    payload = json.dumps({"tool_name": "Read", "tool_input": {"file_path": ".env"}, "session_id": "t", "cwd": "."})
    monkeypatch.setattr(sys, "stdin", type("S", (), {"buffer": io.BytesIO(payload.encode("utf-8"))})())
    assert cli.main(["hook", "claude", "pre-tool"]) == 0
    assert '"permissionDecision": "deny"' in capsys.readouterr().out
    assert cli.main(["link-skills"]) == 0
