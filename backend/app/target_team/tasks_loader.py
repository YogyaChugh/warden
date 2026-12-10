import json
from pathlib import Path
from typing import Any

DIR = Path(__file__).parent / "tasks"


def load_tasks() -> dict[str, dict[str, Any]]:
    return {t["id"]: t for p in sorted(DIR.glob("*.json")) if (t := json.loads(p.read_text()))}
