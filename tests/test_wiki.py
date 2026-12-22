from datetime import date

from hub import wiki
from hub.wiki import deadlines, dependencies, find_dates, load, maintenance

TODAY = date(2026, 9, 4)


def page(tmp, name, body):
    (tmp / f"{name}.md").write_text(body, encoding="utf-8")
    return tmp


def test_parse_dates_both_formats_and_month_names():
    assert find_dates("bis 30.06.2027 nachweisen") == [(date(2027, 6, 30), "bis", False)]
    assert find_dates("Am 2026-09-04 angefragt, bis ca. 2026-09-11 nachhaken") == [
        (date(2026, 9, 4), "am", False), (date(2026, 9, 11), "bis", False)]
    assert find_dates("Bis Januar 2027: Antrag") == [(date(2027, 1, 1), "bis", True)]


def test_load_handles_bom_and_crlf(tmp_path):
    (tmp_path / "a.md").write_bytes("\ufeff# A\r\nStand: 2026-01-05\r\n\r\n## Offen\r\n- [ ] Steuer frist:2026-02-01\r\n".encode("utf-8"))
    pages = load(tmp_path)
    assert pages[0].stand == date(2026, 1, 5)
    assert pages[0].sections["Offen"] == ["- [ ] Steuer frist:2026-02-01"]
    assert deadlines(pages, date(2026, 1, 10))[0].date == date(2026, 2, 1)


def test_files_starting_with_underscore_are_skipped(tmp_path):
    page(tmp_path, "_template", "# T\n## Offen\n- [ ] Nächster Schritt frist:2026-10-01\n")
    page(tmp_path, "a", "# A\nStand: 2026-09-04\n")
    assert [p.name for p in load(tmp_path)] == ["a"]


def test_deadlines_only_from_markers(tmp_path):
    page(tmp_path, "a", "# A\nStand: 2026-09-04\n\n## Fakten\n- Versicherung endet 30.04.2027, Kasse melden frist:2027-04-30.\n- Alte Frist frist:2026-08-01 im Fakt.\n- Vertrag läuft bis 30.05.2027.\n\n## Offen\n- [ ] Nachhaken frist:2026-09-11\n- [ ] Überfällig frist:2026-09-01\n- [ ] Call termin:2026-09-10\n- [ ] Vergangener Call termin:2026-09-01\n- [ ] Ohne Marker bis 2026-09-20\n- [x] Erledigt frist:2026-09-12\n")
    got = [(d.date, d.overdue, d.kind) for d in deadlines(load(tmp_path), TODAY)]
    assert got == [
        (date(2026, 9, 1), True, "frist"),
        (date(2026, 9, 10), False, "termin"),
        (date(2026, 9, 11), False, "frist"),
        (date(2027, 4, 30), False, "frist"),
    ]


def test_unmarked_dates_land_in_maintenance(tmp_path):
    page(tmp_path, "a", "# A\nStand: 2026-09-04\n## Fakten\n- Vertrag läuft bis 30.05.2027.\n## Offen\n- [ ] Ohne Marker bis 2026-09-20\n- [ ] Mit Marker bis 20.09.2026 frist:2026-09-20\n- [ ] Anforderung vom 26.06.2026 erledigen\n- [ ] Rechnung, monatlich zum 5.\n")
    m = maintenance(load(tmp_path), TODAY, tmp_path)
    assert [(d.date, d.text) for d in m.unmarked] == [(date(2026, 9, 20), "Ohne Marker bis 2026-09-20")]


def test_monthly_recurring_open_item_rolls_to_next_occurrence(tmp_path):
    page(tmp_path, "a", "# A\nStand: 2026-09-04\n## Offen\n- [ ] Rechnung stellen, monatlich zum 5.\n- [ ] Miete prüfen, monatlich zum 1.\n")
    pages = load(tmp_path)
    assert [(d.date, d.overdue) for d in deadlines(pages, TODAY)] == [(date(2026, 9, 5), False), (date(2026, 10, 1), False)]
    assert deadlines(pages, date(2026, 9, 5))[0].date == date(2026, 9, 5)
    assert [d.date for d in deadlines(pages, date(2026, 12, 6))] == [date(2027, 1, 1), date(2027, 1, 5)]


def test_monthly_done_marker_skips_to_next_month(tmp_path):
    page(tmp_path, "a", "# A\nStand: 2026-10-01\n## Offen\n- [ ] Konto prüfen, monatlich zum 1. erledigt:2026-10\n- [ ] Rechnung, monatlich zum 5. erledigt:2026-09\n")
    assert [d.date for d in deadlines(load(tmp_path), date(2026, 10, 1))] == [date(2026, 10, 5), date(2026, 11, 1)]


def test_maintenance_flags_stale_and_missing_links(tmp_path):
    page(tmp_path, "a", "# A\nStand: 2026-05-01\n## Fakten\n- siehe [[b]] und [[nope]]\n")
    page(tmp_path, "b", "# B\nStand: 2026-09-01\n## Offen\n")
    m = maintenance(load(tmp_path), TODAY, tmp_path)
    assert m.stale == [("a", date(2026, 5, 1))]
    assert m.missing_links == [("a", "nope")]


def test_link_in_inline_code_is_not_dead(tmp_path):
    page(tmp_path, "a", "# A\nStand: 2026-09-04\n- Verweise als `[[slug]]`, siehe [[nope]]\n")
    assert maintenance(load(tmp_path), TODAY, tmp_path).missing_links == [("a", "nope")]


def test_link_to_underscore_page_is_not_dead(tmp_path):
    page(tmp_path, "_template", "# T\n")
    page(tmp_path, "a", "# A\nStand: 2026-09-04\n- Vorlage [[_template]]\n")
    assert maintenance(load(tmp_path), TODAY, tmp_path).missing_links == []


def test_maintenance_flags_large_pages(tmp_path, monkeypatch):
    page(tmp_path, "gross", "# G\nStand: 2026-09-04\n## Offen\n- [ ] x\n" + "- " + "y" * 500 + "\n")
    page(tmp_path, "klein", "# K\nStand: 2026-09-04\n## Offen\n- [ ] x\n")
    monkeypatch.setattr(wiki, "MAX_PAGE_BYTES", 300)
    assert [n for n, _ in maintenance(load(tmp_path), TODAY, tmp_path).large] == ["gross"]


def test_maintenance_flags_logbook_shape(tmp_path, monkeypatch):
    body = "# A\nStand: 2026-09-04\n## Fakten\n" + "".join(f"- Fakt {i}\n" for i in range(5)) + "- " + "x" * 50 + "\n## Offen\n- [ ] eins\n"
    page(tmp_path, "a", body)
    monkeypatch.setattr(wiki, "MAX_LINE", 40)
    monkeypatch.setattr(wiki, "MAX_ENTRIES", 4)
    m = maintenance(load(tmp_path), TODAY, tmp_path)
    assert m.long_lines == [("a", 9, 52)]
    assert m.big_sections == [("a", "Fakten", 6)]


DEPS = "# A\nStand: 2026-09-04\n## Offen\n- [ ] Anstellung entscheiden id:anstellung\n- [ ] Kammer informieren wartet:anstellung frist:2026-09-30\n- [ ] Gewerbe anmelden wartet:anstellung frist:2026-09-08\n- [ ] Fragebogen auswerten wartet:kunde\n- [x] Angebot holen id:angebot\n- [ ] Vergleichen wartet:angebot\n"


def test_dependencies_states(tmp_path):
    page(tmp_path, "a", DEPS)
    got = [(d.task.text.split(" wartet")[0], d.slug, d.state) for d in dependencies(load(tmp_path))]
    assert got == [("Kammer informieren", "anstellung", "offen"), ("Gewerbe anmelden", "anstellung", "offen"),
                   ("Fragebogen auswerten", "kunde", "extern"), ("Vergleichen", "angebot", "erledigt")]


def test_duplicate_ids_in_maintenance(tmp_path):
    page(tmp_path, "a", "# A\nStand: 2026-09-04\n## Offen\n- [ ] Eins id:x\n- [ ] Zwei id:x\n- [ ] Steuer-ID:123 und Client-id:abc\n")
    m = maintenance(load(tmp_path), TODAY, tmp_path)
    assert [(s, a.line, b.line) for s, a, b in m.duplicate_ids] == [("x", 4, 5)]


def test_limits_are_module_constants():
    assert (wiki.STALE_DAYS, wiki.MAX_PAGE_BYTES, wiki.MAX_LINE, wiki.MAX_ENTRIES, wiki.SOON_DAYS) == (60, 30_000, 1200, 30, 7)


def test_invalid_done_month_is_not_done_and_reported(tmp_path):
    from datetime import date

    from hub import wiki

    assert wiki.done_month("erledigt:2026-13") is None
    assert wiki.done_month("erledigt:2026-00") is None
    assert wiki.next_monthly_open(10, date(2026, 12, 1), "x erledigt:2026-13") == date(2026, 12, 10)
    (tmp_path / "a.md").write_text("# a\nStand: 2026-12-01\n## Offen\n- [ ] Miete monatlich zum 10. erledigt:2026-13\n- [ ] B frist:2026-02-30\n", encoding="utf-8")
    pages = wiki.load(tmp_path)
    assert wiki.deadlines(pages, date(2026, 12, 1))
    m = wiki.maintenance(pages, date(2026, 12, 1), tmp_path)
    assert m.bad_markers == [("a", "erledigt:2026-13"), ("a", "frist:2026-02-30")]
