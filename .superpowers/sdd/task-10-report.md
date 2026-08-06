# Task 10 Report: Mechanism demos (SPEC §10.2)

**Status:** DONE

**Commit:** `16b06c4` — test: add SPEC mechanism demos under MockLLM

**Test summary:** 3/3 mechanism demos PASS; full suite green (22+ tests)

## Deliverables

- `tests/test_mechanism_demo.py`
  1. `test_demo_guardrail_blocks_dangerous_shell` — deny `rm -rf /`, executor never called
  2. `test_demo_feedback_changes_next_action` — write bad → run_tests fail (feedback in messages) → write fix
  3. `test_demo_hitl_approve_then_execute` — APPROVED executes once; REJECTED and TIMEOUT do not execute

## Notes

- No loop.py changes required; `messages`/`events` already exposed in Task 9
- MockLLM only; no network
- `make demo-mechanisms` equivalent: `pytest tests/test_mechanism_demo.py -v`
