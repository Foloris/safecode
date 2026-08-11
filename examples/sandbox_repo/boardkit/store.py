"""JSON file persistence for boardkit.

Atomic write: write to a temp file next to the target, then replace.
"""

from __future__ import annotations

import json
import os
import tempfile
from typing import List, Optional

from .models import Board

DEFAULT_DATA_FILE = "boardkit_data.json"


def _atomic_write(path: str, data: dict) -> None:
    """Write data dict as JSON atomically (temp + rename)."""
    dirname = os.path.dirname(path) or "."
    # Use a temporary file in the same directory (same filesystem)
    fd, tmp = tempfile.mkstemp(dir=dirname, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception:
        # Cleanup temp file on failure
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _read_json(path: str) -> dict:
    """Read a JSON file and return the dict."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


class Store:
    """Read/write board data from/to a JSON file."""

    def __init__(self, path: str = DEFAULT_DATA_FILE) -> None:
        self.path = path

    def _ensure_file(self) -> None:
        """Create an empty data file if it does not exist."""
        if not os.path.exists(self.path):
            _atomic_write(self.path, {"boards": []})

    def load_all(self) -> List[Board]:
        """Load all boards from the data file. Returns empty list if missing."""
        self._ensure_file()
        raw = _read_json(self.path)
        return [Board.from_dict(b) for b in raw.get("boards", [])]

    def save_all(self, boards: List[Board]) -> None:
        """Save a list of boards to the data file."""
        data = {"boards": [b.to_dict() for b in boards]}
        _atomic_write(self.path, data)

    def load_board(self, board_id: str) -> Optional[Board]:
        """Load a single board by id. Returns None if not found."""
        boards = self.load_all()
        for b in boards:
            if b.id == board_id:
                return b
        return None

    def save_board(self, board: Board) -> None:
        """Save (insert or update) a single board into the file."""
        boards = self.load_all()
        for i, b in enumerate(boards):
            if b.id == board.id:
                boards[i] = board
                self.save_all(boards)
                return
        boards.append(board)
        self.save_all(boards)

    def delete_board(self, board_id: str) -> None:
        """Remove a board by id."""
        boards = self.load_all()
        boards = [b for b in boards if b.id != board_id]
        self.save_all(boards)