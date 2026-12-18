from pathlib import Path

from hub import gitrun
from hub.wiki import (SOON_DAYS, STALE_DAYS, MAX_ENTRIES, MAX_LINE, MAX_PAGE_BYTES, Deadline, Dependency,
                      blocked_keys, deadlines, dependencies, maintenance, open_items)


def uncommitted(repo: Path) -> list[str]:
    result = gitrun.git(["status", "--porcelain", "-z", "--untracked-files=all"], repo, timeout=20)
    if result is None or result.returncode != 0:
        return []
    return [path for _, path in gitrun.status_entries(result.stdout)]


def _when(d: Deadline, today):
    n = (d.date - today).days
    tag = " (ca.)" if d.approx else ""
    if n < 0:
        return f"überfällig seit {-n} Tagen{tag}"
    if n == 0:
        return f"heute{tag}"
    return f"in {n} Tagen{tag}"


def _label(d: Deadline):
    return "Termin: " if d.kind == "termin" else ""


def _short(text, n=110):
    return text if len(text) <= n else text[:n - 3] + "..."


def _blocker_label(d: Dependency):
    if d.state == "extern":
        return f"{d.slug} (extern)"
    return f"{d.slug} ([{d.blocker.page}] {_short(d.blocker.text, 60)})"


def waiting_lines(deps, limit=None):
    groups = {}
    for d in deps:
        if d.state != "erledigt":
            groups.setdefault(_blocker_label(d), []).append(d.task)
    out = []
    for label, ts in sorted(groups.items()):
        out.append(f"- {label}: {len(ts)} {'Punkt' if len(ts) == 1 else 'Punkte'}")
        if limit is None:
            out += [f"  - [{t.page}] {_short(t.text, 90)}" for t in ts]
    return out


def released_lines(deps):
    return [f"- [{d.task.page}] {_short(d.task.text, 100)} (Blocker {d.slug} erledigt, wartet:-Marker entfernen)"
            for d in deps if d.state == "erledigt"]


def _count(n, one, many):
    return f"{n} {one if n == 1 else many}"


def maintenance_summary(m) -> str:
    items = [
        (len(m.stale), "Seite mit altem Stand", "Seiten mit altem Stand"),
        (len(m.missing_links), "toter Link", "tote Links"),
        (len(m.duplicate_ids), "doppelte id", "doppelte ids"),
        (len(m.bad_markers), "ungültiger Marker", "ungültige Marker"),
        (len(m.unmarked), "Datum ohne Marker", "Daten ohne Marker"),
        (len(m.long_lines), "überlange Zeile", "überlange Zeilen"),
        (len(m.big_sections), f"Abschnitt über {MAX_ENTRIES} Einträge", f"Abschnitte über {MAX_ENTRIES} Einträge"),
        (len(m.large), f"Seite über {MAX_PAGE_BYTES // 1000} KB", f"Seiten über {MAX_PAGE_BYTES // 1000} KB"),
    ]
    found = [_count(n, one, many) for n, one, many in items if n]
    return f"Wartung: {', '.join(found)} (hub cockpit --full)" if found else ""


def brief(pages, today, repo: Path, days=30, limit=5, wiki: Path | None = None) -> str:
    lines = []
    if files := uncommitted(repo):
        lines.append(f"Nicht committet im Hub ({len(files)}, mit end-session oder git committen; end-session nimmt nur Dateien der eigenen Session):")
        lines += [f"- {f}" for f in files[:limit]]
        if len(files) > limit:
            lines.append(f"- ... {len(files) - limit} weitere")
    deps = dependencies(pages)
    blocked = blocked_keys(deps)
    due = [d for d in deadlines(pages, today) if (d.date - today).days <= days
           and ((d.page, d.text) not in blocked or (d.date - today).days <= SOON_DAYS)]
    if due:
        if lines:
            lines.append("")
        lines.append(f"Fristen aus dem Hub-Wiki (nächste {days} Tage):")
        for d in due[:limit]:
            wait = f"wartet:{blocked[(d.page, d.text)]} " if (d.page, d.text) in blocked else ""
            lines.append(f"- {d.date.isoformat()} [{d.page}] {wait}{_label(d)}{_short(d.text)} ({_when(d, today)})")
        if len(due) > limit:
            lines.append(f"- ... {len(due) - limit} weitere, siehe hub cockpit --full")
    if released := released_lines(deps):
        if lines:
            lines.append("")
        lines.append("Jetzt dran, Blocker erledigt:")
        lines += released[:limit]
    if waiting := waiting_lines(deps, limit):
        if lines:
            lines.append("")
        lines.append(f"Wartet auf (wartet:-Marker, Fristen erst ab {SOON_DAYS} Tagen vorher oben):")
        lines += waiting[:limit]
        if len(waiting) > limit:
            lines.append(f"- ... {len(waiting) - limit} weitere")
    if summary := maintenance_summary(maintenance(pages, today, wiki if wiki is not None else repo / "wiki")):
        if lines:
            lines.append("")
        lines.append(summary)
    return "\n".join(lines)


def full(pages, today, wiki: Path) -> str:
    out = ["# Fristen"]
    dl = deadlines(pages, today)
    out += [f"- {d.date.isoformat()} [{d.page}] {_label(d)}{_short(d.text)} ({_when(d, today)})" for d in dl] or ["- keine"]
    deps = dependencies(pages)
    if released := released_lines(deps):
        out.append("\n# Jetzt dran, Blocker erledigt")
        out += released
    if waiting := waiting_lines(deps):
        out.append("\n# Wartet auf")
        out += waiting
    out.append("\n# Offene Punkte")
    for name, items in open_items(pages):
        out.append(f"\n## {name} ({len(items)})")
        out += [f"- {_short(i)}" for i in items]
    m = maintenance(pages, today, wiki)
    out.append("\n# Wartung")
    start = len(out)
    max_line = f"{MAX_LINE:,}".replace(",", ".")
    out += [f"- Stand älter als {STALE_DAYS} Tage: {n} ({d.isoformat()})" for n, d in m.stale]
    out += [f"- Toter Link in {n}: [[{t}]]" for n, t in m.missing_links]
    out += [f"- id:{slug} doppelt: [{a.page}] Zeile {a.line} und [{b.page}] Zeile {b.line}" for slug, a, b in m.duplicate_ids]
    out += [f"- Ungültiger Marker in {n}: {marker}" for n, marker in m.bad_markers]
    out += [f"- Datum ohne frist:/termin:-Marker in {d.page}: {_short(d.text, 90)} ({d.date.isoformat()})" for d in m.unmarked]
    out += [f"- Logbuch-Verdacht, Zeile über {max_line} Zeichen: {n}:{i} ({k} Zeichen), auf den aktuellen Stand verdichten" for n, i, k in m.long_lines]
    out += [f"- Logbuch-Verdacht, Abschnitt mit {k} Einträgen: {n} / {s}, Überholtes streichen oder aufteilen" for n, s, k in m.big_sections]
    out += [f"- Seite über {MAX_PAGE_BYTES // 1000} KB: {n} ({s // 1000} KB), aufteilen oder straffen" for n, s in m.large]
    if len(out) == start:
        out.append("- nichts")
    return "\n".join(out)
