import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from hub import cockpit, context, sync, wiki
from hub.paths import HubPaths


@dataclass
class Event:
    kind: str
    session_id: str
    cwd: str
    source: str = ""
    tool: str = ""
    paths: list[str] = field(default_factory=list)
    command: str = ""
    tool_use_id: str = "last"


@dataclass
class Result:
    context: str = ""
    deny: str | None = None


from hub import guard, track  # noqa: E402  (guard und track importieren Event)


def _try(fn, *args, **kw) -> str:
    try:
        return fn(*args, **kw) or ""
    except Exception:
        return ""


def _hub_lines(paths: HubPaths) -> str:
    from hub.setup import command_prefix

    return f"Hub: {paths.content.as_posix()}\nHub-Befehl: {command_prefix(paths)}"


def _brief(paths: HubPaths, now: datetime) -> str:
    if not paths.wiki.is_dir():
        return ""
    pages = wiki.load(paths.wiki)
    return cockpit.brief(pages, now.date(), paths.content) if pages else ""


def _profile(paths: HubPaths) -> str:
    profile = paths.content / "profil.md"
    if not profile.is_file():
        return ""
    return f"## Profil\n\n{profile.read_text(encoding='utf-8-sig').strip()}"


ORDER = ("head", "notice", "project", "profile", "brief")


def _join(parts: dict, notes: list[str]) -> str:
    text = "\n\n".join(parts[k] for k in ORDER if parts[k])
    if notes:
        text += f"\n\n(gekürzt, {'; '.join(notes)})"
    return text


def _drop_lines(text: str, excess: int) -> str:
    lines = text.splitlines()
    while lines and excess > 0:
        excess -= len(lines.pop()) + 1
    return "\n".join(lines).rstrip()


def _fit(parts: dict, notes: list[str], budget: int, event: Event, paths: HubPaths) -> str:
    if len(_join(parts, notes)) <= budget:
        return _join(parts, notes)
    page = _try(context.project_page, paths, event.cwd)
    if page and parts["project"]:
        parts["project"] = _try(context.project_context, paths, event.cwd, short=True)
        notes.append(f"ganze Seite: {page.as_posix()}")
    for key, note in (("brief", "Cockpit vollständig: hub cockpit --full"),
                      ("profile", f"ganzes Profil: {(paths.content / 'profil.md').as_posix()}")):
        excess = len(_join(parts, notes)) - budget
        if excess <= 0:
            break
        if parts[key]:
            notes.append(note)
            excess = len(_join(parts, notes)) - budget
            parts[key] = _drop_lines(parts[key], excess)
    text = _join(parts, notes)
    if len(text) <= budget:
        return text
    note = f"\n\n(gekürzt, {'; '.join(notes or ['Rest weggelassen'])})"
    body = "\n\n".join(parts[k] for k in ORDER if parts[k])[:max(budget - len(note), 0)]
    if "\n" in body:
        body = body[:body.rfind("\n")]
    return (body.rstrip() + note)[:budget]


def build_context(event: Event, paths: HubPaths, *, include_profile: bool, now: datetime, with_session: bool = True,
                  budget: int | None = None) -> str:
    head = [f"Hub-Session: {event.session_id}"] if with_session else []
    if hub_lines := _try(_hub_lines, paths):
        head.append(hub_lines)
    parts = {
        "head": "\n".join(head),
        "notice": _try(sync.engine_update_notice, paths.engine, paths.state, now),
        "project": _try(context.project_context, paths, event.cwd),
        "profile": _try(_profile, paths) if include_profile else "",
        "brief": _try(_brief, paths, now),
    }
    if budget is None:
        return _join(parts, [])
    return _fit(parts, [], budget, event, paths)


def _link_skills(paths: HubPaths, skills_dir: Path) -> None:
    from hub import skills

    skills.link_all(paths, skills_dir)


def _quietly(fn, *args) -> None:
    try:
        fn(*args)
    except Exception:
        pass


def handle(event: Event, paths: HubPaths, *, include_profile: bool, skills_dir: Path | None, now: datetime | None = None,
           budget: int | None = None) -> Result:
    now = now or datetime.now()
    if event.kind == "session_start":
        if event.source in ("startup", ""):
            _quietly(sync.pull_content, paths.content)
            if skills_dir is not None:
                _quietly(_link_skills, paths, skills_dir)
        return Result(context=build_context(event, paths, include_profile=include_profile, now=now, budget=budget))
    if event.kind == "pre_tool":
        deny = guard.check(event)
        if event.tool == "shell":
            _quietly(track.pre, paths.content, event)
        return Result(deny=deny)
    if event.kind == "post_tool":
        _quietly(track.post, paths.content, event)
    return Result()


def run_hook(adapter_name: str, event_name: str, stdin_text: str, paths: HubPaths) -> tuple[str, str, int]:
    try:
        from hub import adapters

        adapter = adapters.ADAPTERS.get(adapter_name)
        if adapter is None:
            return "", "", 0
        payload = json.loads(stdin_text)
        event = adapter.parse(event_name, payload)
        if event is None:
            return "", "", 0
        result = handle(event, paths, include_profile=adapter.INCLUDE_PROFILE, skills_dir=adapter.SKILLS_DIR(paths.home),
                        budget=getattr(adapter, "CONTEXT_BUDGET", None))
        return adapter.render(event_name, result)
    except Exception:
        return "", "", 0
