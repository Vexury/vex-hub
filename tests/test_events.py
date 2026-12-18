import json
import types
from datetime import datetime

from hub import adapters, cli, events, sync
from hub.events import Event, Result
from hub.links import make_dir_link

NOW = datetime(2026, 12, 18, 10, 0)


def start(source="startup", sid="s-1", cwd="/nowhere"):
    return Event(kind="session_start", session_id=sid, cwd=cwd, source=source)


def write_page(hub_env, name, text):
    (hub_env.wiki / f"{name}.md").write_text(text, encoding="utf-8")


def test_session_start_contains_session_id_and_cockpit(hub_env):
    write_page(hub_env, "app", "# app\nStand: 2026-12-01\n\n## Offen\n- [ ] Release frist:2026-12-20\n")
    result = events.handle(start(), hub_env, include_profile=False, skills_dir=None, now=NOW)
    assert result.context.startswith("Hub-Session: s-1")
    assert "Release" in result.context
    assert result.deny is None


def test_session_start_resume_skips_pull(hub_env, monkeypatch):
    calls = []
    monkeypatch.setattr(sync, "pull_content", lambda content, timeout=20: calls.append(content))
    events.handle(start(source="resume"), hub_env, include_profile=False, skills_dir=None, now=NOW)
    assert calls == []
    events.handle(start(source="startup"), hub_env, include_profile=False, skills_dir=None, now=NOW)
    assert calls == [hub_env.content]


def test_profile_only_when_requested(hub_env):
    (hub_env.content / "profil.md").write_text("Ich bin Test.\n", encoding="utf-8")
    without = events.handle(start(), hub_env, include_profile=False, skills_dir=None, now=NOW)
    with_profile = events.handle(start(), hub_env, include_profile=True, skills_dir=None, now=NOW)
    assert "## Profil" not in without.context
    assert "## Profil\n\nIch bin Test." in with_profile.context


def test_session_start_includes_project_page(hub_env, tmp_path):
    real = tmp_path / "dev" / "app"
    real.mkdir(parents=True)
    hub_env.projects.mkdir()
    make_dir_link(hub_env.projects / "app", real)
    write_page(hub_env, "app", "# app\nStand: 2026-12-01\n\n## Kurzfassung\nKurz.\n")
    result = events.handle(start(cwd=str(real)), hub_env, include_profile=False, skills_dir=None, now=NOW)
    assert "# app" in result.context


def test_pre_tool_denies_and_tracks_shell(hub_env, monkeypatch):
    seen = []
    monkeypatch.setattr(events.guard, "check", lambda e: "gesperrt")
    monkeypatch.setattr(events.track, "pre", lambda content, e: seen.append(("pre", e.tool)))
    ev = Event(kind="pre_tool", session_id="s", cwd="/x", tool="shell", command="ls")
    assert events.handle(ev, hub_env, include_profile=False, skills_dir=None).deny == "gesperrt"
    ev2 = Event(kind="pre_tool", session_id="s", cwd="/x", tool="edit")
    events.handle(ev2, hub_env, include_profile=False, skills_dir=None)
    assert seen == [("pre", "shell")]


def test_post_tool_tracks(hub_env, monkeypatch):
    seen = []
    monkeypatch.setattr(events.track, "post", lambda content, e: seen.append(e.session_id))
    events.handle(Event(kind="post_tool", session_id="s9", cwd="/x"), hub_env, include_profile=False, skills_dir=None)
    assert seen == ["s9"]


def fake_adapter():
    mod = types.SimpleNamespace(
        INCLUDE_PROFILE=False,
        SKILLS_DIR=lambda home: None,
        parse=lambda name, payload: Event(kind="session_start", session_id=payload.get("id", ""), cwd="/x", source="resume"),
        render=lambda name, result: (result.context, "", 0),
    )
    return mod


def test_run_hook_uses_adapter(hub_env, monkeypatch):
    monkeypatch.setitem(adapters.ADAPTERS, "fake", fake_adapter())
    out, err, code = events.run_hook("fake", "session-start", json.dumps({"id": "abc"}), hub_env)
    assert out.startswith("Hub-Session: abc") and code == 0


def test_run_hook_swallows_exceptions(hub_env, monkeypatch):
    monkeypatch.setitem(adapters.ADAPTERS, "fake", fake_adapter())

    def boom(*a, **k):
        raise RuntimeError("kaputt")

    monkeypatch.setattr(events, "handle", boom)
    assert events.run_hook("fake", "session-start", "{}", hub_env) == ("", "", 0)
    assert events.run_hook("unknown", "session-start", "{}", hub_env) == ("", "", 0)
    monkeypatch.undo()
    monkeypatch.setitem(adapters.ADAPTERS, "fake", fake_adapter())
    assert events.run_hook("fake", "session-start", "kein json", hub_env) == ("", "", 0)


def test_context_command_prints_project_page(hub_env, tmp_path, monkeypatch, capsys):
    real = tmp_path / "dev" / "app"
    real.mkdir(parents=True)
    hub_env.projects.mkdir()
    make_dir_link(hub_env.projects / "app", real)
    write_page(hub_env, "app", "# app\nStand: 2026-12-01\n\n## Kurzfassung\nKurz.\n")
    (hub_env.content / "profil.md").write_text("Ich bin Test.\n", encoding="utf-8")
    monkeypatch.setattr(cli, "load_paths", lambda *a, **k: hub_env)
    assert cli.main(["context", "--cwd", str(real)]) == 0
    out = capsys.readouterr().out
    assert "# app" in out and "## Profil" in out and "Hub-Session" not in out


def test_guard_deny_survives_track_failure(hub_env, monkeypatch, tmp_path):
    def boom(*a, **k):
        raise RuntimeError("kaputt")

    monkeypatch.setattr(events.track, "pre", boom)
    monkeypatch.setattr(events.track, "post", boom)
    work = tmp_path / "work"
    work.mkdir()
    (work / ".env").write_text("X=1\n", encoding="utf-8")
    payloads = {
        "claude": {"session_id": "s", "cwd": str(work), "tool_name": "Bash", "tool_input": {"command": "cat .env"}},
        "codex": {"session_id": "s", "cwd": str(work), "tool_name": "Bash", "tool_input": {"command": "cat .env"}},
    }
    out, err, code = events.run_hook("claude", "pre-tool", json.dumps(payloads["claude"]), hub_env)
    assert json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"
    out, err, code = events.run_hook("codex", "pre-tool", json.dumps(payloads["codex"]), hub_env)
    assert code == 2 and ".env" in err
    assert events.run_hook("claude", "post-tool", json.dumps(payloads["claude"]), hub_env) == ("", "", 0)


def link_app(hub_env, tmp_path, text):
    real = tmp_path / "dev" / "app"
    real.mkdir(parents=True)
    hub_env.projects.mkdir()
    make_dir_link(hub_env.projects / "app", real)
    write_page(hub_env, "app", text)
    return real


def test_hub_lines_follow_session_id(hub_env):
    from hub import setup

    lines = events.handle(start(), hub_env, include_profile=False, skills_dir=None, now=NOW).context.splitlines()
    assert lines[0] == "Hub-Session: s-1"
    assert lines[1] == f"Hub: {hub_env.content.as_posix()}"
    assert lines[2] == f"Hub-Befehl: {setup.command_prefix(hub_env)}"


def test_context_command_has_hub_lines(hub_env, monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_paths", lambda *a, **k: hub_env)
    assert cli.main(["context", "--cwd", str(hub_env.home)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == f"Hub: {hub_env.content.as_posix()}" and out[1].startswith("Hub-Befehl: ")


def test_failing_part_is_skipped(hub_env, tmp_path, monkeypatch):
    real = link_app(hub_env, tmp_path, "# app\nStand: 2026-12-01\n\n## Kurzfassung\nKurz.\n")

    def boom(*a, **k):
        raise RuntimeError("kaputt")

    monkeypatch.setattr(events.cockpit, "brief", boom)
    monkeypatch.setattr(events.sync, "engine_update_notice", boom)
    monkeypatch.setattr(events.sync, "pull_content", boom)
    monkeypatch.setattr(events, "_link_skills", boom)
    result = events.handle(start(cwd=str(real)), hub_env, include_profile=False, skills_dir=tmp_path / "skills", now=NOW)
    assert result.context.startswith("Hub-Session: s-1") and "# app" in result.context


def test_invalid_done_month_still_delivers_page(hub_env, tmp_path, monkeypatch, capsys):
    real = link_app(hub_env, tmp_path, "# app\nStand: 2026-12-01\n\n## Offen\n- [ ] Miete monatlich zum 10. erledigt:2026-13\n")
    result = events.handle(start(cwd=str(real)), hub_env, include_profile=False, skills_dir=None, now=NOW)
    assert "# app" in result.context and "Miete" in result.context
    monkeypatch.setattr(cli, "load_paths", lambda *a, **k: hub_env)
    assert cli.main(["context", "--cwd", str(real)]) == 0
    out = capsys.readouterr()
    assert "# app" in out.out and "Traceback" not in out.err


def big_page():
    facts = "".join(f"- Fakt {i} " + "y" * 90 + "\n" for i in range(110))
    return ("# app\nStand: 2026-12-01\n\n## Kurzfassung\nKurztext der App.\n\n## Fakten\n" + facts
            + "\n## Offen\n- [ ] Offener Punkt eins\n- [ ] Offener Punkt zwei\n\n## Fallen und Gelerntes\n- Falle\n")


def test_claude_budget_keeps_open_section(hub_env, tmp_path):
    text = big_page()
    assert 10_500 < len(text.encode("utf-8")) < 12_000
    real = link_app(hub_env, tmp_path, text)
    payload = json.dumps({"session_id": "s", "cwd": str(real), "source": "resume"})
    out, _, _ = events.run_hook("claude", "session-start", payload, hub_env)
    context = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert len(context) <= adapters.claude.CONTEXT_BUDGET == 9500
    assert "Kurztext der App." in context and "- [ ] Offener Punkt zwei" in context and "Fakt 50 " not in context
    assert context.splitlines()[-1] == f"(gekürzt, ganze Seite: {(hub_env.wiki / 'app.md').as_posix()})"


def test_codex_budget_keeps_profile_and_open(hub_env, tmp_path):
    real = link_app(hub_env, tmp_path, big_page())
    (hub_env.content / "profil.md").write_text("# Profil\n- Ich bin Testperson.\n", encoding="utf-8")
    payload = json.dumps({"session_id": "s", "cwd": str(real), "source": "resume"})
    out, _, _ = events.run_hook("codex", "session-start", payload, hub_env)
    context = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert len(context) <= adapters.codex.CONTEXT_BUDGET == 8000
    assert "Ich bin Testperson." in context and "- [ ] Offener Punkt eins" in context


def test_budget_is_hard_even_for_huge_summary(hub_env, tmp_path):
    text = "# app\nStand: 2026-12-01\n\n## Kurzfassung\n" + "".join(f"Satz {i} " + "z" * 90 + "\n" for i in range(200))
    real = link_app(hub_env, tmp_path, text)
    (hub_env.content / "profil.md").write_text("Profil\n" * 300, encoding="utf-8")
    for i in range(40):
        write_page(hub_env, f"p{i}", f"# p{i}\nStand: 2026-12-01\n\n## Offen\n- [ ] Aufgabe {i} " + "w" * 80 + " frist:2026-12-20\n")
    context = events.build_context(start(cwd=str(real)), hub_env, include_profile=True, now=NOW, budget=3000)
    assert len(context) <= 3000 and context.startswith("Hub-Session: s-1")
    assert context.splitlines()[-1].startswith("(gekürzt, ")
