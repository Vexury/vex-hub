import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

STALE_DAYS = 60
MAX_PAGE_BYTES = 30_000
MAX_LINE = 1200
MAX_ENTRIES = 30
SOON_DAYS = 7

MONTHS = {m: i + 1 for i, m in enumerate(
    ["januar", "februar", "maerz", "april", "mai", "juni", "juli", "august", "september", "oktober", "november", "dezember"])}
MONTHS["märz"] = 3
DEADLINE_WORDS = {"bis", "frist", "spaetestens", "spätestens", "stichtag", "zum"}
REFERENCE_WORDS = {"vom", "am", "seit", "ab", "handoff", "anforderung"}
REFERENCE_PHRASES = {"gueltig bis", "gültig bis", "ausgestellt bis"}
DATE_RX = re.compile(
    r"(?P<iso>\b20\d{2}-[01]\d-[0-3]\d\b)|(?P<de>\b[0-3]?\d\.[01]?\d\.20\d{2}\b)|(?P<mon>\b(" + "|".join(MONTHS) + r")\s+(20\d{2})\b)",
    re.IGNORECASE)
OPEN_RX = re.compile(r"^- \[ \] (.*)")
DONE_RX = re.compile(r"^\s*- \[[xX]\] ")
MARK_RX = re.compile(r"\b(frist|termin):(20\d{2}-[01]\d-[0-3]\d)\b")
LINK_RX = re.compile(r"\[\[([^\]|#]+)")
INLINE_CODE_RX = re.compile(r"`[^`]*`")
MONTHLY_RX = re.compile(r"\bmonatlich (?:zum|am) ([0-3]?\d)\.", re.IGNORECASE)
DONE_MONTH_RX = re.compile(r"\berledigt:(20\d{2})-([01]\d)\b")
TASK_RX = re.compile(r"^\s*- \[([ xX])\] (.*)")
ID_RX = re.compile(r"(?<![\w-])id:([a-z0-9][a-z0-9-]*)")
WAIT_RX = re.compile(r"(?<![\w-])wartet:([a-z0-9][a-z0-9-]*)")


@dataclass
class Page:
    name: str
    stand: date | None
    lines: list
    sections: dict


@dataclass
class Deadline:
    date: date
    page: str
    text: str
    overdue: bool
    approx: bool = False
    kind: str = "frist"


@dataclass
class Task:
    page: str
    line: int
    text: str
    open: bool
    ids: list
    waits: list


@dataclass
class Dependency:
    task: Task
    slug: str
    blocker: Task | None
    state: str


@dataclass
class Maintenance:
    stale: list = field(default_factory=list)
    missing_links: list = field(default_factory=list)
    unmarked: list = field(default_factory=list)
    large: list = field(default_factory=list)
    long_lines: list = field(default_factory=list)
    big_sections: list = field(default_factory=list)
    duplicate_ids: list = field(default_factory=list)
    bad_markers: list = field(default_factory=list)


def _preceding_word(text, pos):
    before = re.sub(r"\s*\bca\.?$", "", text[:pos].rstrip(" :.,").lower())
    m = re.search(r"(?:([a-zäöü]+)\s+)?([a-zäöü]+)$", before)
    if not m:
        return ""
    if m.group(1) and f"{m.group(1)} {m.group(2)}" in REFERENCE_PHRASES:
        return "reference"
    return m.group(2)


def find_dates(text):
    out, prev_end = [], None
    for m in DATE_RX.finditer(text):
        approx = False
        is_range_end = prev_end is not None and text[prev_end:m.start()].strip().lower() == "bis"
        prev_end = m.end()
        try:
            if m.group("iso"):
                d = date.fromisoformat(m.group("iso"))
            elif m.group("de"):
                dd, mm, yy = m.group("de").split(".")
                d = date(int(yy), int(mm), int(dd))
            else:
                d = date(int(m.group(5)), MONTHS[m.group(4).lower()], 1)
                approx = True
        except ValueError:
            continue
        out.append((d, "range" if is_range_end else _preceding_word(text, m.start()), approx))
    return out


def next_monthly(day, today):
    y, m = today.year, today.month
    for _ in range(2):
        try:
            d = date(y, m, day)
        except ValueError:
            d = None
        if d and d >= today:
            return d
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return None


def done_month(text):
    m = DONE_MONTH_RX.search(text)
    if not m or not 1 <= int(m.group(2)) <= 12:
        return None
    return int(m.group(1)), int(m.group(2))


def bad_markers(line):
    out = [m.group(0) for m in DONE_MONTH_RX.finditer(line) if not 1 <= int(m.group(2)) <= 12]
    for m in MARK_RX.finditer(line):
        try:
            date.fromisoformat(m.group(2))
        except ValueError:
            out.append(m.group(0))
    return out


def next_monthly_open(day, today, text):
    if done := done_month(text):
        y, m = (done[0] + 1, 1) if done[1] == 12 else (done[0], done[1] + 1)
        today = max(today, date(y, m, 1))
    return next_monthly(day, today)


def load(wiki: Path) -> list[Page]:
    pages = []
    for p in sorted(wiki.glob("*.md")):
        if p.stem.startswith("_"):
            continue
        lines = p.read_text(encoding="utf-8-sig", errors="ignore").splitlines()
        stand, sections, cur = None, {}, ""
        for ln in lines:
            if ln.startswith("Stand:"):
                try:
                    stand = date.fromisoformat(ln[6:].strip()[:10])
                except ValueError:
                    pass
            if ln.startswith("## "):
                cur = ln[3:].strip()
                sections[cur] = []
            elif cur:
                sections[cur].append(ln)
        pages.append(Page(p.stem, stand, lines, sections))
    return pages


def _uniq(out):
    seen, uniq = set(), []
    for d in sorted(out, key=lambda x: (x.date, x.page)):
        key = (d.page, d.text)
        if key not in seen:
            seen.add(key)
            uniq.append(d)
    return uniq


def deadlines(pages, today) -> list[Deadline]:
    out = []
    for pg in pages:
        for ln in pg.lines:
            if DONE_RX.match(ln):
                continue
            m = OPEN_RX.match(ln)
            is_open = bool(m)
            text = m.group(1) if m else ln.lstrip("- ").strip()
            if is_open and (mm := MONTHLY_RX.search(text)) and (d := next_monthly_open(int(mm.group(1)), today, text)):
                out.append(Deadline(d, pg.name, text, False))
            for kind, iso in MARK_RX.findall(text):
                try:
                    d = date.fromisoformat(iso)
                except ValueError:
                    continue
                if d >= today:
                    out.append(Deadline(d, pg.name, text, False, kind=kind))
                elif kind == "frist" and is_open:
                    out.append(Deadline(d, pg.name, text, True, kind=kind))
    return _uniq(out)


def tasks(pages) -> list[Task]:
    out = []
    for pg in pages:
        for i, ln in enumerate(pg.lines, 1):
            if m := TASK_RX.match(ln):
                text = m.group(2)
                out.append(Task(pg.name, i, text, m.group(1) == " ", ID_RX.findall(text), WAIT_RX.findall(text)))
    return out


def dependencies(pages) -> list[Dependency]:
    all_tasks = tasks(pages)
    by_id = {}
    for t in all_tasks:
        for slug in t.ids:
            by_id.setdefault(slug, t)
    out = []
    for t in all_tasks:
        if not t.open:
            continue
        for slug in t.waits:
            b = by_id.get(slug)
            state = "extern" if b is None else "offen" if b.open else "erledigt"
            out.append(Dependency(t, slug, b, state))
    return out


def blocked_keys(deps):
    return {(d.task.page, d.task.text): d.slug for d in deps if d.state != "erledigt"}


def open_items(pages):
    out = []
    for pg in pages:
        items = [m.group(1) for ln in pg.lines if (m := OPEN_RX.match(ln))]
        if items:
            out.append((pg.name, items))
    return sorted(out, key=lambda x: (-len(x[1]), x[0]))


def unmarked_deadlines(pages, today):
    out = []
    for pg in pages:
        for ln in pg.lines:
            m = OPEN_RX.match(ln)
            if not m or MARK_RX.search(m.group(1)) or MONTHLY_RX.search(m.group(1)):
                continue
            text = m.group(1)
            for d, word, approx in find_dates(text):
                if word in DEADLINE_WORDS or (d >= today and word not in REFERENCE_WORDS and word != "range"):
                    out.append(Deadline(d, pg.name, text, d < today, approx))
    return _uniq(out)


def maintenance(pages, today, wiki: Path) -> Maintenance:
    names = {p.name for p in pages} | {p.stem for p in wiki.glob("*.md")}
    m = Maintenance()
    for pg in pages:
        if pg.stand and (today - pg.stand).days > STALE_DAYS:
            m.stale.append((pg.name, pg.stand))
        for ln in pg.lines:
            for target in LINK_RX.findall(INLINE_CODE_RX.sub("", ln)):
                if target.strip() not in names:
                    m.missing_links.append((pg.name, target.strip()))
            m.bad_markers += [(pg.name, marker) for marker in bad_markers(ln)]
        if (size := len("\n".join(pg.lines).encode("utf-8"))) > MAX_PAGE_BYTES:
            m.large.append((pg.name, size))
        m.long_lines += [(pg.name, i, len(ln)) for i, ln in enumerate(pg.lines, 1) if len(ln) > MAX_LINE]
        m.big_sections += [(pg.name, sec, n) for sec, ls in pg.sections.items()
                           if (n := sum(1 for ln in ls if ln.startswith("- "))) > MAX_ENTRIES]
    m.unmarked = unmarked_deadlines(pages, today)
    seen = {}
    for t in tasks(pages):
        for slug in t.ids:
            if slug in seen:
                m.duplicate_ids.append((slug, seen[slug], t))
            else:
                seen[slug] = t
    return m
