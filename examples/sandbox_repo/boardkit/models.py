"""Data models for boardkit: Board, Column, Card."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Dict, List


def _now_iso() -> str:
    """Return current UTC ISO-8601 timestamp string."""
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    """Return a short unique identifier (first 8 hex chars of uuid4)."""
    return uuid.uuid4().hex[:8]


@dataclass
class Card:
    """A task card on a kanban board."""

    id: str = field(default_factory=_new_id)
    title: str = ""
    body: str = ""
    labels: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=_now_iso)
    updated_at: str = field(default_factory=_now_iso)
    archived: bool = False

    def touch(self) -> None:
        """Update the updated_at timestamp to now."""
        self.updated_at = _now_iso()

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Card:
        return cls(**d)


@dataclass
class Column:
    """A column (list) inside a board, holding ordered card references."""

    id: str = field(default_factory=_new_id)
    name: str = ""
    card_ids: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Column:
        return cls(**d)


@dataclass
class Board:
    """A kanban board containing multiple columns and cards."""

    id: str = field(default_factory=_new_id)
    name: str = ""
    columns: List[Column] = field(default_factory=list)
    cards: Dict[str, Card] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "columns": [c.to_dict() for c in self.columns],
            "cards": {k: v.to_dict() for k, v in self.cards.items()},
        }

    @classmethod
    def from_dict(cls, d: dict) -> Board:
        return cls(
            id=d["id"],
            name=d.get("name", ""),
            columns=[Column.from_dict(c) for c in d.get("columns", [])],
            cards={k: Card.from_dict(v) for k, v in d.get("cards", {}).items()},
        )