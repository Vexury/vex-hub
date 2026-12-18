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


def build_context(event: Event, paths: HubPaths, *, include_profile: bool, now: datetime, with_session: bool = True) -> str:
    parts = []
    if with_session:
        parts.append(f"Hub-Session: {event.session_id}")
    parts.append(sync.engine_update_notice(paths.engine, paths.state, now))
    if paths.wiki.is_dir():
        pages = wiki.load(paths.wiki)
        if pages:
            parts.append(cockpit.brief(pages, now.date(), paths.content))
    parts.append(context.project_context(paths, event.cwd))
    if include_profile:
        profile = paths.content / "profil.md"
        if profile.is_file():
            parts.append(f"## Profil\n\n{profile.read_text(encoding='utf-8-sig').strip()}")
    return "\n\n".join(p for p in parts if p)


def _link_skills(paths: HubPaths, skills_dir: Path) -> None:
    from hub import skills

    skills.link_all(paths, skills_dir)


def _quietly(fn, *args) -> None:
    try:
        fn(*args)
    except Exception:
        pass


def handle(event: Event, paths: HubPaths, *, include_profile: bool, skills_dir: Path | None, now: datetime | None = None) -> Result:
    now = now or datetime.now()
    if event.kind == "session_start":
        if event.source in ("startup", ""):
            sync.pull_content(paths.content)
            if skills_dir is not None:
                _link_skills(paths, skills_dir)
        return Result(context=build_context(event, paths, include_profile=include_profile, now=now))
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
        result = handle(event, paths, include_profile=adapter.INCLUDE_PROFILE, skills_dir=adapter.SKILLS_DIR(paths.home))
        return adapter.render(event_name, result)
    except Exception:
        return "", "", 0
