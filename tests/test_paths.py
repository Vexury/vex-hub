from pathlib import Path

import hub
from hub.paths import HubPaths, load_paths, save_config


def test_version():
    assert hub.VERSION == "0.1.0"


def test_content_defaults_to_home_hub(tmp_path):
    assert load_paths(home=tmp_path, env={}).content == tmp_path / "hub"


def test_env_overrides_config(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    save_config(HubPaths(engine=Path("."), content=a, home=tmp_path))
    assert load_paths(home=tmp_path, env={}).content == a
    assert load_paths(home=tmp_path, env={"HUB_CONTENT": str(b)}).content == b


def test_config_roundtrip(tmp_path):
    content = tmp_path / "mein inhalt"
    paths = HubPaths(engine=Path("."), content=content, home=tmp_path)
    save_config(paths)
    assert paths.config_file.is_file()
    assert load_paths(home=tmp_path, env={}).content == content


def test_derived_paths(tmp_path):
    p = load_paths(home=tmp_path, env={})
    assert p.wiki == tmp_path / "hub" / "wiki"
    assert p.projects == tmp_path / "hub" / "projects"
    assert p.mapping == tmp_path / "hub" / "projects.json"
    assert p.skills == tmp_path / "hub" / "skills"
    assert p.state == tmp_path / ".hub"
    assert p.config_file == tmp_path / ".hub" / "config.json"
    assert (p.engine / "hub.py").is_file()


def test_broken_config_falls_back(tmp_path):
    (tmp_path / ".hub").mkdir()
    (tmp_path / ".hub" / "config.json").write_text("{kaputt", encoding="utf-8")
    assert load_paths(home=tmp_path, env={}).content == tmp_path / "hub"


def test_hub_env_fixture(hub_env):
    assert hub_env.wiki.is_dir()
    assert (hub_env.content / ".git").exists()


def test_content_expands_tilde(tmp_path):
    p = load_paths(home=tmp_path, env={"HUB_CONTENT": "~/inhalt"})
    assert p.content == Path("~/inhalt").expanduser()
    assert "~" not in p.content.as_posix()
    save_config(HubPaths(engine=Path("."), content=tmp_path, home=tmp_path))
    (tmp_path / ".hub" / "config.json").write_text('{"content": "~/aus-config"}', encoding="utf-8")
    assert load_paths(home=tmp_path, env={}).content == Path("~/aus-config").expanduser()
