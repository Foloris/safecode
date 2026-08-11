"""Command-line interface for boardkit.

Usage:
    python -m boardkit.cli init
    python -m boardkit.cli board create --name <name>
    python -m boardkit.cli board list
    python -m boardkit.cli column add --board <id> --name <name>
    python -m boardkit.cli card add --board <id> --column <id> --title <t> [--body ...]
    python -m boardkit.cli card move --board <id> --card <id> --to-column <id> [--index N]
    python -m boardkit.cli card search --board <id> --q <keyword>
    python -m boardkit.cli export --board <id>
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from .service import Service, NotFoundError
from .store import Store


def _get_service(args: argparse.Namespace) -> Service:
    data_file = getattr(args, "data_file", None)
    return Service(store=Store(data_file) if data_file else Store())


def cmd_init(args: argparse.Namespace) -> None:
    """Initialize an empty data store."""
    data_file = getattr(args, "data_file", None)
    store = Store(data_file) if data_file else Store()
    store._ensure_file()
    print(f"Initialized empty boardkit data at {store.path}")


def cmd_board_create(args: argparse.Namespace) -> None:
    svc = _get_service(args)
    board = svc.create_board(args.name)
    print(f"Created board: {board.id}  \"{board.name}\"")


def cmd_board_list(args: argparse.Namespace) -> None:
    svc = _get_service(args)
    boards = svc.list_boards()
    if not boards:
        print("No boards.")
        return
    for b in boards:
        print(f"  {b.id}  \"{b.name}\"  ({len(b.columns)} columns, {len(b.cards)} cards)")


def cmd_column_add(args: argparse.Namespace) -> None:
    svc = _get_service(args)
    col = svc.add_column(args.board, args.name)
    print(f"Added column: {col.id}  \"{col.name}\"")


def cmd_card_add(args: argparse.Namespace) -> None:
    svc = _get_service(args)
    labels = args.labels.split(",") if args.labels else []
    card = svc.add_card(args.board, args.column, args.title, args.body or "", labels)
    print(f"Created card: {card.id}  \"{card.title}\"")


def cmd_card_move(args: argparse.Namespace) -> None:
    svc = _get_service(args)
    svc.move_card(args.board, args.card, args.to_column, args.index)
    print(f"Moved card {args.card} to column {args.to_column}")


def cmd_card_search(args: argparse.Namespace) -> None:
    svc = _get_service(args)
    cards = svc.search_cards(args.board, args.q)
    if not cards:
        print("No matching cards.")
        return
    for c in cards:
        archived = " [archived]" if c.archived else ""
        print(f"  {c.id}  \"{c.title}\"{archived}")


def cmd_export(args: argparse.Namespace) -> None:
    svc = _get_service(args)
    board = svc.get_board(args.board)
    print(json.dumps(board.to_dict(), ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="boardkit - mini kanban todo service")
    parser.add_argument("--data-file", default=None, help="Path to data JSON file")

    sub = parser.add_subparsers(dest="command", required=True)

    # init
    p_init = sub.add_parser("init", help="Initialize empty data file")

    # board
    p_board = sub.add_parser("board", help="Board operations")
    board_sub = p_board.add_subparsers(dest="subcommand", required=True)
    p_board_create = board_sub.add_parser("create", help="Create a board")
    p_board_create.add_argument("--name", required=True)
    p_board_list = board_sub.add_parser("list", help="List boards")

    # column
    p_col = sub.add_parser("column", help="Column operations")
    col_sub = p_col.add_subparsers(dest="subcommand", required=True)
    p_col_add = col_sub.add_parser("add", help="Add column")
    p_col_add.add_argument("--board", required=True)
    p_col_add.add_argument("--name", required=True)

    # card
    p_card = sub.add_parser("card", help="Card operations")
    card_sub = p_card.add_subparsers(dest="subcommand", required=True)
    p_card_add = card_sub.add_parser("add", help="Add card")
    p_card_add.add_argument("--board", required=True)
    p_card_add.add_argument("--column", required=True)
    p_card_add.add_argument("--title", required=True)
    p_card_add.add_argument("--body", default="")
    p_card_add.add_argument("--labels", default="")
    p_card_move = card_sub.add_parser("move", help="Move card")
    p_card_move.add_argument("--board", required=True)
    p_card_move.add_argument("--card", required=True)
    p_card_move.add_argument("--to-column", required=True)
    p_card_move.add_argument("--index", type=int, default=None)
    p_card_search = card_sub.add_parser("search", help="Search cards")
    p_card_search.add_argument("--board", required=True)
    p_card_search.add_argument("--q", required=True)

    # export
    p_export = sub.add_parser("export", help="Export board as JSON")
    p_export.add_argument("--board", required=True)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    command_map = {
        "init": cmd_init,
        "board": lambda a: {"create": cmd_board_create, "list": cmd_board_list}[a.subcommand](a),
        "column": lambda a: {"add": cmd_column_add}[a.subcommand](a),
        "card": lambda a: {"add": cmd_card_add, "move": cmd_card_move, "search": cmd_card_search}[a.subcommand](a),
        "export": cmd_export,
    }

    try:
        handler = command_map.get(args.command)
        if handler is None:
            parser.print_help()
            return 1
        handler(args)
        return 0
    except NotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())