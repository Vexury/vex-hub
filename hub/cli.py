import argparse
import sys

COMMANDS = {
    "init": "Inhalts-Repo einrichten und Agenten anbinden",
    "doctor": "Einrichtung prüfen",
    "update": "Motor aktualisieren",
    "cockpit": "Überblick über Fristen und offene Punkte ausgeben",
    "project": "Projekte verwalten",
    "hook": "Hook-Ereignis eines Agenten verarbeiten",
    "link-skills": "Skills in die Agent-Ordner verlinken",
}


def _unavailable(args: argparse.Namespace) -> int:
    print("Noch nicht verfügbar.", file=sys.stderr)
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hub", description="Persönlicher Wissens-Hub für Claude Code und Codex.")
    sub = parser.add_subparsers(dest="command", metavar="<befehl>", required=True)
    for name, text in COMMANDS.items():
        p = sub.add_parser(name, help=text, description=text)
        p.set_defaults(func=_unavailable)
    return parser


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    return args.func(args)
