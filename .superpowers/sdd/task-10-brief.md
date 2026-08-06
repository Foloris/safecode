# Task 10 Brief — 机制演示套件（SPEC §10.2）

**文件：** 创建 `tests/test_mechanism_demo.py`（必要时小改 `loop.py`）

**三个确定性演示（MockLLM，无网络）：**

1. `test_demo_guardrail_blocks_dangerous_shell` — deny 时 TrackingRouter 不被调用（可类似 Task 9 的 deny 测例）。
2. `test_demo_feedback_changes_next_action` — Mock 序列：write_file 坏代码 → run_tests（失败）→ write_file 修复；断言 `loop.messages` 中出现 feedback 相关内容后才发生第二次 write；可用 TrackingRouter 记录执行顺序。
3. `test_demo_hitl_approve_then_execute` — ask 级命令（如 `rm -rf build`）；后台 `asyncio.create_task` + 短 sleep 后 `hitl.resolve(..., APPROVED)`；断言执行一次。另测 `rejected` 与/或 `timeout` 不执行。

**TDD：** 先写失败测试 → 实现/胶水 → `py -3.12 -m pytest tests/test_mechanism_demo.py -v` PASS → 全量绿 → commit `test: add SPEC mechanism demos under MockLLM`

**已有：** AgentLoop 已暴露 `messages`/`events`；HITL `request`/`resolve`；Guardrail deny/ask 规则；ToolRouter；TestFeedback via run_tests。

工作目录：`c:\Users\13879\Desktop\项目A`
