"""Business logic for boardkit: create boards, move cards, search, etc."""

from __future__ import annotations

from typing import Dict, List, Optional

from .models import Board, Column, Card, _new_id
from .store import Store


class BoardkitError(Exception):
    """Base exception for boardkit business logic errors."""

    pass


class NotFoundError(BoardkitError):
    """Raised when a board, column, or card is not found."""

    pass


class Service:
    """High-level operations on boards, columns, and cards."""

    def __init__(self, store: Optional[Store] = None) -> None:
        self.store = store or Store()

    # ── Board operations ──────────────────────────────────────────────

    def create_board(self, name: str) -> Board:
        """Create a new board with the given name."""
        board = Board(name=name)
        self.store.save_board(board)
        return board

    def rename_board(self, board_id: str, new_name: str) -> Board:
        """Rename an existing board."""
        board = self._get_board(board_id)
        board.name = new_name
        self.store.save_board(board)
        return board

    def delete_board(self, board_id: str) -> None:
        """Delete a board by id."""
        self._get_board(board_id)  # raises if not found
        self.store.delete_board(board_id)

    def list_boards(self) -> List[Board]:
        """Return all boards."""
        return self.store.load_all()

    def get_board(self, board_id: str) -> Board:
        """Return a single board by id."""
        return self._get_board(board_id)

    # ── Column operations ─────────────────────────────────────────────

    def add_column(self, board_id: str, name: str) -> Column:
        """Add a column to a board."""
        board = self._get_board(board_id)
        col = Column(name=name)
        board.columns.append(col)
        self.store.save_board(board)
        return col

    def rename_column(self, board_id: str, column_id: str, new_name: str) -> Column:
        """Rename a column on a board."""
        board = self._get_board(board_id)
        col = self._get_column(board, column_id)
        col.name = new_name
        self.store.save_board(board)
        return col

    def delete_column(self, board_id: str, column_id: str) -> None:
        """Delete a column (and its card references) from a board."""
        board = self._get_board(board_id)
        self._get_column(board, column_id)  # raises if not found
        board.columns = [c for c in board.columns if c.id != column_id]
        self.store.save_board(board)

    # ── Card operations ───────────────────────────────────────────────

    def add_card(
        self,
        board_id: str,
        column_id: str,
        title: str,
        body: str = "",
        labels: Optional[List[str]] = None,
    ) -> Card:
        """Create a new card in the given column."""
        board = self._get_board(board_id)
        col = self._get_column(board, column_id)
        card = Card(title=title, body=body, labels=labels or [])
        col.card_ids.append(card.id)
        board.cards[card.id] = card
        self.store.save_board(board)
        return card

    def get_card(self, board_id: str, card_id: str) -> Card:
        """Retrieve a card by id from a board."""
        board = self._get_board(board_id)
        return self._get_card(board, card_id)

    def edit_card(
        self,
        board_id: str,
        card_id: str,
        title: Optional[str] = None,
        body: Optional[str] = None,
        labels: Optional[List[str]] = None,
    ) -> Card:
        """Edit a card's title, body, and/or labels."""
        board = self._get_board(board_id)
        card = self._get_card(board, card_id)
        if title is not None:
            card.title = title
        if body is not None:
            card.body = body
        if labels is not None:
            card.labels = labels
        card.touch()
        self.store.save_board(board)
        return card

    def archive_card(self, board_id: str, card_id: str) -> Card:
        """Archive a card (soft delete)."""
        board = self._get_board(board_id)
        card = self._get_card(board, card_id)
        card.archived = True
        card.touch()
        self.store.save_board(board)
        return card

    def restore_card(self, board_id: str, card_id: str) -> Card:
        """Restore an archived card."""
        board = self._get_board(board_id)
        card = self._get_card(board, card_id)
        card.archived = False
        card.touch()
        self.store.save_board(board)
        return card

    def move_card(
        self,
        board_id: str,
        card_id: str,
        to_column_id: str,
        index: Optional[int] = None,
    ) -> None:
        """Move a card to another column (or reorder within the same column).

        Args:
            board_id: ID of the board.
            card_id: ID of the card to move.
            to_column_id: ID of the target column.
            index: Insertion position in the target column (None = append).
        """
        board = self._get_board(board_id)
        self._get_card(board, card_id)  # ensure card exists

        # Find source column and remove card_id
        src_col = None
        for col in board.columns:
            if card_id in col.card_ids:
                src_col = col
                break

        target_col = self._get_column(board, to_column_id)

        if src_col is not None:
            src_col.card_ids = [cid for cid in src_col.card_ids if cid != card_id]

        # Insert into target column
        if index is not None:
            target_col.card_ids.insert(index, card_id)
        else:
            target_col.card_ids.append(card_id)

        card = board.cards[card_id]
        card.touch()
        self.store.save_board(board)

    def search_cards(
        self,
        board_id: str,
        query: str,
        include_archived: bool = False,
    ) -> List[Card]:
        """Search for unarchived cards by keyword (matches title, body, labels).

        Args:
            board_id: ID of the board.
            query: Keyword to search for (case-insensitive).
            include_archived: If True, also search archived cards.

        Returns:
            List of matching cards.
        """
        board = self._get_board(board_id)
        q = query.lower()
        result: List[Card] = []
        for card in board.cards.values():
            if not include_archived and card.archived:
                continue
            if q in card.title.lower() or q in card.body.lower():
                result.append(card)
                continue
            for label in card.labels:
                if q in label.lower():
                    result.append(card)
                    break
        return result

    # ── Internal helpers ──────────────────────────────────────────────

    def _get_board(self, board_id: str) -> Board:
        board = self.store.load_board(board_id)
        if board is None:
            raise NotFoundError(f"Board not found: {board_id}")
        return board

    @staticmethod
    def _get_column(board: Board, column_id: str) -> Column:
        for col in board.columns:
            if col.id == column_id:
                return col
        raise NotFoundError(f"Column not found: {column_id} in board {board.id}")

    @staticmethod
    def _get_card(board: Board, card_id: str) -> Card:
        if card_id in board.cards:
            return board.cards[card_id]
        raise NotFoundError(f"Card not found: {card_id} in board {board.id}")