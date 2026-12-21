import subprocess

import pytest

from hub.paths import HubPaths, load_paths


@pytest.fixture
def hub_env(tmp_path, monkeypatch) -> HubPaths:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("HUB_CONTENT", raising=False)
    monkeypatch.delenv("CODEX_HOME", raising=False)
    content = home / "hub"
    (content / "wiki").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(content)], check=True)
    subprocess.run(["git", "-C", str(content), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(content), "config", "user.email", "test@example.com"], check=True)
    return load_paths(home=home, env={})
