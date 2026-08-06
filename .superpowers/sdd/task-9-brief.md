# Task 9 Brief — 带治理流水线的 AgentLoop

**来源：** `PLAN.md` Task 9

**文件：**
- 创建：`src/safecode_harness/loop.py`、`src/safecode_harness/events.py`、`tests/test_loop_governance.py`

**接口：**
- 消费：LLMPort、ToolRouter、WorkspaceFence、Guardrail、HITLStateMachine、事件发射器
- 产出：`AgentLoop.run(task: str) -> str`（async）
- 公开属性建议：`messages`、`events`（Task 10 需要）

**行为（必须）：**
每步调用 llm；若 ToolCall：
1. `fence.check` → deny 则把错误写入上下文并 continue（不执行工具）
2. `guardrail.classify` → deny 同上
3. ask → 发射 `hitl_wait` 事件（若有事件总线）→ `await hitl.request(action_id)` → 仅 `APPROVED` 才 `tools.execute`；rejected/timeout 回灌原因不执行
4. allow → 直接 execute
5. 追加工具结果到 messages
若 FinalText → 返回 content
另：`max_steps` 达到则停机

**TDD：** 先写 PLAN 中的 `test_deny_does_not_execute`（TrackingRouter + MockLLM 提出 `rm -rf /` → executed == []），确认 RED，再实现，GREEN。

**测试命令：** `py -3.12 -m pytest tests/test_loop_governance.py -v` 然后全量 `py -3.12 -m pytest -q`

**Commit：** `feat: add AgentLoop with fence/guard/hitl pipeline`

**已有模块位置：**
- `safecode_harness.governance.fence.WorkspaceFence`
- `safecode_harness.governance.guardrail.Guardrail, GuardRules`
- `safecode_harness.governance.hitl.HITLStateMachine`
- `safecode_harness.llm.mock.MockLLM`
- `safecode_harness.llm.port.ToolCall, FinalText, Message`
- `safecode_harness.tools.router.ToolRouter`
- `safecode_harness.models.Action, VerdictKind, HITLStatus`

HITL 模块本身不发事件；由 Loop/events 在 request 前后发 `hitl_wait` / `hitl_decision`。
