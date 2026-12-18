import json
import os

from hub.context import page_text, project_context, project_for, wiki_page_for
from hub.links import make_dir_link


def test_project_for_matches_subdir_and_longest_prefix(tmp_path):
    projects = tmp_path / "projects"
    (projects / "engine").mkdir(parents=True)
    (projects / "engine-demo").mkdir()
    assert project_for(str(projects / "engine" / "src"), projects) == "engine"
    assert project_for(str(projects / "engine-demo"), projects) == "engine-demo"
    assert project_for(str(tmp_path / "elsewhere"), projects) is None
    assert project_for(str(tmp_path), tmp_path / "missing") is None


def test_wiki_page_for_uses_mapping_then_name(tmp_path):
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    (wiki / "games.md").write_text("x", encoding="utf-8")
    (wiki / "engine.md").write_text("x", encoding="utf-8")
    mapping = tmp_path / "map.json"
    mapping.write_text(json.dumps({"jam-a": "games"}), encoding="utf-8")
    assert wiki_page_for("jam-a", mapping, wiki) == wiki / "games.md"
    assert wiki_page_for("engine", mapping, wiki) == wiki / "engine.md"
    assert wiki_page_for("unknown", mapping, wiki) is None


def test_page_text_shortens_large_pages_to_summary_and_open(tmp_path):
    page = tmp_path / "gross.md"
    page.write_text("# G\nStand: 2026-09-28\n\n## Kurzfassung\nKurz.\n\n## Fakten\n- " + "x" * 200 + "\n\n## Offen\n- [ ] tun\n", encoding="utf-8")
    assert page_text(page, max_bytes=10_000) == page.read_text(encoding="utf-8").rstrip()
    out = page_text(page, max_bytes=100)
    assert "Kurz." in out and "- [ ] tun" in out and "x" * 200 not in out
    assert out.startswith("# G\nStand: 2026-09-28") and "gekürzt" in out


def test_project_for_via_link_path_and_case(tmp_path):
    real = tmp_path / "dev" / "App"
    real.mkdir(parents=True)
    projects = tmp_path / "hub" / "projects"
    projects.mkdir(parents=True)
    make_dir_link(projects / "app", real)
    assert project_for(str(real / "src"), projects) == "app"
    assert project_for(str(projects / "app" / "src"), projects) == "app"
    if os.name == "nt":
        assert project_for(str(real).lower(), projects) == "app"


def test_longest_path_wins(tmp_path):
    outer = tmp_path / "dev" / "outer"
    inner = outer / "sub" / "inner"
    inner.mkdir(parents=True)
    projects = tmp_path / "projects"
    projects.mkdir()
    make_dir_link(projects / "outer", outer)
    make_dir_link(projects / "inner", inner)
    assert project_for(str(inner / "x"), projects) == "inner"
    assert project_for(str(outer / "sub"), projects) == "outer"


def test_large_page_cut_to_summary_and_open(tmp_path):
    page = tmp_path / "riesig.md"
    body = "".join(f"- Fakt {i} " + "y" * 80 + "\n" for i in range(400))
    page.write_text("# R\nStand: 2026-12-01\n\n## Kurzfassung\nKurztext.\n\n## Fakten\n" + body + "\n## Offen\n- [ ] erledigen\n", encoding="utf-8")
    assert len(page.read_bytes()) > 31_000
    out = page_text(page)
    assert "Kurztext." in out and "- [ ] erledigen" in out and "Fakt 5 " not in out
    last = out.splitlines()[-1]
    assert last.startswith("(Seite hat 3") and "Kurzfassung und Offen gekürzt" in last
    assert "wiki/riesig.md" in last


def test_project_context_header_and_missing_page(tmp_path):
    from hub.paths import HubPaths

    content = tmp_path / "hub"
    (content / "wiki").mkdir(parents=True)
    real = tmp_path / "dev" / "app"
    real.mkdir(parents=True)
    paths = HubPaths(engine=tmp_path, content=content, home=tmp_path)
    (content / "projects").mkdir()
    make_dir_link(content / "projects" / "app", real)
    assert project_context(paths, str(tmp_path / "anderswo")) == ""
    out = project_context(paths, str(real))
    assert out == "Projekt app erkannt, aber keine Wiki-Seite dafür (projects.json prüfen)."
    (content / "wiki" / "app.md").write_text("# App\nInhalt\n", encoding="utf-8")
    out = project_context(paths, str(real))
    assert out.startswith("Wiki-Seite zum Projekt app (wiki/app.md, beim Session-Start geladen). Änderungen über den Skill sync-wiki.\n\n# App")
