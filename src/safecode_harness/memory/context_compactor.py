from __future__ import annotations

from safecode_harness.llm.port import Message
from safecode_harness.observability import estimate_messages_tokens


def _summarize_tool_content(content: str, max_chars: int) -> str:
    """Keep the first and last line plus a compaction marker, within max_chars."""
    if len(content) <= max_chars:
        return content
    marker = f"[compacted from {len(content)} chars]"
    if max_chars <= len(marker):
        return marker[:max_chars]
    lines = content.splitlines()
    first = lines[0] if lines else ""
    last = lines[-1] if len(lines) > 1 else ""
    separator = "\n...\n"
    body_budget = max_chars - len(marker) - len(separator) - 1
    if body_budget <= 0:
        return marker
    if not last:
        head = first[:body_budget]
        tail = ""
    else:
        head_budget = max(1, body_budget // 2)
        tail_budget = max(0, body_budget - head_budget)
        head = first[:head_budget]
        tail = last[-tail_budget:] if tail_budget > 0 else ""
    parts = [p for p in (head, tail) if p]
    compacted = separator.join(parts) + "\n" + marker
    if len(compacted) > max_chars:
        compacted = compacted[:max_chars]
    return compacted


def compact_messages(
    messages: list[Message],
    *,
    keep_recent_turns: int = 4,
    max_tool_chars: int = 400,
    token_budget: int = 6000,
) -> tuple[list[Message], dict[str, int]]:
    """Compact old tool outputs without breaking tool_call/tool_call_id pairing.

    System and user messages are always kept, and assistant/tool messages are
    never dropped — only long historical tool contents may be summarized.
    Returns a new list; the original messages are not mutated.
    """
    tokens_before = estimate_messages_tokens(messages)
    stats = {
        "compressed_messages": 0,
        "tokens_before": tokens_before,
        "tokens_after": tokens_before,
        "tokens_saved": 0,
    }
    if tokens_before <= token_budget:
        return list(messages), stats

    tool_indices = [i for i, m in enumerate(messages) if m.role == "tool"]
    if keep_recent_turns > 0:
        protected = set(tool_indices[-keep_recent_turns:])
    else:
        protected = set()

    compacted_list: list[Message] = list(messages)
    compressed_count = 0
    for idx in tool_indices:
        if idx in protected:
            continue
        msg = messages[idx]
        content = msg.content or ""
        if not content:
            continue
        summarized = _summarize_tool_content(content, max_tool_chars)
        if summarized == content or len(summarized) >= len(content):
            continue
        compacted_list[idx] = Message(
            role=msg.role,
            content=summarized,
            tool_call_id=msg.tool_call_id,
            tool_calls=msg.tool_calls,
        )
        compressed_count += 1

    tokens_after = estimate_messages_tokens(compacted_list)
    stats["compressed_messages"] = compressed_count
    stats["tokens_after"] = tokens_after
    stats["tokens_saved"] = max(0, tokens_before - tokens_after)
    return compacted_list, stats
