import subprocess
from datetime import datetime, timedelta

from hub import sync


def git(*args, cwd=None):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def ident(repo):
    git("config", "user.name", "Test", cwd=repo)
    git("config", "user.email", "test@example.com", cwd=repo)


def make_remote_pair(tmp_path):
    remote = tmp_path / "remote.git"
    git("init", "-q", "--bare", "-b", "main", str(remote))
    seed = tmp_path / "seed"
    git("clone", "-q", str(remote), str(seed))
    ident(seed)
    (seed / "a.txt").write_text("eins\n", encoding="utf-8")
    git("add", "a.txt", cwd=seed)
    git("commit", "-q", "-m", "init", cwd=seed)
    git("push", "-q", "origin", "HEAD:main", cwd=seed)
    clone = tmp_path / "clone"
    git("clone", "-q", str(remote), str(clone))
    ident(clone)
    return seed, clone


def push_commit(seed, text, msg):
    (seed / "a.txt").write_text(text, encoding="utf-8")
    git("commit", "-q", "-am", msg, cwd=seed)
    git("push", "-q", "origin", "HEAD:main", cwd=seed)


def test_pull_without_remote_is_silent(hub_env, capsys):
    assert sync.pull_content(hub_env.content) is None
    out = capsys.readouterr()
    assert out.out == "" and out.err == ""


def test_pull_fetches_remote_changes(tmp_path):
    seed, clone = make_remote_pair(tmp_path)
    push_commit(seed, "zwei\n", "zwei")
    sync.pull_content(clone)
    assert (clone / "a.txt").read_text(encoding="utf-8") == "zwei\n"


def test_pull_conflict_aborts_rebase(tmp_path, capsys):
    seed, clone = make_remote_pair(tmp_path)
    push_commit(seed, "remote\n", "remote")
    (clone / "a.txt").write_text("lokal\n", encoding="utf-8")
    git("commit", "-q", "-am", "lokal", cwd=clone)
    sync.pull_content(clone)
    assert not (clone / ".git" / "rebase-merge").exists()
    assert not (clone / ".git" / "rebase-apply").exists()
    out = capsys.readouterr()
    assert out.out == "" and out.err == ""


def test_update_notice_counts_commits(tmp_path):
    seed, clone = make_remote_pair(tmp_path)
    push_commit(seed, "zwei\n", "zwei")
    push_commit(seed, "drei\n", "drei")
    notice = sync.engine_update_notice(clone, tmp_path / "state", datetime(2026, 12, 18, 10, 0))
    assert notice == 'Motor-Update verfügbar (2 Commits). Prüfen und mit "hub update" holen.'


def test_update_notice_once_per_day(tmp_path):
    seed, clone = make_remote_pair(tmp_path)
    state = tmp_path / "state"
    now = datetime(2026, 12, 18, 10, 0)
    assert sync.engine_update_notice(clone, state, now) == ""
    stamp = (state / "last-fetch").read_text(encoding="utf-8")
    push_commit(seed, "zwei\n", "zwei")
    assert sync.engine_update_notice(clone, state, now + timedelta(hours=2)) == ""
    assert (state / "last-fetch").read_text(encoding="utf-8") == stamp
    later = sync.engine_update_notice(clone, state, now + timedelta(hours=25))
    assert "1 Commits" in later
    assert (state / "last-fetch").read_text(encoding="utf-8") != stamp


def test_update_notice_empty_without_git_or_upstream(tmp_path, hub_env):
    assert sync.engine_update_notice(tmp_path / "none", tmp_path / "s", datetime(2026, 12, 18)) == ""
    assert sync.engine_update_notice(hub_env.content, tmp_path / "s2", datetime(2026, 12, 18)) == ""
