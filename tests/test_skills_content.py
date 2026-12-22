from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parent.parent
FORBIDDEN = ["ListAgents", "NAS", "gegenprobe", "auslagern", "pruefen.py", "global.md", "~/.claude",
             "Mor" + "itz", "vexury", "Vexury", "Edit oder Write", "Hintergrund-Agent"]


def _text(name):
    return (ENGINE / "skills" / name / "SKILL.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["sync-wiki", "end-session"])
def test_skill_frontmatter_and_no_private_references(name):
    text = _text(name)
    assert text.startswith("---\nname: " + name)
    head = text.split("---\n")[1]
    assert [ln.split(":")[0] for ln in head.strip().splitlines()] == ["name", "description"]
    for word in FORBIDDEN:
        assert word not in text
    assert "\u2014" not in text
    assert len(text.splitlines()) < 120


def test_end_session_never_stages_everything():
    text = _text("end-session")
    assert "add -A" not in text and "add ." not in text
    assert "Hub-Session:" in text and "session-files" in text


def test_end_session_foreign_changes_do_not_block_closing():
    assert "Fremde Änderungen im Hub verhindern `Kannst schließen.` nicht" in _text("end-session")


def test_end_session_without_own_changes_does_not_ask():
    assert "Fehlt nur die Datei und hat diese Session nach ihrem eigenen Verlauf nichts im Hub geändert" in _text("end-session")


def test_sync_wiki_limits_match_engine():
    from hub import wiki
    text = _text("sync-wiki")
    assert f"{wiki.MAX_LINE:,}".replace(",", ".") in text
    assert f"{wiki.MAX_ENTRIES} Einträge" in text
    assert f"{wiki.MAX_PAGE_BYTES // 1000} KB" in text


def test_skills_are_agent_neutral_and_robust():
    sync, end = _text("sync-wiki"), _text("end-session")
    for text in (sync, end):
        assert '"/' not in text
    assert ".git/session-files/" in sync
    assert "git push -u" in end
    assert "git pull --rebase --autostash" in end and "git rebase --abort" in end
    assert "Nur Marker und `monatlich zum N.` zählen im Cockpit" in sync
    assert "ungewöhnlich frische" not in sync


@pytest.mark.parametrize("name", ["sync-wiki", "end-session"])
def test_skills_use_hub_lines(name):
    text = _text(name)
    assert "`Hub: <pfad>`" in text and "`Hub-Befehl:`" in text
    assert "<Hub-Befehl> cockpit --full" in text
