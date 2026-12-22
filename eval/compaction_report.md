# SafeCode Harness — Context Compaction Benchmark

- **Simulated session**: 12 rounds (alternating `read_file` / `run_shell`, with large source files and test logs)
- **LLM requests**: 13 cumulative prompt evaluations
- **Compaction config**: `keep_recent_turns=4`, `max_tool_chars=400`, `token_budget=6000`

## Cumulative prompt tokens

| Mode | Cumulative tokens sent to LLM |
| --- | ---: |
| Uncompressed | 211125 |
| With auto-compaction | 117281 |
| **Saved** | **93844 (44.45%)** |

- Final request: `33182` → `11698` tokens, 8 historical tool messages compacted.

## Per-request token usage

| Round | Uncompressed | Compacted | Saved |
| ---: | ---: | ---: | ---: |
| 0 | 49 | 49 | 0 |
| 1 | 2086 | 2086 | 0 |
| 2 | 5549 | 5549 | 0 |
| 3 | 7586 | 7586 | 0 |
| 4 | 11049 | 11049 | 0 |
| 5 | 13086 | 11109 | 1977 |
| 6 | 16549 | 11178 | 5371 |
| 7 | 18586 | 11238 | 7348 |
| 8 | 22049 | 11307 | 10742 |
| 9 | 24086 | 11367 | 12719 |
| 10 | 27585 | 11472 | 16113 |
| 11 | 29683 | 11593 | 18090 |
| 12 | 33182 | 11698 | 21484 |
