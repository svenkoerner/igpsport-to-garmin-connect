from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Set


class SyncState:
    """Tracks synced iGPSport ride IDs per account to prevent duplicate uploads."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._data: Dict[str, Set[str]] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self._data = {}
            return
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self._data = {
            account: set(str(rid) for rid in ride_ids)
            for account, ride_ids in raw.items()
        }

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        serializable = {
            account: sorted(ride_ids) for account, ride_ids in sorted(self._data.items())
        }
        self.path.write_text(
            json.dumps(serializable, indent=2) + "\n", encoding="utf-8"
        )

    def is_synced(self, account_name: str, ride_id: str | int) -> bool:
        return str(ride_id) in self._data.get(account_name, set())

    def mark_synced(self, account_name: str, ride_id: str | int) -> None:
        self._data.setdefault(account_name, set()).add(str(ride_id))
