"""Tests for boardkit models."""

from __future__ import annotations

import time
import unittest

from boardkit.models import Board, Column, Card


class TestModels(unittest.TestCase):
    def test_card_roundtrip(self) -> None:
        card = Card(title="Test", body="Hello", labels=["bug"])
        d = card.to_dict()
        c2 = Card.from_dict(d)
        self.assertEqual(c2.title, "Test")
        self.assertEqual(c2.body, "Hello")
        self.assertEqual(c2.labels, ["bug"])
        self.assertEqual(c2.id, card.id)
        self.assertEqual(c2.created_at, card.created_at)
        self.assertEqual(c2.updated_at, card.updated_at)
        self.assertFalse(c2.archived)

    def test_column_roundtrip(self) -> None:
        col = Column(name="To Do", card_ids=["a", "b"])
        d = col.to_dict()
        c2 = Column.from_dict(d)
        self.assertEqual(c2.name, "To Do")
        self.assertEqual(c2.card_ids, ["a", "b"])

    def test_board_roundtrip(self) -> None:
        col = Column(name="Done", card_ids=["c1"])
        card = Card(id="c1", title="Finish")
        board = Board(name="My Board", columns=[col], cards={"c1": card})
        d = board.to_dict()
        b2 = Board.from_dict(d)
        self.assertEqual(b2.name, "My Board")
        self.assertEqual(len(b2.columns), 1)
        self.assertEqual(b2.columns[0].name, "Done")
        self.assertEqual(b2.columns[0].card_ids, ["c1"])
        self.assertIn("c1", b2.cards)
        self.assertEqual(b2.cards["c1"].title, "Finish")

    def test_card_touch_updates_updated_at(self) -> None:
        card = Card(title="Touch")
        old = card.updated_at
        # Ensure at least 1 ms passes so timestamp differs
        time.sleep(0.01)
        card.touch()
        self.assertNotEqual(card.updated_at, old)

    def test_card_defaults(self) -> None:
        card = Card()
        self.assertIsInstance(card.id, str)
        self.assertEqual(card.title, "")
        self.assertEqual(card.body, "")
        self.assertEqual(card.labels, [])
        self.assertFalse(card.archived)

    def test_board_defaults(self) -> None:
        board = Board()
        self.assertIsInstance(board.id, str)
        self.assertEqual(board.name, "")
        self.assertEqual(board.columns, [])
        self.assertEqual(board.cards, {})


if __name__ == "__main__":
    unittest.main()