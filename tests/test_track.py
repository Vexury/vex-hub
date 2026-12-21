import subprocess
import time

from hub.events import Event
from hub.track import post, pre, session_files


def repo(hub_env):
    c = hub_env.content
    (c / "wiki" / "a.md").write_text("a\n", encoding="utf-8")
    (c / "wiki" / "b.md").write_text("b\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(c), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(c), "commit", "-qm", "init"], check=True)
    return c


def ev(tool, sid="s1", cwd=".", paths=(), tid="t1"):
    return Event("post_tool", sid, str(cwd), tool=tool, paths=list(paths), tool_use_id=tid)


def test_edit_records_content_files_only(hub_env, tmp_path):
    c = repo(hub_env)
    post(c, ev("edit", paths=[str(c / "wiki" / "a.md")]))
    post(c, ev("edit", paths=[str(tmp_path / "elsewhere.md")]))
    post(c, ev("edit", paths=[str(c / "wiki" / "a.md"), str(c / ".git" / "config")]))
    assert session_files(c, "s1") == ["wiki/a.md"]


def test_shell_records_only_files_changed_during_the_call(hub_env):
    c = repo(hub_env)
    (c / "wiki" / "b.md").write_text("fremd\n", encoding="utf-8")
    pre(c, ev("shell"))
    time.sleep(0.01)
    (c / "wiki" / "a.md").write_text("eigen\n", encoding="utf-8")
    (c / "wiki" / "neu.md").write_text("neu\n", encoding="utf-8")
    post(c, ev("shell"))
    assert sorted(session_files(c, "s1")) == ["wiki/a.md", "wiki/neu.md"]
    assert not list((c / ".git" / "session-files").glob("*.pre"))


def test_read_tool_and_missing_repo_are_noops(hub_env, tmp_path):
    c = repo(hub_env)
    pre(c, ev("read"))
    post(c, ev("read", paths=[str(c / "wiki" / "a.md")]))
    assert session_files(c, "s1") == []
    plain = tmp_path / "plain"
    plain.mkdir()
    pre(plain, ev("shell"))
    post(plain, ev("edit", paths=[str(plain / "x.md")]))
    assert not (plain / ".git").exists()
    assert session_files(plain, "s1") == []


def test_session_id_is_sanitised(hub_env):
    c = repo(hub_env)
    post(c, ev("edit", sid="../x/y", paths=[str(c / "wiki" / "a.md")]))
    assert session_files(c, "../x/y") == ["wiki/a.md"]
    assert (c / ".git" / "session-files" / "xy.txt").exists()


def test_old_lists_are_pruned(hub_env):
    import os
    c = repo(hub_env)
    post(c, ev("edit", sid="alt", paths=[str(c / "wiki" / "a.md")]))
    old = c / ".git" / "session-files" / "alt.txt"
    t = time.time() - 8 * 86400
    os.utime(old, (t, t))
    pre(c, ev("shell", sid="neu"))
    assert not old.exists()


def test_relative_paths_resolve_against_event_cwd(hub_env, tmp_path, monkeypatch):
    c = repo(hub_env)
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.chdir(other)
    post(c, ev("edit", cwd=c / "wiki", paths=["a.md"]))
    assert session_files(c, "s1") == ["wiki/a.md"]


def test_git_timeout_leaves_tracking_silent(hub_env, monkeypatch):
    c = repo(hub_env)

    monkeypatch.setattr("hub.track.gitrun.git", lambda *a, **k: None)
    pre(c, ev("shell"))
    (c / "wiki" / "a.md").write_text("neu\n", encoding="utf-8")
    post(c, ev("shell"))
    assert session_files(c, "s1") == []


def test_umlaut_paths_recorded_and_listed(hub_env):
    c = repo(hub_env)
    pre(c, ev("shell"))
    time.sleep(0.01)
    (c / "wiki" / "Ápfel.md").write_text("neu\n", encoding="utf-8")
    (c / "wiki" / "küche.md").write_text("neu\n", encoding="utf-8")
    post(c, ev("shell"))
    assert sorted(session_files(c, "s1")) == sorted(["wiki/Ápfel.md", "wiki/küche.md"])


def test_prune_tolerates_vanishing_files(hub_env, monkeypatch):
    from pathlib import Path

    from hub import track

    c = repo(hub_env)
    d = c / ".git" / "session-files"
    d.mkdir(exist_ok=True)
    (d / "weg.txt").write_text("x\n", encoding="utf-8")
    real_stat = Path.stat

    def vanish(self, *a, **k):
        if self.name == "weg.txt":
            raise FileNotFoundError(self)
        return real_stat(self, *a, **k)

    monkeypatch.setattr(Path, "stat", vanish)
    track._prune(c)


def test_session_list_uses_lf_line_endings(hub_env):
    c = repo(hub_env)
    post(c, ev("edit", paths=[str(c / "wiki" / "a.md")]))
    post(c, ev("edit", paths=[str(c / "wiki" / "b.md")], tid="t2"))
    raw = (c / ".git" / "session-files" / "s1.txt").read_bytes()
    assert raw == b"wiki/a.md\nwiki/b.md\n"
