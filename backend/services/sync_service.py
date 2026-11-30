import json
import time
from pathlib import Path
from typing import Any, Optional

SYNC_FILE = Path(__file__).parent / "sync_state.json"

_state: dict[str, Any] = {
    "teams": [],
    "active_team_id": None,
    "scores": [],
    "last_award": None,
    "updated_at": 0,
}


def _load() -> None:
    global _state
    if SYNC_FILE.exists():
        try:
            with open(SYNC_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    _state = {
                        "teams": data.get("teams", []),
                        "active_team_id": data.get("active_team_id"),
                        "scores": data.get("scores", []),
                        "last_award": data.get("last_award"),
                        "updated_at": data.get("updated_at", 0),
                    }
        except Exception:
            pass


def _save() -> None:
    try:
        with open(SYNC_FILE, "w", encoding="utf-8") as f:
            json.dump(_state, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


_load()


def get_state() -> dict[str, Any]:
    _load()
    return _state


def save_state(
    teams: Optional[list] = None,
    active_team_id: Optional[str] = None,
    scores: Optional[list] = None,
    last_award: Optional[dict] = None,
) -> dict[str, Any]:
    global _state
    _state = {
        "teams": teams if teams is not None else _state.get("teams", []),
        "active_team_id": active_team_id if active_team_id is not None else _state.get("active_team_id"),
        "scores": scores if scores is not None else _state.get("scores", []),
        "last_award": last_award if last_award is not None else _state.get("last_award"),
        "updated_at": int(time.time()),
    }
    _save()
    return _state
