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


def _secret(path: str) -> bool:
    if re.search(ALLOW, path, re.I):
        return False
    return any(re.search(p, path, re.I) for p in PATTERNS)


def _absolute(token: str, cwd: str) -> str:
    return os.path.join(cwd, os.path.expandvars(os.path.expanduser(token)))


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
            if token and _secret(token) and _exists(token, event.cwd):
                return _reason(token)
    return None
