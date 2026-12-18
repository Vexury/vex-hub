import hashlib
import json
import re
import subprocess
from pathlib import Path

import pytest

from hub import cli, projects, setup
from hub.adapters import ADAPTERS, claude
from hub.paths import HubPaths

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "template"
FILES = ["AGENTS.md", "CLAUDE.md", "profil.md", "projects.json", ".gitignore", "skills/.gitkeep", "wiki/_template.md", "wiki/beispiel-app.md", "wiki/steuer.md"]


@pytest.fixture
def fresh(tmp_path):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    return HubPaths(engine=ROOT, content=home / "neu", home=home)


def snapshot(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*")) if p.is_file() and ".git" not in p.relative_to(root).parts}


def test_init_creates_content_from_template(hub_env):
    paths = HubPaths(engine=ROOT, content=hub_env.home / "frisch", home=hub_env.home)
    (hub_env.home / ".claude").mkdir()
    lines = setup.init(paths, ["claude"])
    for name in FILES:
        assert (paths.content / name).read_bytes() == (TEMPLATE / name).read_bytes()
    assert (paths.content / ".git").exists()
    assert json.loads(paths.config_file.read_text(encoding="utf-8"))["content"] == paths.content.as_posix()
    assert claude.installed(paths)
    text = "\n".join(lines)
    assert "hub project add" in text and "Remote" in text
    assert sum("angelegt" in ln for ln in lines) >= len(FILES)


def test_init_never_overwrites_user_files(fresh):
    setup.init(fresh, ["claude"])
    profile = fresh.content / "profil.md"
    profile.write_text("# Mein Profil\n", encoding="utf-8")
    before = snapshot(fresh.content)
    setup.init(fresh, ["claude"])
    assert profile.read_text(encoding="utf-8") == "# Mein Profil\n"
    assert snapshot(fresh.content) == before


def test_init_without_agent_dirs_fails_with_hint(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    paths = HubPaths(engine=ROOT, content=home / "neu", home=home)
    with pytest.raises(setup.SetupError, match="--agents"):
        setup.init(paths, [])
    assert not paths.content.exists()


def test_init_unknown_agent_fails(fresh):
    with pytest.raises(setup.SetupError, match="gemini"):
        setup.init(fresh, ["gemini"])


def test_init_detects_agent_dirs(fresh):
    (fresh.home / ".codex").mkdir()
    setup.init(fresh, [])
    assert ADAPTERS["claude"].installed(fresh) and ADAPTERS["codex"].installed(fresh)


def test_init_keeps_existing_git_repo(hub_env):
    (hub_env.home / ".claude").mkdir()
    head = subprocess.run(["git", "-C", str(hub_env.content), "rev-parse", "--git-dir"], capture_output=True, text=True).stdout
    setup.init(hub_env, ["claude"])
    assert subprocess.run(["git", "-C", str(hub_env.content), "rev-parse", "--git-dir"], capture_output=True, text=True).stdout == head
    assert (hub_env.content / "AGENTS.md").is_file()


def test_init_without_git_fails(fresh, monkeypatch):
    monkeypatch.setattr(setup.shutil, "which", lambda name: None)
    with pytest.raises(setup.SetupError, match="git"):
        setup.init(fresh, ["claude"])


def test_cli_init_content_override_and_error(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("HUB_CONTENT", raising=False)
    assert cli.main(["init", "--content", str(tmp_path / "x" / ".." / "inhalt"), "--agents", "claude"]) == 0
    assert (tmp_path / "inhalt" / "AGENTS.md").is_file()
    assert json.loads((home / ".hub" / "config.json").read_text(encoding="utf-8"))["content"] == (tmp_path / "inhalt").resolve().as_posix()
    capsys.readouterr()
    assert cli.main(["init", "--agents", "gemini"]) == 1
    err = capsys.readouterr().err
    assert "gemini" in err and "Traceback" not in err


def test_doctor_ok_after_init(fresh):
    setup.init(fresh, ["claude"])
    lines, code = setup.doctor(fresh)
    assert code == 0
    assert not any(ln.startswith("Fehler:") for ln in lines)
    assert all(ln.split(":")[0] in ("OK", "Hinweis", "Fehler") for ln in lines)
    assert any(ln.startswith("OK: Claude") or "claude" in ln.lower() for ln in lines)


def test_doctor_reports_template_diff_as_hint(fresh):
    setup.init(fresh, ["claude"])
    (fresh.content / "AGENTS.md").write_text("# Eigene Regeln\n", encoding="utf-8")
    (fresh.content / "profil.md").write_text("# Anders\n", encoding="utf-8")
    lines, code = setup.doctor(fresh)
    assert code == 0
    hints = [ln for ln in lines if "weicht von der Vorlage ab" in ln]
    assert hints == ["Hinweis: AGENTS.md weicht von der Vorlage ab (gehört dir, wird nie überschrieben)."]


def test_doctor_reports_missing_content_repo(tmp_path):
    paths = HubPaths(engine=ROOT, content=tmp_path / "weg", home=tmp_path)
    lines, code = setup.doctor(paths)
    assert code == 1
    assert any(ln.startswith("Fehler:") and "Inhalts-Repo" in ln for ln in lines)


def test_doctor_reports_broken_project_link(fresh, tmp_path):
    setup.init(fresh, ["claude"])
    target = tmp_path / "app"
    target.mkdir()
    projects.add_project(fresh, "app", target)
    assert setup.doctor(fresh)[1] == 0
    target.rmdir()
    lines, code = setup.doctor(fresh)
    assert code == 1
    assert any(ln.startswith("Fehler:") and "app" in ln for ln in lines)


def test_doctor_reports_uninstalled_agent(fresh):
    lines, code = setup.doctor(fresh)
    assert code == 1
    assert any(ln.startswith("Fehler:") for ln in lines)


def _git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args], cwd=cwd, check=True, capture_output=True)


def test_update_leaves_content_untouched(fresh, tmp_path):
    setup.init(fresh, ["claude"])
    before = snapshot(fresh.content)
    origin = tmp_path / "origin"
    origin.mkdir()
    _git("init", "-q", cwd=origin)
    (origin / "a.txt").write_text("1", encoding="utf-8")
    _git("add", "a.txt", cwd=origin)
    _git("commit", "-q", "-m", "eins", cwd=origin)
    clone = tmp_path / "engine"
    subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True)
    (origin / "a.txt").write_text("2", encoding="utf-8")
    _git("commit", "-q", "-am", "zwei", cwd=origin)
    paths = HubPaths(engine=clone, content=fresh.content, home=fresh.home)
    lines = setup.update(paths)
    assert (clone / "a.txt").read_text(encoding="utf-8") == "2"
    assert snapshot(fresh.content) == before
    assert lines


def test_update_without_git_clone_fails(fresh, tmp_path):
    engine = tmp_path / "kein-klon"
    engine.mkdir()
    paths = HubPaths(engine=engine, content=fresh.content, home=fresh.home)
    with pytest.raises(setup.SetupError, match="Fehler"):
        setup.update(paths)


def test_template_contains_no_personal_data():
    files = [p for p in TEMPLATE.rglob("*") if p.is_file()]
    assert files
    for p in files:
        text = p.read_text(encoding="utf-8")
        for mail in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text):
            assert mail.endswith(("@example.com", "@example.org")), (p, mail)
        assert not re.search(r"[A-Za-z]:[/\\]", text), p
        assert not re.search(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", text), p
        assert "\u2014" not in text, p


def test_agents_md_is_short_and_has_fallback():
    text = (TEMPLATE / "AGENTS.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) < 60
    assert 'Hub-Session:' in text and "hub.py context --cwd" in text and "$HOME/hub-motor" in text
    assert "`Hub:`" in text and "`Hub-Befehl:`" in text
    assert "sync-wiki" in text and "end-session" in text
    assert (TEMPLATE / "CLAUDE.md").read_text(encoding="utf-8").strip() == "@AGENTS.md"


def test_template_wiki_parses_with_real_wiki_code():
    from datetime import date

    from hub import wiki

    pages = wiki.load(TEMPLATE / "wiki")
    today = date(2026, 2, 5)
    fristen = [d for d in wiki.deadlines(pages, today) if "monatlich" not in d.text]
    assert sorted(d.date for d in fristen) == [date(2099, 3, 1), date(2099, 7, 31)]
    assert not any(d.overdue for d in wiki.deadlines(pages, today))
    monthly = [t for t in wiki.tasks(pages) if "monatlich zum 10." in t.text]
    assert len(monthly) == 1 and monthly[0].ids == ["belege"]
    deps = wiki.dependencies(pages)
    assert len(deps) == 1 and deps[0].slug == "belege" and deps[0].state == "offen" and deps[0].blocker == monthly[0]
    by_name = {p.name: p for p in pages}
    assert "[[steuer]]" in "\n".join(by_name["beispiel-app"].lines)
    assert "[[beispiel-app]]" in "\n".join(by_name["steuer"].lines)
    m = wiki.maintenance(pages, today, TEMPLATE / "wiki")
    assert m.missing_links == [] and m.stale == [] and m.duplicate_ids == []
