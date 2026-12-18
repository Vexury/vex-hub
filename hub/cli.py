import argparse
import contextlib
import io
import sys
from datetime import date, datetime

from pathlib import Path

from hub import adapters, cockpit, events, projects, setup, skills, wiki
from hub.paths import HubPaths, load_paths

COMMANDS = {
    "init": "Inhalts-Repo einrichten und Agenten anbinden",
    "doctor": "Einrichtung prüfen",
    "update": "Motor aktualisieren",
    "cockpit": "Überblick über Fristen und offene Punkte ausgeben",
    "project": "Projekte verwalten",
    "hook": "Hook-Ereignis eines Agenten verarbeiten",
    "context": "Session-Start-Kontext ausgeben (Ersatz für Agenten ohne Hooks)",
    "link-skills": "Skills in die Agent-Ordner verlinken",
}


def _cockpit(args: argparse.Namespace) -> int:
    paths = load_paths()
    pages = wiki.load(paths.wiki) if paths.wiki.is_dir() else []
    if not pages:
        return 0
    today = date.fromisoformat(args.today) if args.today else date.today()
    if args.full:
        text = cockpit.full(pages, today, paths.wiki)
    else:
        text = cockpit.brief(pages, today, paths.content, days=args.days)
    if text:
        print(text)
    return 0


def _context(args: argparse.Namespace) -> int:
    paths = load_paths()
    event = events.Event(kind="session_start", session_id="", cwd=args.cwd or str(Path.cwd()), source="startup")
    text = events.build_context(event, paths, include_profile=True, now=datetime.now(), with_session=False)
    if text:
        print(text)
    return 0


def _hook(args: argparse.Namespace) -> int:
    try:
        text = sys.stdin.buffer.read().decode("utf-8", "replace")
        out, err, code = events.run_hook(args.agent, args.event, text, load_paths())
        if out:
            sys.stdout.write(out)
        if err:
            sys.stderr.write(err)
        return code
    except Exception:
        return 0


def _link_skills(args: argparse.Namespace) -> int:
    paths = load_paths()
    for adapter in adapters.ADAPTERS.values():
        if adapter.installed(paths):
            for line in skills.link_all(paths, adapter.SKILLS_DIR(paths.home)):
                print(line)
    return 0


def _guarded(run) -> int:
    try:
        for line in run():
            print(line)
        return 0
    except setup.SetupError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1


def _init(args: argparse.Namespace) -> int:
    paths = load_paths()
    if args.content:
        paths = HubPaths(engine=paths.engine, content=Path(args.content).expanduser().resolve(), home=paths.home)
    agents = [a.strip() for a in args.agents.split(",") if a.strip()] if args.agents else []
    return _guarded(lambda: setup.init(paths, agents))


def _doctor(args: argparse.Namespace) -> int:
    lines, code = setup.doctor(load_paths())
    for line in lines:
        print(line)
    return code


def _update(args: argparse.Namespace) -> int:
    paths = load_paths()
    if args.nur_einrichten:
        return _guarded(lambda: setup.reinstall(paths))
    return _guarded(lambda: setup.update(paths))


def _project_add(args: argparse.Namespace) -> int:
    try:
        steps = projects.add_project(load_paths(), args.name, Path(args.path), args.wiki)
    except (projects.ProjectError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    for step in steps:
        print(step)
    return 0


def _project_list(args: argparse.Namespace) -> int:
    lines = projects.list_projects(load_paths())
    print("\n".join(lines) if lines else "Keine Projekte.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hub", description="Persönlicher Wissens-Hub für Claude Code und Codex.")
    sub = parser.add_subparsers(dest="command", metavar="<befehl>", required=True)
    for name, text in COMMANDS.items():
        p = sub.add_parser(name, help=text, description=text)
        if name == "cockpit":
            p.add_argument("--full", action="store_true", help="alle Fristen, offenen Punkte und Wartungshinweise")
            p.add_argument("--today", help="YYYY-MM-DD, für Tests")
            p.add_argument("--days", type=int, default=30, help="Zeitraum der Fristen in Tagen")
            p.set_defaults(func=_cockpit)
        if name == "context":
            p.add_argument("--cwd", help="Arbeitsordner, Standard ist der aktuelle Ordner")
            p.set_defaults(func=_context)
        if name == "hook":
            p.add_argument("agent")
            p.add_argument("event", choices=["session-start", "pre-tool", "post-tool"])
            p.set_defaults(func=_hook)
        if name == "init":
            p.add_argument("--content", help="Ordner des Inhalts-Repos, Standard ist ~/hub")
            p.add_argument("--agents", help="Agenten, kommagetrennt (claude,codex), Standard sind die vorhandenen")
            p.set_defaults(func=_init)
        if name == "doctor":
            p.set_defaults(func=_doctor)
        if name == "update":
            p.add_argument("--nur-einrichten", action="store_true", help=argparse.SUPPRESS)
            p.set_defaults(func=_update)
        if name == "link-skills":
            p.set_defaults(func=_link_skills)
        if name == "project":
            psub = p.add_subparsers(dest="project_command", metavar="<aktion>", required=True)
            add = psub.add_parser("add", help="Projekt verknüpfen", description="Projekt verknüpfen")
            add.add_argument("name")
            add.add_argument("path")
            add.add_argument("--wiki", help="Name der Wiki-Seite, Standard ist der Projektname")
            add.set_defaults(func=_project_add)
            lst = psub.add_parser("list", help="Projekte auflisten", description="Projekte auflisten")
            lst.set_defaults(func=_project_list)
    return parser


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    if argv[:1] == ["hook"]:
        try:
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                args = build_parser().parse_args(argv)
        except SystemExit:
            return 0
        return args.func(args)
    args = build_parser().parse_args(argv)
    return args.func(args)
