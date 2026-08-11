"""Tests for boardkit store."""

from __future__ import annotations

import os
import tempfile
import unittest

from boardkit.models import Board, Column, Card
from boardkit.store import Store


class TestStore(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.data_path = os.path.join(self.tmpdir.name, "test_data.json")
        self.store = Store(self.data_path)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_load_empty_creates_file(self) -> None:
        boards = self.store.load_all()
        self.assertEqual(boards, [])
        self.assertTrue(os.path.exists(self.data_path))

    def test_save_and_load_roundtrip(self) -> None:
        card = Card(id="c1", title="Task 1")
        col = Column(id="col1", name="Backlog", card_ids=["c1"])
        board = Board(id="b1", name="Project", columns=[col], cards={"c1": card})
        self.store.save_all([board])

        loaded = self.store.load_all()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].name, "Project")
        self.assertEqual(loaded[0].columns[0].name, "Backlog")
        self.assertEqual(loaded[0].cards["c1"].title, "Task 1")

    def test_save_board_insert(self) -> None:
        board = Board(id="b1", name="Alpha")
        self.store.save_board(board)
        loaded = self.store.load_board("b1")
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.name, "Alpha")  # type: ignore[union-attr]

    def test_save_board_update(self) -> None:
        board = Board(id="b1", name="Alpha")
        self.store.save_board(board)
        board.name = "Beta"
        self.store.save_board(board)
        loaded = self.store.load_board("b1")
        self.assertEqual(loaded.name, "Beta")  # type: ignore[union-attr]

    def test_load_board_not_found(self) -> None:
        loaded = self.store.load_board("nonexistent")
        self.assertIsNone(loaded)

    def test_delete_board(self) -> None:
        board = Board(id="b1", name="Delete me")
        self.store.save_board(board)
        self.store.delete_board("b1")
        loaded = self.store.load_board("b1")
        self.assertIsNone(loaded)


if __name__ == "__main__":
    unittest.main()