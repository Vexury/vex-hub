import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from hub import links

ENGINE = Path(__file__).resolve().parent.parent
HUB = ENGINE / "hub.py"
CONFIGS = {"claude": ".claude/settings.json", "codex": ".codex/hooks.json"}
SKILL_DIRS = {"claude": ".claude/skills", "codex": ".agents/skills"}


def _hub(env, *args):
    return subprocess.run([sys.executable, str(HUB), *args], env=env, capture_output=True, text=True, encoding="utf-8")


def _hook(env, command, payload):
    return subprocess.run(command, shell=True, env=env, input=json.dumps(payload).encode("utf-8"), capture_output=True)


def _command(config, event):
    groups = json.loads(config.read_text(encoding="utf-8"))["hooks"][event]
    return groups[0]["hooks"][0]["command"]


@pytest.fixture(params=["claude", "codex"])
def setup(request, tmp_path):
    agent = request.param
    home = tmp_path / "home"
    (home / Path(CONFIGS[agent]).parts[0]).mkdir(parents=True)
    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}
    env.pop("HUB_CONTENT", None)
    content = tmp_path / "inhalt"
    demo = tmp_path / "demo"
    demo.mkdir()
    init = _hub(env, "init", "--agents", agent, "--content", str(content))
    assert init.returncode == 0, init.stderr
    return agent, env, home, content, demo


def test_init_writes_hooks_and_skill_links(setup):
    agent, env, home, content, demo = setup
    config = home / CONFIGS[agent]
    hooks = json.loads(config.read_text(encoding="utf-8"))["hooks"]
    expected = ["PostToolUse", "PreToolUse", "SessionStart"] + (["PostToolUseFailure"] if agent == "claude" else [])
    assert sorted(hooks) == sorted(expected)
    for name in ("sync-wiki", "end-session"):
        link = home / SKILL_DIRS[agent] / name
        assert links.is_link(link)
        assert os.path.realpath(link) == os.path.realpath(ENGINE / "skills" / name)


def test_project_add_creates_link_mapping_and_page(setup):
    agent, env, home, content, demo = setup
    result = _hub(env, "project", "add", "demo", str(demo))
    assert result.returncode == 0, result.stderr
    assert links.is_link(content / "projects" / "demo")
    assert "demo" in json.loads((content / "projects.json").read_text(encoding="utf-8"))
    assert (content / "wiki" / "demo.md").is_file()


def test_session_start_delivers_project_context(setup):
    agent, env, home, content, demo = setup
    assert _hub(env, "project", "add", "demo", str(demo)).returncode == 0
    command = _command(home / CONFIGS[agent], "SessionStart")
    result = _hook(env, command, {"hook_event_name": "SessionStart", "source": "startup", "session_id": "e2e-1", "cwd": str(demo)})
    assert result.returncode == 0, result.stderr
    context = json.loads(result.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"]
    assert "# demo" in context
    assert "Hub-Session: e2e-1" in context


def test_pre_tool_blocks_env_file(setup):
    agent, env, home, content, demo = setup
    (demo / ".env").write_text("TOKEN=abc\n", encoding="utf-8")
    command = _command(home / CONFIGS[agent], "PreToolUse")
    if agent == "claude":
        payload = {"hook_event_name": "PreToolUse", "session_id": "e2e-1", "cwd": str(demo), "tool_name": "Read", "tool_input": {"file_path": str(demo / ".env")}}
    else:
        payload = {"hook_event_name": "PreToolUse", "session_id": "e2e-1", "cwd": str(demo), "tool_name": "Bash", "tool_input": {"command": "cat .env"}}
    result = _hook(env, command, payload)
    if agent == "claude":
        assert result.returncode == 0
        decision = json.loads(result.stdout.decode("utf-8"))["hookSpecificOutput"]
        assert decision["permissionDecision"] == "deny"
    else:
        assert result.returncode == 2
        assert result.stderr.decode("utf-8").strip()
