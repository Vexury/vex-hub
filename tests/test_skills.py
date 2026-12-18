import os
import shutil
from dataclasses import replace

from hub import links, skills


def make_skill(root, name, text="x"):
    d = root / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(text, encoding="utf-8")
    return d


def test_link_all_links_and_is_idempotent(hub_env, tmp_path):
    paths = replace(hub_env, engine=tmp_path / "eng")
    make_skill(paths.skills, "a")
    dst = tmp_path / "agent-skills"
    lines = skills.link_all(paths, dst)
    assert len(lines) == 1 and "a" in lines[0]
    assert links.is_link(dst / "a")
    assert skills.link_all(paths, dst) == []


def test_link_all_content_overrides_engine(hub_env, tmp_path):
    eng = tmp_path / "eng"
    make_skill(eng / "skills", "s", "engine")
    make_skill(hub_env.skills, "s", "content")

    paths = replace(hub_env, engine=eng)
    dst = tmp_path / "agent-skills"
    skills.link_all(paths, dst)
    assert (dst / "s" / "SKILL.md").read_text(encoding="utf-8") == "content"


def test_link_all_backs_up_diverging_copy(hub_env, tmp_path):
    make_skill(hub_env.skills, "a", "neu")
    dst = tmp_path / "agent-skills"
    make_skill(dst, "a", "lokal")
    lines = skills.link_all(hub_env, dst)
    assert any("gesichert" in l for l in lines)
    backups = list((hub_env.state / "skills-backup").iterdir())
    assert len(backups) == 1 and backups[0].name.startswith("a-")
    assert (backups[0] / "SKILL.md").read_text(encoding="utf-8") == "lokal"
    assert (dst / "a" / "SKILL.md").read_text(encoding="utf-8") == "neu"


def test_link_all_replaces_identical_copy_and_retargets_link(hub_env, tmp_path):
    make_skill(hub_env.skills, "a", "gleich")
    dst = tmp_path / "agent-skills"
    make_skill(dst, "a", "gleich")
    skills.link_all(hub_env, dst)
    assert links.is_link(dst / "a")
    assert not (hub_env.state / "skills-backup").exists()
    other = make_skill(tmp_path / "other", "a", "x")
    skills._remove_link(dst / "a")
    links.make_dir_link(dst / "a", other)
    skills.link_all(hub_env, dst)
    assert (dst / "a" / "SKILL.md").read_text(encoding="utf-8") == "gleich"


def test_link_all_removes_orphan_links(hub_env, tmp_path):
    src = make_skill(hub_env.skills, "a")
    dst = tmp_path / "agent-skills"
    skills.link_all(hub_env, dst)
    shutil.rmtree(src)
    foreign = make_skill(tmp_path / "elsewhere", "f")
    links.make_dir_link(dst / "f", foreign)
    lines = skills.link_all(hub_env, dst)
    assert len(lines) == 1 and "a" in lines[0]
    assert not (dst / "a").exists() and not links.is_link(dst / "a")
    assert links.is_link(dst / "f")
