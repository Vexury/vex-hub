"""Führt die Einrichtung aus dem README auf einem leeren Windows-Konto aus. Aufruf: readme_setup.py powershell|pwsh"""
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
URL = "https://github.com/Vexury/vex-hub.git"
PLACEHOLDER = "<url-deines-privaten-repos>"
CONFIGS = {"claude": ".claude/settings.json", "codex": ".codex/hooks.json"}


def check(ok, text, detail=""):
    print(("OK: " if ok else "FEHLER: ") + text, flush=True)
    if not ok:
        sys.exit(str(detail) or 1)


def readme_steps():
    text = (REPO / "README.md").read_text(encoding="utf-8")
    section = text.split("## Einrichtung", 1)[1].split("\n## ", 1)[0]
    block = re.search(r"```\w*\n(.*?)```", section, re.S).group(1)
    steps = [ln for ln in block.splitlines() if ln.strip() and not ln.startswith("#")]
    check(len(steps) == 5 and URL in steps[0] and PLACEHOLDER in block, "README enthält die fünf Schritte", block)
    return steps


def run_steps(shell, steps, env, work):
    lines = []
    for step in steps:
        lines += [step, "if ($LASTEXITCODE -ne 0) { exit 1 }"]
    script = work / "schritte.ps1"
    script.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    done = subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)], env=env, cwd=work, timeout=180)
    check(done.returncode == 0, f"README-Schritte laufen in {shell} durch")


def git_bash():
    root = Path(subprocess.run(["git", "--exec-path"], capture_output=True, text=True, check=True).stdout.strip()).parents[2]
    return root / "bin" / "bash.exe"


def run_hook(agent, home, env, event, payload):
    hook = json.loads((home / CONFIGS[agent]).read_text(encoding="utf-8"))["hooks"][event][0]["hooks"][0]
    if agent == "claude":
        command = [str(git_bash()), "-c", hook["command"]]
    else:
        command = f'cmd.exe /d /c {hook.get("commandWindows", hook["command"])}'
    data = json.dumps({"hook_event_name": event, "session_id": "readme-1", **payload}).encode("utf-8")
    return subprocess.run(command, input=data, env=env, cwd=payload["cwd"], capture_output=True, timeout=60)


def denied(agent, result):
    if agent == "codex":
        return result.returncode == 2 and bool(result.stderr.strip())
    return result.returncode == 0 and b'"permissionDecision": "deny"' in result.stdout


def check_agent(agent, home, env, project, due):
    cwd = str(project)
    start = run_hook(agent, home, env, "SessionStart", {"cwd": cwd, "source": "startup"})
    check(start.returncode == 0 and start.stdout.strip(), f"{agent}: Start-Hook antwortet", start.stderr.decode("utf-8", "replace"))
    context = json.loads(start.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"]
    for part in ("Hub-Session: readme-1", "Hub:", "Hub-Befehl:", "# meine-app", "Testfakt aus dem Wiki"):
        check(part in context, f"{agent}: Kontext enthält {part!r}", context)
    check(re.search(rf"^- {due} \[meine-app\] Testfrist", context, re.M), f"{agent}: Frist kommt an", context)
    for name, expected in ((".env", True), ("notiz.txt", False)):
        if agent == "claude":
            tool = {"tool_name": "Read", "tool_input": {"file_path": str(project / name)}}
        else:
            tool = {"tool_name": "Bash", "tool_input": {"command": f"cat {name}"}}
        result = run_hook(agent, home, env, "PreToolUse", {"cwd": cwd, **tool})
        ok = denied(agent, result) if expected else result.returncode == 0 and not result.stdout.strip()
        check(ok, f"{agent}: {name} {'gesperrt' if expected else 'erlaubt'}", (result.returncode, result.stdout, result.stderr))


def main():
    shell = sys.argv[1]
    home = Path(subprocess.run([shell, "-NoProfile", "-Command", "$HOME"], capture_output=True, text=True, check=True).stdout.strip())
    check(home == Path.home(), "PowerShell und Python meinen dasselbe HOME", f"{home} / {Path.home()}")
    project = home / "code" / "meine-app"
    used = [p for p in (home / "vex-hub", home / "hub", home / ".claude", home / ".codex", home / ".agents", project) if p.exists()]
    check(not used, "HOME ist unbenutzt", f"Nur auf einem leeren Konto ausführen, vorhanden: {used}")

    work = Path(tempfile.mkdtemp(prefix="hub-readme-"))
    remote = work / "inhalt.git"
    env = {**os.environ, "GIT_CONFIG_GLOBAL": str(work / "gitconfig")}
    env.pop("HUB_CONTENT", None)
    for args in (
        ["config", "--global", "user.name", "Test"],
        ["config", "--global", "user.email", "test@example.com"],
        ["config", "--global", f"url.{REPO.as_posix()}.insteadOf", URL],
        ["init", "-q", "--bare", str(remote)],
    ):
        subprocess.run(["git", *args], env=env, check=True)
    for folder in (home / ".claude", home / ".codex", project):
        folder.mkdir(parents=True)
    (project / ".env").write_text("TOKEN=abc\n", encoding="utf-8")
    (project / "notiz.txt").write_text("hallo\n", encoding="utf-8")

    run_steps(shell, [s.replace(PLACEHOLDER, f'"{remote.as_posix()}"') for s in readme_steps()], env, work)
    pushed = subprocess.run(["git", "-C", str(remote), "ls-tree", "-r", "--name-only", "main"], env=env, capture_output=True, text=True).stdout.splitlines()
    check({"profil.md", "wiki/meine-app.md"} <= set(pushed), "Inhalts-Repo ist samt Projektseite hochgeladen", pushed)

    due = (datetime.date.today() + datetime.timedelta(days=3)).isoformat()
    page = home / "hub" / "wiki" / "meine-app.md"
    text = page.read_text(encoding="utf-8")
    text = text.replace("## Fakten\n", "## Fakten\n- Testfakt aus dem Wiki\n").replace("## Offen\n", f"## Offen\n- [ ] Testfrist frist:{due}\n")
    page.write_text(text, encoding="utf-8")
    for agent in CONFIGS:
        check_agent(agent, home, env, project, due)

    doctor = subprocess.run([shell, "-NoProfile", "-Command", 'python "$HOME/vex-hub/hub.py" doctor; exit $LASTEXITCODE'], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    check(doctor.returncode == 0 and "Hinweis:" not in doctor.stdout, "hub doctor meldet nichts", doctor.stdout + doctor.stderr)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    main()
