from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional
import yaml


STORE_DIR = Path.home() / ".contextwatch"
STORE_FILE = STORE_DIR / "projects.yml"


def _ensure_store_dir() -> None:
    STORE_DIR.mkdir(parents=True, exist_ok=True)


def load_projects() -> List[Dict]:
    if not STORE_FILE.exists():
        return []
    try:
        with open(STORE_FILE, "r") as f:
            data = yaml.safe_load(f) or []
        if not isinstance(data, list):
            return []
        return data
    except Exception:
        return []


def save_projects(projects: List[Dict]) -> None:
    _ensure_store_dir()
    with open(STORE_FILE, "w") as f:
        yaml.safe_dump(projects, f)


def add_project(name: str, path: Path, command: str) -> None:
    projects = load_projects()
    if any(p.get("name") == name for p in projects):
        raise ValueError(f"Project '{name}' already exists")
    projects.append(
        {
            "name": name,
            "path": str(path.expanduser().resolve()),
            "command": command,
        }
    )
    save_projects(projects)


def remove_project(name: str) -> bool:
    projects = load_projects()
    new_projects = [p for p in projects if p.get("name") != name]
    if len(new_projects) == len(projects):
        return False
    save_projects(new_projects)
    return True


def get_project(name: str) -> Optional[Dict]:
    for project in load_projects():
        if project.get("name") == name:
            return project
    return None


def list_projects() -> List[Dict]:
    return load_projects()

