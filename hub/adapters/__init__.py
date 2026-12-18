from types import ModuleType

from hub.adapters import claude

ADAPTERS: dict[str, ModuleType] = {"claude": claude}
