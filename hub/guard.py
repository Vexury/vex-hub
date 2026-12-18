import glob
import os
import re

from hub.events import Event

PATTERNS = [
    r'(^|[\\/])\.env(\.(?!example$|sample$|template$)[^\\/]*)?$',
    r'\.(pem|key|p12|pfx|jks|keystore)$',
    r'(^|[\\/])id_(rsa|dsa|ecdsa|ed25519)$',
    r'(^|[\\/])\.ssh[\\/](?!(config|known_hosts(\.old)?|authorized_keys)$)(?!.*\.pub$).+',
    r'(^|[\\/])\.(netrc|npmrc|pypirc|git-credentials)$',
    r'(^|[\\/])(secrets?|credentials?|tokens?)\.(json|ya?ml|toml|txt|ini)$',
    r'(^|[\\/])\.aws[\\/]credentials$',
]
ALLOW = r'(^|[\\/])debug\.keystore$'
TOKEN_SPLIT = re.compile(r'[\s"\'|;&<>()=]+')
PS_VAR = re.compile(r'\$env:([A-Za-z_][A-Za-z0-9_]*)', re.I)
CMD_VAR = re.compile(r'%([A-Za-z_][A-Za-z0-9_]*)%')
BASH_DRIVE = re.compile(r'^/([A-Za-z])(?=/|$)')


def _secret(path: str) -> bool:
    if re.search(ALLOW, path, re.I):
        return False
    return any(re.search(p, path, re.I) for p in PATTERNS)


def _expand(token: str) -> str:
    def env(m):
        return os.environ.get(m.group(1), m.group(0))

    token = CMD_VAR.sub(env, PS_VAR.sub(env, os.path.expanduser(token)))
    token = os.path.expandvars(token)
    if os.name == "nt":
        token = BASH_DRIVE.sub(lambda m: f"{m.group(1).upper()}:", token)
    return token


def _absolute(token: str, cwd: str) -> str:
    return os.path.join(cwd, _expand(token))


def _exists(token: str, cwd: str) -> bool:
    p = _absolute(token, cwd)
    try:
        return bool(glob.glob(p)) if any(c in p for c in "*?[") else os.path.exists(p)
    except Exception:
        return False


def _reason(hit: str) -> str:
    return f"Zugriff auf geschützte Datei blockiert ({hit}). Abschalten steht in docs/agenten.md des Motor-Repos, Abschnitt \"Die Sperre abschalten\"."


def check(event: Event) -> str | None:
    if event.tool in ("read", "edit"):
        for path in event.paths:
            if not path:
                continue
            resolved = os.path.normpath(_absolute(path, event.cwd))
            if _secret(path) or _secret(resolved):
                return _reason(path)
    elif event.tool == "shell":
        for token in TOKEN_SPLIT.split(event.command):
            if token and (_secret(token) or _secret(_expand(token))) and _exists(token, event.cwd):
                return _reason(token)
    return None
