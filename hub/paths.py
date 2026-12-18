import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True)
class HubPaths:
    engine: Path
    content: Path
    home: Path

    @property
    def wiki(self) -> Path:
        return self.content / "wiki"

    @property
    def projects(self) -> Path:
        return self.content / "projects"

    @property
    def mapping(self) -> Path:
        return self.content / "projects.json"

    @property
    def skills(self) -> Path:
        return self.content / "skills"

    @property
    def state(self) -> Path:
        return self.home / ".hub"

    @property
    def config_file(self) -> Path:
        return self.state / "config.json"


def _read_config_content(config_file: Path) -> str | None:
    try:
        data = json.loads(config_file.read_text(encoding="utf-8-sig"))
        value = data.get("content")
    except (OSError, ValueError, AttributeError):
        return None
    return value if isinstance(value, str) and value else None


def load_paths(home: Path | None = None, env: Mapping[str, str] = os.environ) -> HubPaths:
    home = Path(home) if home is not None else Path.home()
    engine = Path(__file__).resolve().parents[1]
    content = env.get("HUB_CONTENT") or _read_config_content(home / ".hub" / "config.json")
    return HubPaths(engine=engine, content=Path(content).expanduser() if content else home / "hub", home=home)


def save_config(paths: HubPaths) -> None:
    paths.state.mkdir(parents=True, exist_ok=True)
    data = {"content": paths.content.as_posix()}
    paths.config_file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
