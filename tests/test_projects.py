from pathlib import Path
import json
from datetime import date

import pytest

from hub import cli
from hub.links import is_link, link_target
from hub.projects import ProjectError, add_project, list_projects, read_mapping


def _snapshot(folder):
    return sorted((p.relative_to(folder).as_posix(), p.read_bytes() if p.is_file() else None) for p in folder.rglob("*"))


def test_add_project_expands_tilde(hub_env, tmp_path, monkeypatch):
    home = tmp_path / "home2"
    (home / "code" / "app").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    add_project(hub_env, "app", Path("~/code/app"))
    assert (hub_env.projects / "app").resolve() == (home / "code" / "app").resolve()


def test_add_project_is_idempotent(hub_env, tmp_path):
    target = tmp_path / "dev" / "App"
    target.mkdir(parents=True)
    (hub_env.content / "profil.md").write_text("# Profil\n\n## Projekte\n- anderes: x\n", encoding="utf-8")
    add_project(hub_env, "app", target)
    first = (hub_env.content / "profil.md").read_text(encoding="utf-8")
    steps = add_project(hub_env, "app", target)
    assert is_link(hub_env.projects / "app")
    assert [p.name for p in hub_env.projects.iterdir()] == ["app"]
    assert read_mapping(hub_env) == {"app": "app"}
    text = (hub_env.content / "profil.md").read_text(encoding="utf-8")
    assert text == first and text.count("- app:") == 1
    assert steps


def test_add_project_never_writes_into_target(hub_env, tmp_path):
    target = tmp_path / "dev" / "App"
    (target / "src").mkdir(parents=True)
    (target / "src" / "a.txt").write_text("a", encoding="utf-8")
    before = _snapshot(target)
    add_project(hub_env, "app", target)
    add_project(hub_env, "app", target)
    assert _snapshot(target) == before


def test_add_project_keeps_existing_wiki_page(hub_env, tmp_path):
    target = tmp_path / "App"
    target.mkdir()
    page = hub_env.wiki / "meine-seite.md"
    page.write_text("# Eigene Seite\nStand: 2020-01-01\n", encoding="utf-8")
    add_project(hub_env, "app", target, wiki_slug="meine-seite")
    assert page.read_text(encoding="utf-8") == "# Eigene Seite\nStand: 2020-01-01\n"
    assert read_mapping(hub_env) == {"app": "meine-seite"}


def test_add_project_creates_page_from_template(hub_env, tmp_path):
    target = tmp_path / "App"
    target.mkdir()
    (hub_env.wiki / "_template.md").write_text("# Titel\nStand: 2000-01-01\n\n## Kurzfassung\n", encoding="utf-8")
    add_project(hub_env, "app", target)
    text = (hub_env.wiki / "app.md").read_text(encoding="utf-8")
    assert text.startswith(f"# app\nStand: {date.today().isoformat()}\n")
    assert "## Kurzfassung" in text


def test_add_project_without_template_uses_default_sections(hub_env, tmp_path):
    target = tmp_path / "App"
    target.mkdir()
    add_project(hub_env, "app", target)
    text = (hub_env.wiki / "app.md").read_text(encoding="utf-8")
    assert text.startswith(f"# app\nStand: {date.today().isoformat()}\n")
    for heading in ["Kurzfassung", "Fakten", "Entscheidungen", "Offen", "Fallen und Gelerntes"]:
        assert f"## {heading}" in text


def test_add_project_profile_cases(hub_env, tmp_path):
    target = tmp_path / "App"
    target.mkdir()
    steps = add_project(hub_env, "app", target)
    assert not (hub_env.content / "profil.md").exists()
    assert "profil.md fehlt, Projektzeile übersprungen." in steps
    (hub_env.content / "profil.md").write_text("# Profil\n", encoding="utf-8")
    add_project(hub_env, "app", target)
    assert (hub_env.content / "profil.md").read_text(encoding="utf-8") == "# Profil\n\n## Projekte\n- app: \n"


def test_mapping_file_format_and_wiki_override(hub_env, tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    add_project(hub_env, "zeta", a)
    add_project(hub_env, "alpha", b, wiki_slug="gemeinsam")
    raw = hub_env.mapping.read_text(encoding="utf-8")
    assert raw == json.dumps({"alpha": "gemeinsam", "zeta": "zeta"}, indent=2, sort_keys=True) + "\n"
    add_project(hub_env, "alpha", b)
    assert read_mapping(hub_env)["alpha"] == "gemeinsam"
    add_project(hub_env, "alpha", b, wiki_slug="neu")
    assert read_mapping(hub_env)["alpha"] == "neu"


@pytest.mark.parametrize("name", ["App", "a b", "-x", "", "a/b", "ä"])
def test_invalid_names_rejected(hub_env, tmp_path, name):
    target = tmp_path / "t"
    target.mkdir()
    with pytest.raises(ProjectError):
        add_project(hub_env, name, target)


def test_missing_target_rejected(hub_env, tmp_path):
    with pytest.raises(ProjectError):
        add_project(hub_env, "app", tmp_path / "nope")
    assert not hub_env.projects.exists() or not list(hub_env.projects.iterdir())


def test_link_to_other_target_or_real_folder_is_never_overwritten(hub_env, tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    add_project(hub_env, "app", a)
    with pytest.raises(ProjectError):
        add_project(hub_env, "app", b)
    assert link_target(hub_env.projects / "app").resolve() == a.resolve()
    (hub_env.projects / "echt").mkdir()
    with pytest.raises(ProjectError):
        add_project(hub_env, "echt", a)
    (hub_env.projects / "datei").write_text("x", encoding="utf-8")
    with pytest.raises(ProjectError):
        add_project(hub_env, "datei", a)


def test_list_projects_lines(hub_env, tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("HUB_CONTENT", str(hub_env.content))
    assert cli.main(["project", "list"]) == 0
    assert capsys.readouterr().out.strip() == "Keine Projekte."
    target = tmp_path / "App"
    target.mkdir()
    assert cli.main(["project", "add", "app", str(target), "--wiki", "seite"]) == 0
    capsys.readouterr()
    assert cli.main(["project", "list"]) == 0
    out = capsys.readouterr().out
    assert f"app -> {link_target(hub_env.projects / 'app')}" in out and "(Wiki: seite)" in out
    target.rmdir()
    cli.main(["project", "list"])
    assert "(Ziel fehlt)" in capsys.readouterr().out
    (hub_env.projects / "app").rmdir() if not (hub_env.projects / "app").is_symlink() else (hub_env.projects / "app").unlink()
    cli.main(["project", "list"])
    assert "app -> (Link fehlt) (Wiki: seite)" in capsys.readouterr().out


def test_cli_errors_in_german_exit_1(hub_env, tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("HUB_CONTENT", str(hub_env.content))
    assert cli.main(["project", "add", "Bad Name", str(tmp_path)]) == 1
    assert capsys.readouterr().err.strip()
    assert cli.main(["project", "add", "ok", str(tmp_path / "nope")]) == 1


def _git(repo, *args):
    import subprocess
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8")


def _first_commit(paths):
    (paths.content / "profil.md").write_text("# Profil\n\n## Projekte\n", encoding="utf-8")
    (paths.content / ".gitignore").write_text("projects/\n", encoding="utf-8")
    _git(paths.content, "add", "profil.md", ".gitignore")
    _git(paths.content, "commit", "-q", "-m", "start")


def test_add_project_commits_its_own_files(hub_env, tmp_path):
    _first_commit(hub_env)
    target = tmp_path / "app"
    target.mkdir()
    lines = add_project(hub_env, "app", target)
    assert _git(hub_env.content, "log", "-1", "--format=%s").stdout.strip() == "Projekt app verknüpft"
    assert _git(hub_env.content, "status", "--porcelain").stdout == ""
    assert any("committet" in ln for ln in lines)


def test_add_project_leaves_files_with_prior_changes(hub_env, tmp_path):
    _first_commit(hub_env)
    (hub_env.content / "profil.md").write_text("# Profil\n\nEigene Notiz\n\n## Projekte\n", encoding="utf-8")
    target = tmp_path / "app"
    target.mkdir()
    lines = add_project(hub_env, "app", target)
    status = _git(hub_env.content, "status", "--porcelain").stdout
    assert "profil.md" in status and "projects.json" not in status and "wiki/app.md" not in status
    assert any("profil.md" in ln and "nicht committet" in ln for ln in lines)


def test_add_project_without_commits_does_not_commit(hub_env, tmp_path):
    target = tmp_path / "app"
    target.mkdir()
    add_project(hub_env, "app", target)
    assert _git(hub_env.content, "rev-parse", "HEAD").returncode != 0
