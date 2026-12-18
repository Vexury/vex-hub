from dataclasses import dataclass, field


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
