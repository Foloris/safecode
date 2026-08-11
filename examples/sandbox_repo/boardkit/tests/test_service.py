"""Tests for boardkit service."""

from __future__ import annotations

import os
import tempfile
import unittest

from boardkit.models import Board, Column, Card
from boardkit.store import Store
from boardkit.service import Service, NotFoundError


class TestService(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.data_path = os.path.join(self.tmpdir.name, "test_data.json")
        self.store = Store(self.data_path)
        self.svc = Service(self.store)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def _make_board(self, name: str = "Test") -> Board:
        return self.svc.create_board(name)

    def _make_column(self, board_id: str, name: str = "Col") -> str:
        col = self.svc.add_column(board_id, name)
        return col.id

    def _make_card(self, board_id: str, col_id: str, title: str = "Card") -> str:
        card = self.svc.add_card(board_id, col_id, title)
        return card.id

    # Board tests

    def test_create_board(self) -> None:
        board = self.svc.create_board("My Board")
        self.assertEqual(board.name, "My Board")
        loaded = self.svc.get_board(board.id)
        self.assertEqual(loaded.name, "My Board")

    def test_rename_board(self) -> None:
        b = self._make_board("Old")
        self.svc.rename_board(b.id, "New")
        self.assertEqual(self.svc.get_board(b.id).name, "New")

    def test_delete_board(self) -> None:
        b = self._make_board("Del")
        self.svc.delete_board(b.id)
        with self.assertRaises(NotFoundError):
            self.svc.get_board(b.id)

    def test_list_boards(self) -> None:
        self._make_board("A")
        self._make_board("B")
        self.assertEqual(len(self.svc.list_boards()), 2)

    def test_get_board_not_found(self) -> None:
        with self.assertRaises(NotFoundError):
            self.svc.get_board("nonexistent")

    # Column tests

    def test_add_column(self) -> None:
        b = self._make_board()
        col = self.svc.add_column(b.id, "To Do")
        board = self.svc.get_board(b.id)
        self.assertEqual(len(board.columns), 1)
        self.assertEqual(board.columns[0].name, "To Do")

    def test_rename_column(self) -> None:
        b = self._make_board()
        col_id = self._make_column(b.id, "Old")
        self.svc.rename_column(b.id, col_id, "New")
        board = self.svc.get_board(b.id)
        self.assertEqual(board.columns[0].name, "New")

    def test_delete_column(self) -> None:
        b = self._make_board()
        col_id = self._make_column(b.id, "Del")
        self.svc.delete_column(b.id, col_id)
        board = self.svc.get_board(b.id)
        self.assertEqual(len(board.columns), 0)

    def test_get_column_not_found(self) -> None:
        b = self._make_board()
        with self.assertRaises(NotFoundError):
            self.svc.add_column(b.id, "x")  # just to populate
            self.svc._get_column(b, "nonexistent")

    # Card tests

    def test_add_card(self) -> None:
        b = self._make_board()
        col_id = self._make_column(b.id)
        card = self.svc.add_card(b.id, col_id, "My Card", body="details", labels=["urgent"])
        self.assertEqual(card.title, "My Card")
        self.assertEqual(card.body, "details")
        self.assertEqual(card.labels, ["urgent"])
        # verify it's in the column
        board = self.svc.get_board(b.id)
        col = board.columns[0]
        self.assertIn(card.id, col.card_ids)

    def test_edit_card(self) -> None:
        b = self._make_board()
        col_id = self._make_column(b.id)
        cid = self._make_card(b.id, col_id, "Orig")
        self.svc.edit_card(b.id, cid, title="Changed", body="new body")
        card = self.svc.get_card(b.id, cid)
        self.assertEqual(card.title, "Changed")
        self.assertEqual(card.body, "new body")

    def test_archive_restore_card(self) -> None:
        b = self._make_board()
        col_id = self._make_column(b.id)
        cid = self._make_card(b.id, col_id)
        self.svc.archive_card(b.id, cid)
        self.assertTrue(self.svc.get_card(b.id, cid).archived)
        self.svc.restore_card(b.id, cid)
        self.assertFalse(self.svc.get_card(b.id, cid).archived)

    def test_move_card_same_column(self) -> None:
        """Move within same column: reorder."""
        b = self._make_board()
        col_id = self._make_column(b.id)
        c1 = self._make_card(b.id, col_id, "First")
        c2 = self._make_card(b.id, col_id, "Second")
        # Move c2 to index 0 (before c1)
        self.svc.move_card(b.id, c2, col_id, index=0)
        board = self.svc.get_board(b.id)
        col = board.columns[0]
        self.assertEqual(col.card_ids[0], c2)
        self.assertEqual(col.card_ids[1], c1)

    def test_move_card_cross_column(self) -> None:
        """Move card from one column to another."""
        b = self._make_board()
        col_a = self._make_column(b.id, "A")
        col_b = self._make_column(b.id, "B")
        cid = self._make_card(b.id, col_a, "Move me")
        self.svc.move_card(b.id, cid, col_b)
        board = self.svc.get_board(b.id)
        col_a_obj = board.columns[0]
        col_b_obj = board.columns[1]
        self.assertNotIn(cid, col_a_obj.card_ids)
        self.assertIn(cid, col_b_obj.card_ids)

    def test_move_card_to_index(self) -> None:
        """Cross-column move with specific index."""
        b = self._make_board()
        col_a = self._make_column(b.id, "A")
        col_b = self._make_column(b.id, "B")
        c1 = self._make_card(b.id, col_a, "C1")
        c2 = self._make_card(b.id, col_a, "C2")
        # Move c1 to col_b at index 0 (first position)
        self.svc.move_card(b.id, c1, col_b, index=0)
        # Now add another card to col_a and move it to col_b at index 0
        c3 = self._make_card(b.id, col_a, "C3")
        self.svc.move_card(b.id, c3, col_b, index=0)
        board = self.svc.get_board(b.id)
        col_b_obj = board.columns[1]
        # Order should be: c3, c1
        self.assertEqual(col_b_obj.card_ids, [c3, c1])

    def test_move_card_not_found(self) -> None:
        b = self._make_board()
        col_id = self._make_column(b.id)
        with self.assertRaises(NotFoundError):
            self.svc.move_card(b.id, "nonexistent", col_id)

    def test_move_card_to_nonexistent_column(self) -> None:
        b = self._make_board()
        col_id = self._make_column(b.id)
        cid = self._make_card(b.id, col_id)
        with self.assertRaises(NotFoundError):
            self.svc.move_card(b.id, cid, "nonexistent_col")

    # Search tests

    def test_search_title(self) -> None:
        b = self._make_board()
        col_id = self._make_column(b.id)
        self._make_card(b.id, col_id, "Fix bug")
        self._make_card(b.id, col_id, "Add feature")
        results = self.svc.search_cards(b.id, "bug")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].title, "Fix bug")

    def test_search_body(self) -> None:
        b = self._make_board()
        col_id = self._make_column(b.id)
        self.svc.add_card(b.id, col_id, "Task", body="important details")
        results = self.svc.search_cards(b.id, "important")
        self.assertEqual(len(results), 1)

    def test_search_labels(self) -> None:
        b = self._make_board()
        col_id = self._make_column(b.id)
        self.svc.add_card(b.id, col_id, "Task", labels=["critical"])
        results = self.svc.search_cards(b.id, "critical")
        self.assertEqual(len(results), 1)

    def test_search_excludes_archived(self) -> None:
        b = self._make_board()
        col_id = self._make_column(b.id)
        cid = self._make_card(b.id, col_id, "Archived bug")
        self.svc.archive_card(b.id, cid)
        results = self.svc.search_cards(b.id, "bug")
        self.assertEqual(len(results), 0)

    def test_search_includes_archived(self) -> None:
        b = self._make_board()
        col_id = self._make_column(b.id)
        cid = self._make_card(b.id, col_id, "Archived bug")
        self.svc.archive_card(b.id, cid)
        results = self.svc.search_cards(b.id, "bug", include_archived=True)
        self.assertEqual(len(results), 1)

    def test_search_no_match(self) -> None:
        b = self._make_board()
        col_id = self._make_column(b.id)
        self._make_card(b.id, col_id, "Hello")
        results = self.svc.search_cards(b.id, "xyz")
        self.assertEqual(len(results), 0)

    # Persistence test (reload from store)

    def test_persistence_across_service_instances(self) -> None:
        b = self._make_board("Persist")
        col_id = self._make_column(b.id, "Col1")
        self._make_card(b.id, col_id, "Stored card")

        # Create a new service from the same store
        svc2 = Service(self.store)
        boards = svc2.list_boards()
        self.assertEqual(len(boards), 1)
        self.assertEqual(boards[0].name, "Persist")
        self.assertEqual(len(boards[0].columns), 1)
        self.assertEqual(len(boards[0].cards), 1)
        self.assertEqual(list(boards[0].cards.values())[0].title, "Stored card")


if __name__ == "__main__":
    unittest.main()