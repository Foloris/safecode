from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from safecode_harness.models import MemoryRecord


def _serialize(record: MemoryRecord) -> dict:
    data = asdict(record)
    data["created_at"] = record.created_at.isoformat()
    return data


def _deserialize(data: dict) -> MemoryRecord:
    created = data.get("created_at")
    if isinstance(created, str):
        created_at = datetime.fromisoformat(created)
    else:
        created_at = created
    return MemoryRecord(
        id=data["id"],
        kind=data["kind"],
        text=data["text"],
        tags=list(data.get("tags") or []),
        created_at=created_at,
    )


class FileMemory:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self._path = self.root / ".safecode" / "memory.jsonl"

    def add(self, record: MemoryRecord) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(_serialize(record), ensure_ascii=False) + "\n")

    def _read_all(self) -> list[MemoryRecord]:
        if not self._path.exists():
            return []
        records: list[MemoryRecord] = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                records.append(_deserialize(json.loads(line)))
            except (json.JSONDecodeError, KeyError, TypeError, ValueError):
                continue
        return records

    def recent(self, n: int) -> list[MemoryRecord]:
        if n <= 0:
            return []
        return self._read_all()[-n:]

    def search(self, tag: str) -> list[MemoryRecord]:
        return [r for r in self._read_all() if tag in r.tags]
