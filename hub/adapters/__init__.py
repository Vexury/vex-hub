from types import ModuleType

from hub.adapters import claude, codex

ADAPTERS: dict[str, ModuleType] = {"claude": claude, "codex": codex}
