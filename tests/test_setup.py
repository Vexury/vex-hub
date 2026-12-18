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
    assert "hub.py" in text and "project add" in text and "Remote" in text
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


def test_update_leaves_content_untouched(fresh, tmp_path, monkeypatch):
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
    monkeypatch.setattr(setup, "_reinstall_fresh", lambda p: ["neu eingerichtet"])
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
    assert 'Hub-Session:' in text and "hub.py context --cwd" in text and "$HOME/vex-hub" in text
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


def _isolated_git(monkeypatch, tmp_path, identity):
    empty = tmp_path / "leere-gitconfig"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for key in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL"):
        monkeypatch.delenv(key, raising=False)
    if identity:
        for key, value in (("GIT_AUTHOR_NAME", "Test"), ("GIT_AUTHOR_EMAIL", "test@example.com"),
                           ("GIT_COMMITTER_NAME", "Test"), ("GIT_COMMITTER_EMAIL", "test@example.com")):
            monkeypatch.setenv(key, value)
    else:
        monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
        monkeypatch.setenv("GIT_CONFIG_KEY_0", "user.useConfigOnly")
        monkeypatch.setenv("GIT_CONFIG_VALUE_0", "true")


def _git_out(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8")


def test_init_commits_template_files(fresh, tmp_path, monkeypatch):
    _isolated_git(monkeypatch, tmp_path, identity=True)
    lines = setup.init(fresh, ["claude"])
    assert _git_out(fresh.content, "log", "--format=%s").stdout.strip() == "Hub angelegt"
    committed = _git_out(fresh.content, "ls-files").stdout.split()
    assert sorted(committed) == sorted(FILES)
    assert _git_out(fresh.content, "status", "--porcelain").stdout == ""
    assert any("Hub angelegt" in ln for ln in lines)


def test_init_without_identity_prints_commands(fresh, tmp_path, monkeypatch):
    _isolated_git(monkeypatch, tmp_path, identity=False)
    lines = setup.init(fresh, ["claude"])
    assert _git_out(fresh.content, "rev-parse", "HEAD").returncode != 0
    text = "\n".join(lines)
    assert "Hinweis:" in text and "user.email" in text
    add = [ln for ln in lines if f'git -C "{fresh.content.as_posix()}" add ' in ln]
    assert len(add) == 1 and sorted(add[0].split(" add ")[1].split()) == sorted(FILES)
    assert 'commit -m "Hub angelegt"' in text


def test_init_into_existing_repo_does_not_commit(hub_env):
    (hub_env.home / ".claude").mkdir()
    setup.init(hub_env, ["claude"])
    assert _git_out(hub_env.content, "rev-parse", "HEAD").returncode != 0


def _remove_hook(paths, agent_file, event):
    data = json.loads(agent_file.read_text(encoding="utf-8"))
    del data["hooks"][event]
    agent_file.write_text(json.dumps(data), encoding="utf-8")


def test_missing_pre_and_post_hooks_are_hints(fresh):
    setup.init(fresh, ["claude"])
    settings = fresh.home / ".claude" / "settings.json"
    _remove_hook(fresh, settings, "PreToolUse")
    _remove_hook(fresh, settings, "PostToolUse")
    assert claude.installed(fresh)
    lines, code = setup.doctor(fresh)
    assert code == 0
    assert any(ln.startswith("Hinweis:") and "Sperre ist ausgeschaltet" in ln for ln in lines)
    assert any(ln.startswith("Hinweis:") and "PostToolUse" in ln for ln in lines)
    setup.reinstall(fresh)
    hooks = json.loads(settings.read_text(encoding="utf-8"))["hooks"]
    assert "PreToolUse" in hooks and "PostToolUse" in hooks


def test_without_session_start_hook_not_installed(fresh):
    setup.init(fresh, ["claude"])
    _remove_hook(fresh, fresh.home / ".claude" / "settings.json", "SessionStart")
    assert not claude.installed(fresh)


def test_doctor_reports_missing_and_foreign_interpreter(fresh):
    import sys

    setup.init(fresh, ["claude"])
    claude.install(fresh, '"/kein/python-weg" "/e/hub.py"')
    lines, code = setup.doctor(fresh)
    assert code == 1
    errors = [ln for ln in lines if ln.startswith("Fehler:") and "/kein/python-weg" in ln]
    assert len(errors) == 1 and "hub init erneut ausführen" in errors[0]
    other = setup._quote(Path(sys.executable).as_posix()) + " /anders/hub.py"
    claude.install(fresh, other)
    lines, code = setup.doctor(fresh)
    assert code == 0
    hints = [ln for ln in lines if ln.startswith("Hinweis:") and "/anders/hub.py" in ln]
    assert len(hints) == 1 and "hub init erneut ausführen" in hints[0]


def test_update_reinstalls_in_fresh_process(fresh, tmp_path, monkeypatch):
    import sys

    setup.init(fresh, ["claude"])
    calls = []
    monkeypatch.setattr(setup, "_pull_engine", lambda paths: "Already up to date.")

    def fake_run(cmd, **kw):
        calls.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, 0, "Claude Code: bereits eingerichtet\n", "")

    monkeypatch.setattr(setup.subprocess, "run", fake_run)
    lines = setup.update(fresh)
    cmd, kw = calls[0]
    assert cmd == [sys.executable, str(fresh.engine / "hub.py"), "update", "--nur-einrichten"]
    assert kw["env"]["HOME"] == str(fresh.home) and kw["env"]["USERPROFILE"] == str(fresh.home)
    assert kw["env"]["HUB_CONTENT"] == str(fresh.content)
    assert "Claude Code: bereits eingerichtet" in lines


def test_update_reports_failed_reinstall(fresh, monkeypatch):
    monkeypatch.setattr(setup, "_pull_engine", lambda paths: "ok")
    monkeypatch.setattr(setup.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", "kaputt"))
    with pytest.raises(setup.SetupError, match="hub init"):
        setup.update(fresh)


def test_cli_hidden_reinstall_flag(fresh, monkeypatch, capsys):
    setup.init(fresh, ["claude"])
    _remove_hook(fresh, fresh.home / ".claude" / "settings.json", "PreToolUse")
    monkeypatch.setattr(cli, "load_paths", lambda *a, **k: fresh)
    assert cli.main(["update", "--nur-einrichten"]) == 0
    assert "PreToolUse" in json.loads((fresh.home / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
    with pytest.raises(SystemExit):
        cli.main(["update", "--help"])
    assert "nur-einrichten" not in capsys.readouterr().out


def test_reinstall_fresh_runs_real_child_in_tmp_home(fresh):
    setup.init(fresh, ["claude"])
    settings = fresh.home / ".claude" / "settings.json"
    _remove_hook(fresh, settings, "PreToolUse")
    setup._reinstall_fresh(fresh)
    assert "PreToolUse" in json.loads(settings.read_text(encoding="utf-8"))["hooks"]


def test_doctor_accepts_interpreter_from_path(fresh):
    setup.init(fresh, ["claude"])
    claude.install(fresh, "git /e/hub.py")
    lines, code = setup.doctor(fresh)
    assert not any(ln.startswith("Fehler:") and "Python für die Hooks fehlt" in ln for ln in lines)


def test_init_creates_main_branch(fresh, tmp_path, monkeypatch):
    _isolated_git(monkeypatch, tmp_path, identity=True)
    setup.init(fresh, ["claude"])
    assert _git_out(fresh.content, "symbolic-ref", "--short", "HEAD").stdout.strip() == "main"


def test_init_next_steps_use_full_command(fresh):
    lines = setup.init(fresh, ["claude"])
    step = [ln for ln in lines if "project add" in ln]
    assert step and "hub.py" in step[0] and "push -u origin main" in "\n".join(lines)


def test_project_template_has_no_wiki_links():
    text = (Path(__file__).resolve().parents[1] / "template" / "wiki" / "_template.md").read_text(encoding="utf-8")
    assert "[[" not in text
