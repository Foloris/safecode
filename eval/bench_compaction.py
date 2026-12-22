"""Benchmark cumulative prompt tokens with and without automatic context compaction."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from safecode_harness.llm.port import Message
from safecode_harness.memory.context_compactor import compact_messages
from safecode_harness.observability import estimate_messages_tokens

ROUNDS = 12
KEEP_RECENT_TURNS = 4
MAX_TOOL_CHARS = 400
TOKEN_BUDGET = 6000


def _code_output(round_idx: int) -> str:
    lines = [f"# src/module_{round_idx}.py (read_file output)"]
    for i in range(120):
        lines.append(
            f"{i + 1:4d} | def handler_{round_idx}_{i}(value: int) -> int: "
            f"return value * {i + 1} + {round_idx}"
        )
    lines.append(f"# end of module_{round_idx}.py")
    return "\n".join(lines)


def _log_output(round_idx: int) -> str:
    lines = [f"$ run_shell pytest -q --log-cli-level=INFO  # round {round_idx}"]
    for i in range(140):
        lines.append(
            f"2026-08-13 10:{i % 60:02d}:{i % 60:02d} INFO worker-{round_idx} "
            f"step={i} payload=abcdefghijklmnopqrstuvwxyz0123456789 status=ok"
        )
    lines.append("exit_code: 0")
    return "\n".join(lines)


def _tool_payload(tool: str, round_idx: int) -> str:
    if tool == "read_file":
        return _code_output(round_idx)
    return _log_output(round_idx)


def build_conversation() -> list[Message]:
    messages: list[Message] = [
        Message(
            role="system",
            content=(
                "You are SafeCode, a coding agent confined to one workspace. "
                "Inspect files, run commands, and summarize results."
            ),
        ),
        Message(
            role="user",
            content="Audit this project end-to-end: read the modules and run the test logs.",
        ),
    ]
    for round_idx in range(1, ROUNDS + 1):
        tool = "read_file" if round_idx % 2 == 1 else "run_shell"
        call_id = f"call_{round_idx}"
        if tool == "read_file":
            args = {"path": f"src/module_{round_idx}.py"}
        else:
            args = {"command": f"pytest -q --log-cli-level=INFO  # round {round_idx}"}
        messages.append(
            Message(
                role="assistant",
                content="",
                tool_calls=[
                    {
                        "id": call_id,
                        "type": "function",
                        "function": {
                            "name": tool,
                            "arguments": json.dumps(args, ensure_ascii=False),
                        },
                    }
                ],
            )
        )
        messages.append(
            Message(
                role="tool",
                content=_tool_payload(tool, round_idx),
                tool_call_id=call_id,
            )
        )
    return messages


def main() -> int:
    conversation = build_conversation()

    # Each LLM call sees the conversation prefix up to the previous tool result.
    # With R rounds there are R+1 LLM calls (R tool-decision calls + 1 final call).
    uncompressed_total = 0
    compressed_total = 0
    final_compressed_messages = 0
    final_tokens_before = 0
    final_tokens_after = 0
    per_request: list[tuple[int, int, int]] = []

    for round_idx in range(0, ROUNDS + 1):
        prefix = conversation[: 2 + 2 * round_idx]
        before = estimate_messages_tokens(prefix)
        compacted, stats = compact_messages(
            prefix,
            keep_recent_turns=KEEP_RECENT_TURNS,
            max_tool_chars=MAX_TOOL_CHARS,
            token_budget=TOKEN_BUDGET,
        )
        after = stats["tokens_after"]
        uncompressed_total += before
        compressed_total += after
        per_request.append((round_idx, before, after))
        if round_idx == ROUNDS:
            final_compressed_messages = stats["compressed_messages"]
            final_tokens_before = before
            final_tokens_after = after

    saved = uncompressed_total - compressed_total
    savings_pct = (saved / uncompressed_total * 100.0) if uncompressed_total else 0.0

    report_lines = [
        "# SafeCode Harness — Context Compaction Benchmark",
        "",
        f"- **Simulated session**: {ROUNDS} rounds (alternating `read_file` / `run_shell`, "
        "with large source files and test logs)",
        f"- **LLM requests**: {ROUNDS + 1} cumulative prompt evaluations",
        f"- **Compaction config**: `keep_recent_turns={KEEP_RECENT_TURNS}`, "
        f"`max_tool_chars={MAX_TOOL_CHARS}`, `token_budget={TOKEN_BUDGET}`",
        "",
        "## Cumulative prompt tokens",
        "",
        "| Mode | Cumulative tokens sent to LLM |",
        "| --- | ---: |",
        f"| Uncompressed | {uncompressed_total} |",
        f"| With auto-compaction | {compressed_total} |",
        f"| **Saved** | **{saved} ({savings_pct:.2f}%)** |",
        "",
        f"- Final request: `{final_tokens_before}` → `{final_tokens_after}` tokens, "
        f"{final_compressed_messages} historical tool messages compacted.",
        "",
        "## Per-request token usage",
        "",
        "| Round | Uncompressed | Compacted | Saved |",
        "| ---: | ---: | ---: | ---: |",
    ]
    for round_idx, before, after in per_request:
        report_lines.append(
            f"| {round_idx} | {before} | {after} | {before - after} |"
        )
    report_lines.append("")

    out_path = ROOT / "eval" / "compaction_report.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(report_lines), encoding="utf-8")

    print(
        f"Compaction benchmark: rounds={ROUNDS} | "
        f"uncompressed={uncompressed_total} tokens | "
        f"compacted={compressed_total} tokens | "
        f"saved={saved} tokens ({savings_pct:.2f}%) | "
        f"report={out_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
