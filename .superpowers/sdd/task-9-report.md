# Task 9 Report: AgentLoop with governance pipeline

**Status:** DONE

**Commit:** `903c834` — feat: add AgentLoop with fence/guard/hitl pipeline

**Test summary:** 19 passed (1 new: `test_deny_does_not_execute`; full suite green)

**Concerns:** None. HITL approve/reject/timeout paths and feedback-loop demos deferred to Task 10 per PLAN.

## Deliverables

- `src/safecode_harness/events.py` — `EventEmitter` with `emit(type, payload)` and shared `events` list
- `src/safecode_harness/loop.py` — `AgentLoop.run(task) -> str` (async); public `messages` and `events`
- `tests/test_loop_governance.py` — PLAN `test_deny_does_not_execute` (TrackingRouter + MockLLM `rm -rf /`)

## TDD Steps

1. Wrote `test_deny_does_not_execute` per PLAN/brief
2. Confirmed RED — `ModuleNotFoundError: No module named 'safecode_harness.loop'`
3. Implemented `EventEmitter`, `AgentLoop` with fence → guardrail → HITL → execute pipeline
4. Re-ran `pytest tests/test_loop_governance.py -v` — PASS (1/1)
5. Full suite `pytest -q` — PASS (19/19)
6. Committed: `feat: add AgentLoop with fence/guard/hitl pipeline`

## Implementation Notes

### AgentLoop pipeline (per step)

1. `llm.complete(messages, tools)` — if `FinalText`, emit `done` and return content
2. If `ToolCall`:
   - `fence.check` → deny: emit `guard_verdict`, append blocked message, continue
   - `guardrail.classify` → deny: same; ask: emit `hitl_wait`, `await hitl.request`, emit `hitl_decision`; only `APPROVED` proceeds
   - rejected/timeout: append blocked message, continue (no execute)
   - allow (or approved): `tools.execute`, emit `tool_result`, append result to messages
3. `max_steps` exhausted → emit `error`, return reason string

### Events emitted

- `action_proposed`, `guard_verdict`, `hitl_wait`, `hitl_decision`, `tool_result`, `done`, `error`
- HITL module does not emit; Loop emits `hitl_wait` before `request` and `hitl_decision` after

### Public API for Task 10

- `loop.messages` — conversation transcript including tool blocks and denials
- `loop.events` — alias to internal `EventEmitter.events` list

## Self-Review

- Deny path verified: `rm -rf /` matched by guardrail deny rule; `TrackingRouter.execute` never called
- Loop continues after deny so second MockLLM step (`FinalText("stopped")`) is reached
- Fence runs before guardrail per SPEC data flow
- Minimal scope: no config/memory/credentials wiring (later tasks)
