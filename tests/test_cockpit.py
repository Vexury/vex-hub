import subprocess
from datetime import date

from hub import cli, cockpit
from hub.wiki import load

TODAY = date(2026, 9, 4)


def page(tmp, name, body):
    (tmp / f"{name}.md").write_text(body, encoding="utf-8")
    return tmp


def no_uncommitted(monkeypatch):
    monkeypatch.setattr(cockpit, "uncommitted", lambda repo: [])


def test_brief_lists_overdue_and_next_30_days_only(tmp_path, monkeypatch):
    no_uncommitted(monkeypatch)
    page(tmp_path, "a", "# A\nStand: 2026-09-04\n## Offen\n- [ ] alt frist:2026-09-01\n- [ ] bald frist:2026-09-20\n- [ ] Call termin:2026-09-07\n- [ ] spät frist:2026-12-01\n")
    out = cockpit.brief(load(tmp_path), TODAY, tmp_path, days=30)
    assert "alt" in out and "bald" in out and "spät" not in out
    assert "überfällig" in out and "in 16 Tagen" in out
    assert "[a] Termin: Call" in out


def test_brief_empty_when_nothing_due(tmp_path, monkeypatch):
    no_uncommitted(monkeypatch)
    page(tmp_path, "a", "# A\nStand: 2026-09-04\n## Offen\n- [ ] spät frist:2026-12-01\n")
    assert cockpit.brief(load(tmp_path), TODAY, tmp_path, days=30) == ""


def test_brief_more_deadlines_hint_points_to_full(tmp_path, monkeypatch):
    no_uncommitted(monkeypatch)
    body = "# A\nStand: 2026-09-04\n## Offen\n" + "".join(f"- [ ] Punkt {i} frist:2026-09-{10 + i}\n" for i in range(7))
    page(tmp_path, "a", body)
    out = cockpit.brief(load(tmp_path), TODAY, tmp_path, limit=5)
    assert "... 2 weitere, siehe hub cockpit --full" in out


def init_repo(path):
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    for k, v in (("user.name", "Test"), ("user.email", "test@example.com")):
        subprocess.run(["git", "-C", str(path), "config", k, v], check=True)


def test_uncommitted_lists_new_and_modified_files_but_not_ignored(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    init_repo(repo)
    (repo / ".gitignore").write_text("*.log\n", encoding="utf-8")
    (repo / "alt.md").write_text("a", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "i"], check=True)
    (repo / "alt.md").write_text("b", encoding="utf-8")
    (repo / "neu.jpg").write_text("x", encoding="utf-8")
    (repo / "x.log").write_text("x", encoding="utf-8")
    assert sorted(cockpit.uncommitted(repo)) == ["alt.md", "neu.jpg"]
    monkeypatch.setattr(cockpit, "uncommitted", lambda r: ["neu.jpg"])
    wiki = tmp_path / "w"
    wiki.mkdir()
    page(wiki, "a", "# A\nStand: 2026-09-04\n## Offen\n- [ ] nichts\n")
    lines = cockpit.brief(load(wiki), TODAY, repo).splitlines()
    assert lines[0] == "Nicht committet im Hub (1, mit end-session oder git committen; end-session nimmt nur Dateien der eigenen Session):"
    assert lines[1] == "- neu.jpg"


def test_uncommitted_outside_git_repo_is_empty(tmp_path):
    assert cockpit.uncommitted(tmp_path / "fehlt") == []


DEPS = "# A\nStand: 2026-09-04\n## Offen\n- [ ] Anstellung entscheiden id:anstellung\n- [ ] Kammer informieren wartet:anstellung frist:2026-09-30\n- [ ] Gewerbe anmelden wartet:anstellung frist:2026-09-08\n- [ ] Fragebogen auswerten wartet:kunde\n- [x] Angebot holen id:angebot\n- [ ] Vergleichen wartet:angebot\n"


def test_brief_hides_far_blocked_deadlines_and_groups_waiting(tmp_path, monkeypatch):
    no_uncommitted(monkeypatch)
    page(tmp_path, "a", DEPS)
    text = cockpit.brief(load(tmp_path), TODAY, tmp_path)
    assert "Kammer informieren" not in text.split("Jetzt dran")[0]
    assert "wartet:anstellung Gewerbe anmelden" in text
    assert "Vergleichen wartet:angebot (Blocker angebot erledigt" in text
    assert "- anstellung ([a] Anstellung entscheiden id:anstellung): 2 Punkte" in text
    assert "- kunde (extern): 1 Punkt" in text


def test_full_has_sections_and_maintenance(tmp_path):
    page(tmp_path, "a", "# A\nStand: 2026-05-01\n## Offen\n- [ ] eins frist:2026-09-10\n- [ ] zwei\n- siehe [[nope]]\n")
    out = cockpit.full(load(tmp_path), TODAY, tmp_path)
    assert "# Fristen" in out and "# Offene Punkte" in out and "## a (2)" in out
    assert "Stand älter als 60 Tage: a (2026-05-01)" in out
    assert "Toter Link in a: [[nope]]" in out


def test_full_without_findings_lists_none(tmp_path):
    page(tmp_path, "a", "# A\nStand: 2026-09-01\n")
    out = cockpit.full(load(tmp_path), TODAY, tmp_path)
    assert "- keine" in out
    assert out.endswith("# Wartung\n- nichts")


def test_cli_cockpit_prints_brief_and_full(hub_env, capsys, monkeypatch):
    monkeypatch.setenv("HUB_CONTENT", str(hub_env.content))
    page(hub_env.wiki, "a", "# A\nStand: 2026-09-04\n## Offen\n- [ ] bald frist:2026-09-20\n")
    assert cli.main(["cockpit", "--today", "2026-09-04"]) == 0
    out = capsys.readouterr().out
    assert "bald" in out and "Fristen aus dem Hub-Wiki" in out
    assert cli.main(["cockpit", "--full", "--today", "2026-09-04"]) == 0
    assert "# Offene Punkte" in capsys.readouterr().out


def test_cli_cockpit_silent_without_wiki(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("HUB_CONTENT", str(tmp_path / "leer"))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    assert cli.main(["cockpit"]) == 0
    assert capsys.readouterr().out == ""


def test_full_long_line_message_keeps_commas(tmp_path):
    page(tmp_path, "a,b", "# A\nStand: 2026-09-01\n## Fakten\n- " + "x" * 1300 + "\n")
    out = cockpit.full(load(tmp_path), TODAY, tmp_path)
    assert "- Logbuch-Verdacht, Zeile über 1.200 Zeichen: a,b:4 (1302 Zeichen), auf den aktuellen Stand verdichten" in out


def test_uncommitted_lists_umlaut_names_unquoted(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    init_repo(repo)
    (repo / "Ápfel.md").write_text("a", encoding="utf-8")
    (repo / "küche.md").write_text("b", encoding="utf-8")
    assert sorted(cockpit.uncommitted(repo)) == sorted(["Ápfel.md", "küche.md"])


def test_brief_summarises_maintenance(tmp_path, monkeypatch):
    no_uncommitted(monkeypatch)
    page(tmp_path, "a", "# A\nStand: 2026-09-04\n## Fakten\n- siehe [[nope]] und [[weg]]\n- " + "x" * 31_000 + "\n")
    out = cockpit.brief(load(tmp_path), TODAY, tmp_path)
    assert out.splitlines()[-1] == "Wartung: 2 tote Links, 1 überlange Zeile, 1 Seite über 30 KB (hub cockpit --full)"


def test_full_reports_bad_markers(tmp_path):
    page(tmp_path, "a", "# A\nStand: 2026-09-01\n## Offen\n- [ ] Miete monatlich zum 10. erledigt:2026-13\n")
    assert "- Ungültiger Marker in a: erledigt:2026-13" in cockpit.full(load(tmp_path), TODAY, tmp_path)
